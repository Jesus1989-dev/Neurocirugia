"""Expediente digital, cédula y etiquetas en PDF, y reportes en Excel."""
import hashlib, io, re, secrets
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
import segno
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from ..bd import ErrorNegocio
from ..config import ZONA, config
from .cirugia import ServicioCirugia
from .consultas import NOMBRE_PAC

LOGO = str(Path(__file__).parent.parent / "recursos/zagapharm.png")
GRAFITO, VERDE, LINEA, FONDO = (colors.HexColor(c) for c in ("#2b2f36", "#0b7a5e", "#cfd1d4", "#f4f5f7"))
N = ParagraphStyle("n", fontName="Helvetica", fontSize=8.5, leading=11, textColor=GRAFITO)
P = ParagraphStyle("p", parent=N, fontSize=7.5, leading=9.5, textColor=colors.HexColor("#575b61"))
B = ParagraphStyle("b", parent=N, fontName="Helvetica-Bold")
T = ParagraphStyle("t", parent=B, fontSize=14, leading=18)
H = ParagraphStyle("h", parent=B, fontSize=9, textColor=VERDE, spaceBefore=8, spaceAfter=4, keepWithNext=1)
C = ParagraphStyle("c", parent=N, alignment=1)
D = ParagraphStyle("d", parent=N, alignment=2)
TIPOS = {"application/pdf": b"%PDF", "image/png": b"\x89PNG", "image/jpeg": b"\xff\xd8\xff", "text/xml": b"<", "application/xml": b"<"}
ENTIDADES = {"solicitud": ("cirugia.ver", ("cirugia.surtir", "cirugia.solicitar"), "SELECT unidad_id, folio FROM solicitud WHERE id = %s"),
             "cedula": ("cedula.ver", ("cedula.generar", "factura.gestionar"), "SELECT s.unidad_id, c.folio FROM cedula c JOIN solicitud s ON s.id = c.solicitud_id WHERE c.id = %s"),
             "equipo": ("equipo.ver", ("equipo.gestionar",), "SELECT unidad_id, codigo folio FROM equipo WHERE id = %s"),
             "mantenimiento": ("equipo.ver", ("equipo.gestionar",), "SELECT e.unidad_id, e.codigo folio FROM mantenimiento m JOIN equipo e ON e.id = m.equipo_id WHERE m.id = %s"),
             "revision_inventario": ("almacen.ver", ("inventario.revisar",), "SELECT unidad_id, folio FROM revision_inventario WHERE id = %s"),
             "corte": ("cedula.ver", ("factura.gestionar",), "SELECT unidad_id, folio FROM corte WHERE id = %s")}
pesos = lambda v: f"${v:,.2f}"
esc = lambda s: str(s if s is not None else "—").replace("&", "&amp;").replace("<", "&lt;")
sexo = {"F": "Femenino", "M": "Masculino", "X": "Otro"}


def qr(texto: str) -> ImageReader:
    b = io.BytesIO(); segno.make_qr(texto, error="m").save(b, kind="png", scale=8, border=1); b.seek(0)
    return ImageReader(b)


class ServicioDocumentos(ServicioCirugia):
    # ── Expediente digital ──
    def _entidad(self, entidad: str, id_: int, subir: bool) -> dict:
        if entidad not in ENTIDADES:
            raise ErrorNegocio("Tipo de expediente no válido", 422)
        ver, editar, sql = ENTIDADES[entidad]
        self.actor.exigir(*(editar if subir else (ver,)))
        e = self.bd.exigir(sql, id_, que="Expediente")
        self.actor.exigir_unidad(e["unidad_id"])
        return e

    def guardar(self, entidad: str, id_: int, tipo: str, nombre: str, mime: str, datos: bytes) -> dict:
        e = self._entidad(entidad, id_, True)
        if not self.bd.uno("SELECT 1 FROM catalogo_valor WHERE catalogo = 'DOCUMENTO' AND clave = %s AND activo", tipo):
            raise ErrorNegocio("Tipo de documento no válido", 422)
        if not datos or len(datos) > config.max_archivo:
            raise ErrorNegocio("El archivo está vacío o pesa más de 20 MB", 422)
        if mime not in TIPOS or not datos.lstrip(b"\xef\xbb\xbf \r\n").startswith(TIPOS[mime]):
            raise ErrorNegocio("Solo se aceptan archivos PDF, PNG, JPG o XML", 422)
        huella = hashlib.sha256(datos).hexdigest()
        ruta = f"{entidad}/{datetime.now(ZONA):%Y/%m}/{secrets.token_hex(16)}"
        destino = config.archivos / ruta
        destino.parent.mkdir(parents=True, exist_ok=True); destino.write_bytes(datos)
        nombre = re.sub(r"[^\w .()-]", "_", Path(nombre).name)[:120] or "documento"
        d = self.bd.uno("INSERT INTO documento (entidad, entidad_id, tipo, nombre, mime, bytes, sha256, ruta, subio) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING id, nombre",
                        entidad, id_, tipo, nombre, mime, len(datos), huella, ruta, self.actor.id)
        self.actor.auditar(self.bd, "Subió documento", entidad, id_, e["folio"], e["unidad_id"], tipo=tipo, sha256=huella)
        return d

    def listar(self, entidad: str, id_: int) -> list[dict]:
        self._entidad(entidad, id_, False)
        return self.bd.todos("""SELECT d.id, d.tipo, v.nombre tipo_nombre, d.nombre, d.bytes, d.creado_en, u.nombre subio FROM documento d JOIN usuario u ON u.id = d.subio
            LEFT JOIN catalogo_valor v ON v.catalogo = 'DOCUMENTO' AND v.clave = d.tipo WHERE entidad = %s AND entidad_id = %s ORDER BY d.id DESC""", entidad, id_)

    def abrir(self, id_: int) -> tuple[dict, bytes]:
        d = self.bd.exigir("SELECT * FROM documento WHERE id = %s", id_, que="Documento")
        e = self._entidad(d["entidad"], d["entidad_id"], False)
        datos = (config.archivos / d["ruta"]).read_bytes()
        if hashlib.sha256(datos).hexdigest() != d["sha256"]:
            raise ErrorNegocio("El archivo no coincide con su huella original. Avisa al administrador", 500)
        self.actor.auditar(self.bd, "Descargó documento", d["entidad"], d["entidad_id"], e["folio"], e["unidad_id"], nombre=d["nombre"])
        return d, datos

    # ── PDF ──
    def _datos_cirugia(self, id_: int) -> dict:
        s = self.bd.exigir(f"""SELECT s.*, {NOMBRE_PAC} paciente, pa.expediente, pa.curp, pa.fecha_nacimiento, pa.sexo, extract(year FROM age(s.fecha_cirugia, pa.fecha_nacimiento))::int edad,
              pr.nombre procedimiento, pr.clave procedimiento_clave, u.nombre unidad, u.clues, pt.nombre partida, m.nombre medico, m.cedula_profesional, tc.nombre tecnico
              FROM solicitud s JOIN paciente pa ON pa.id = s.paciente_id JOIN procedimiento pr ON pr.id = s.procedimiento_id JOIN unidad u ON u.id = s.unidad_id
              JOIN partida pt ON pt.id = u.partida_id JOIN usuario m ON m.id = s.medico_id LEFT JOIN usuario tc ON tc.id = s.tecnico_id WHERE s.id = %s""", id_, que="Solicitud")
        self.actor.exigir_unidad(s["unidad_id"])
        return s

    def _pdf(self, titulo: str, folio: str, cuerpo: list, pagina=letter) -> bytes:
        b = io.BytesIO(); ancho = pagina[0] - 30 * mm
        def pie(c, doc):
            c.setFont("Helvetica", 7); c.setFillColor(colors.HexColor("#575b61"))
            c.drawString(15 * mm, 9 * mm, f"{folio} · Impreso el {datetime.now(ZONA):%d/%m/%Y %H:%M} por {self.actor.nombre}")
            c.drawRightString(pagina[0] - 15 * mm, 9 * mm, f"Página {doc.page}")
        doc = SimpleDocTemplate(b, pagesize=pagina, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=12 * mm, bottomMargin=16 * mm, title=f"{titulo} {folio}", author=config.proveedor)
        cab = Table([[Image(LOGO, 17 * mm, 16.8 * mm), [Paragraph(titulo, T), Paragraph(f"Servicio Médico Integral de Neurocirugía · {config.licitacion}", P)], Paragraph(f"<b>{folio}</b>", D)]], colWidths=[21 * mm, ancho - 66 * mm, 45 * mm])
        cab.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 0), (-1, 0), 1.2, VERDE), ("LEFTPADDING", (0, 0), (-1, -1), 0), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        doc.build([cab, Spacer(1, 4 * mm), *cuerpo], onFirstPage=pie, onLaterPages=pie)
        return b.getvalue()

    def _ficha(self, pares: list[tuple], ancho=186 * mm, cols=3) -> Table:
        celdas = [[Paragraph(k, P), Paragraph(esc(v), B)] for k, v in pares]
        celdas += [""] * (-len(celdas) % cols)
        t = Table([celdas[i:i + cols] for i in range(0, len(celdas), cols)], colWidths=[ancho / cols] * cols)
        t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), .5, LINEA), ("INNERGRID", (0, 0), (-1, -1), .4, LINEA), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        return t

    def _tabla(self, enc: list[str], filas: list[list], anchos: list[float], derecha: tuple = ()) -> Table:
        est = lambda i: D if i in derecha else N
        t = Table([[Paragraph(f"<b>{e}</b>", D if i in derecha else P) for i, e in enumerate(enc)]] + [[Paragraph(esc(v), est(i)) for i, v in enumerate(f)] for f in filas], colWidths=[a * mm for a in anchos], repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), FONDO), ("LINEBELOW", (0, 0), (-1, -1), .4, LINEA), ("BOX", (0, 0), (-1, -1), .5, LINEA), ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        return t

    def _paciente(self, s: dict) -> Table:
        return self._ficha([("Unidad médica", s["unidad"]), ("CLUES / Partida", f"{s['clues']} · {s['partida']}"), ("Fecha del procedimiento", f"{s['fecha_cirugia'].astimezone(ZONA):%d/%m/%Y %H:%M}"),
            ("Paciente", s["paciente"]), ("Expediente", s["expediente"]), ("CURP", s["curp"]), ("Fecha de nacimiento", f"{s['fecha_nacimiento']:%d/%m/%Y}"), ("Edad / Sexo", f"{s['edad']} años · {sexo[s['sexo']]}"),
            ("Primera vez o subsecuente", "Primera vez" if s["primera_vez"] else "Subsecuente"), ("Clave y procedimiento", f"{s['procedimiento_clave']} · {s['procedimiento']}"),
            ("Diagnóstico", " ".join(x for x in (s["diagnostico_clave"], s["diagnostico"]) if x)), ("Médico tratante", s["medico"])])

    def pdf_solicitud(self, id_: int) -> bytes:
        self.actor.exigir("cirugia.ver")
        s = self._datos_cirugia(id_)
        ren = self.bd.todos("""SELECT b.clave, b.nombre, b.unidad_medida, sb.cantidad, b.tipo, b.requiere_autorizacion, a.nombre autorizo,
              (SELECT count(*) FROM pieza p WHERE p.solicitud_id = sb.solicitud_id AND p.bien_id = b.id) apartadas
              FROM solicitud_bien sb JOIN bien b ON b.id = sb.bien_id LEFT JOIN usuario a ON a.id = sb.autorizado_por WHERE sb.solicitud_id = %s ORDER BY b.renglon""", id_)
        def nota(r):
            if r["tipo"] == "INSUMO": return f"{r['apartadas']} apartadas"
            return f"Autorizó {r['autorizo']}" if r["autorizo"] else "Pendiente de autorización" if r["requiere_autorizacion"] else "A llamado"
        firma = Table([["", ""], [Paragraph(f"{esc(s['medico'])}<br/>Médico solicitante", C), Paragraph(f"{esc(s['tecnico'])}<br/>Técnico auxiliar · acuse{' ' + format(s['acuse_en'].astimezone(ZONA), '%d/%m/%Y %H:%M') if s['acuse_en'] else ''}", C)]], colWidths=[93 * mm] * 2, rowHeights=[16 * mm, None])
        firma.setStyle(TableStyle([("LINEABOVE", (0, 1), (0, 1), .6, GRAFITO), ("LINEABOVE", (1, 1), (1, 1), .6, GRAFITO)]))
        return self._pdf("Solicitud de cirugía", s["folio"], [Paragraph(f"Tipo: <b>{s['tipo'].capitalize()}</b> · Sala: <b>{esc(s['sala'])}</b> · Estado: <b>{s['estado'].replace('_', ' ').capitalize()}</b>", N), Spacer(1, 3 * mm), self._paciente(s),
            Paragraph("Insumos, sets y equipos", H), self._tabla(["Clave", "Descripción", "Unidad", "Cant.", "Situación"], [[r["clave"], r["nombre"], r["unidad_medida"], r["cantidad"], nota(r)] for r in ren], [22, 90, 20, 14, 40], (3,)), firma])

    def pdf_cedula(self, id_: int) -> bytes:
        self.actor.exigir("cedula.ver")
        c = self.bd.exigir("SELECT c.*, k.numero contrato FROM cedula c JOIN contrato k ON k.id = c.contrato_id WHERE c.id = %s", id_, que="Cédula")
        s = self._datos_cirugia(c["solicitud_id"])
        det = self.bd.todos("""SELECT b.clave, b.nombre, b.unidad_medida, b.tipo, d.* FROM cedula_detalle d JOIN bien b ON b.id = d.bien_id WHERE cedula_id = %s ORDER BY b.renglon""", id_)
        pz = self.bd.todos("""SELECT b.clave, p.codigo, p.epc, l.marca, l.modelo, l.lote, l.registro_sanitario, p.caducidad FROM pieza p JOIN bien b ON b.id = p.bien_id JOIN lote l ON l.id = p.lote_id
                              WHERE p.solicitud_id = %s AND p.estado = 'CONSUMIDA' ORDER BY b.renglon, p.id""", s["id"])
        eq = self.bd.todos("""SELECT e.nombre, e.marca, e.modelo, e.serie FROM solicitud_equipo x JOIN equipo e ON e.id = x.equipo_id WHERE x.solicitud_id = %s ORDER BY e.nombre""", s["id"])
        ver_precio = self.actor.puede("presupuesto.ver") or self.actor.puede("cedula.generar")
        if ver_precio:
            iva = (c["subtotal"] * Decimal("0.16")).quantize(Decimal("0.01"))
            tot = [Table([["", Paragraph("Costo del procedimiento", D), Paragraph(pesos(c["subtotal"]), D)], ["", Paragraph("IVA 16%", D), Paragraph(pesos(iva), D)], ["", Paragraph("<b>Total</b>", D), Paragraph(f"<b>{pesos(c['subtotal'] + iva)}</b>", D)]], colWidths=[106 * mm, 45 * mm, 35 * mm])]
            bienes = self._tabla(["Clave", "Descripción", "Unidad", "Cant.", "Precio unitario", "Importe"], [[d["clave"], d["nombre"], d["unidad_medida"], d["cantidad"], pesos(d["precio_unitario"]), pesos(d["importe"])] for d in det], [22, 78, 20, 14, 26, 26], (3, 4, 5))
        else:
            tot = []
            bienes = self._tabla(["Clave", "Descripción", "Unidad", "Cant."], [[d["clave"], d["nombre"], d["unidad_medida"], d["cantidad"]] for d in det], [26, 110, 26, 24], (3,))
        firmas = ["Médico titular del procedimiento", "Subdirector administrativo", "Director general de la unidad", "Supervisor del contrato"]
        f = Table([[""] * 4, [Paragraph(x, C) for x in firmas]], colWidths=[46.5 * mm] * 4, rowHeights=[20 * mm, None])
        f.setStyle(TableStyle([("LINEABOVE", (i, 1), (i, 1), .6, GRAFITO) for i in range(4)]))
        sello = Table([[Paragraph("Sello de la unidad médica", C)]], colWidths=[186 * mm], rowHeights=[24 * mm]); sello.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), .5, LINEA), ("VALIGN", (0, 0), (-1, -1), "BOTTOM")]))
        return self._pdf("Cédula de validación por procedimiento", c["folio"], [self._ficha([("Folio de servicio", s["folio"]), ("Contrato", c["contrato"]), ("Técnico auxiliar", s["tecnico"])]), Spacer(1, 2 * mm), self._paciente(s),
            Paragraph("Bienes y servicios utilizados", H), bienes, *tot,
            *([Paragraph("Trazabilidad de insumos", H), self._tabla(["Clave", "Código / etiqueta RFID", "Marca y modelo", "Lote", "Registro sanitario", "Caducidad"], [[p["clave"], f"{p['codigo']} {p['epc']}", " ".join(x for x in (p["marca"], p["modelo"]) if x), p["lote"], p["registro_sanitario"], f"{p['caducidad']:%d/%m/%Y}" if p["caducidad"] else "No aplica"] for p in pz], [20, 56, 38, 22, 30, 20])] if pz else []),
            *([Paragraph("Equipo médico utilizado", H), self._tabla(["Equipo", "Marca", "Modelo", "Número de serie"], [[e["nombre"], e["marca"], e["modelo"], e["serie"]] for e in eq], [66, 40, 40, 40])] if eq else []), f, Spacer(1, 3 * mm), sello])

    def _piezas_compra(self, compra_id: int) -> list[dict]:
        self.actor.exigir("almacen.recibir")
        ps = self.bd.todos("""SELECT p.codigo, p.epc, b.clave, b.nombre, l.lote, p.caducidad, coalesce(q.unidad_id, c.unidad_id) unidad_id FROM pieza p JOIN lote l ON l.id = p.lote_id JOIN bien b ON b.id = p.bien_id
                              JOIN compra c ON c.id = l.compra_id LEFT JOIN requisicion q ON q.id = c.requisicion_id WHERE c.id = %s ORDER BY p.id""", compra_id)
        if not ps:
            raise ErrorNegocio("Esta compra todavía no tiene piezas", 404)
        self.actor.exigir_unidad(ps[0]["unidad_id"])
        return ps

    def etiquetas_rfid(self, compra_id: int, ppp: int) -> bytes:
        """ZPL II para impresora térmica con codificador UHF: imprime la etiqueta de 50 × 30 mm y graba el EPC en el chip."""
        k = ppp / 25.4; d = lambda mm_: round(mm_ * k); limpio = lambda t: re.sub(r"[\^~\\\x00-\x1f]", " ", t); r = []
        for p in self._piezas_compra(compra_id):
            t = lambda x, y, alto, texto: f"^FO{d(x)},{d(y)}^A0N,{d(alto)}^FD{limpio(texto)}^FS"
            r.append("\n".join([f"^XA^CI28^PW{d(50)}^LL{d(30)}^LH0,0^RS8", f"^RFW,H^FD{p['epc']}^FS",                       # 96 bits en hexadecimal, banco EPC de Gen 2
                f"^FO{d(2)},{d(3.5)}^BQN,2,{6 if ppp == 203 else 9}^FDMA,{p['codigo']}^FS",
                f"^FO{d(21)},{d(2.5)}^A0N,{d(2.6)}^FB{d(27.5)},4,0,L^FD{limpio(p['nombre'][:80])}^FS",
                t(21, 14.5, 2.4, p["clave"]), t(21, 17.3, 2.4, f"Lote {p['lote']}"), t(21, 20.1, 2.4, f"Cad. {p['caducidad']:%d/%m/%Y}" if p["caducidad"] else "Sin caducidad"),
                t(21, 23, 2.9, p["codigo"]), t(2, 26.8, 1.9, f"EPC {p['epc']}"), "^PQ1^XZ"]))
        return "\n".join(r).encode()

    def etiquetas_piezas(self, compra_id: int) -> bytes:
        """Una etiqueta de 50 × 30 mm por página, para impresora térmica."""
        ps = self._piezas_compra(compra_id)
        b = io.BytesIO(); c = canvas.Canvas(b, pagesize=(50 * mm, 30 * mm))
        for p in ps:
            c.drawImage(qr(p["codigo"]), 1.5 * mm, 6 * mm, 20 * mm, 20 * mm)
            par = Paragraph(esc(p["nombre"][:70]), ParagraphStyle("e", fontName="Helvetica-Bold", fontSize=5.6, leading=6.4)); _, h = par.wrap(25 * mm, 13 * mm); par.drawOn(c, 23 * mm, 27.5 * mm - h)
            c.setFont("Helvetica", 5.4); c.drawString(23 * mm, 12.5 * mm, p["clave"]); c.drawString(23 * mm, 10 * mm, f"Lote {p['lote']}")
            c.drawString(23 * mm, 7.5 * mm, f"Cad. {p['caducidad']:%d/%m/%Y}" if p["caducidad"] else "Sin caducidad")
            c.setFont("Helvetica-Bold", 6.4); c.drawString(23 * mm, 4.6 * mm, p["codigo"]); c.setFont("Helvetica", 4.4); c.drawString(2 * mm, 2 * mm, f"EPC {p['epc']}"); c.showPage()
        c.save()
        return b.getvalue()

    def etiqueta_equipo(self, id_: int) -> bytes:
        """Los 11 datos de la etiqueta QR del Anexo 1.8."""
        self.actor.exigir("equipo.ver")
        e = self.bd.exigir("""SELECT e.*, u.nombre unidad, u.partida_id, u.telefono_reportes FROM equipo e JOIN unidad u ON u.id = e.unidad_id WHERE e.id = %s""", id_, que="Equipo")
        self.actor.exigir_unidad(e["unidad_id"])
        k = self.bd.valor("SELECT string_agg(numero, ', ') FROM contrato WHERE partida_id = %s AND activo", e["partida_id"])
        datos = [("Unidad médica", e["unidad"]), ("No. de procedimiento", config.licitacion), ("No. de contrato", k), ("Proveedor", config.proveedor), ("Descripción del bien", e["nombre"]), ("Marca", e["marca"]), ("Modelo", e["modelo"]),
                 ("Serie", e["serie"]), ("Año de fabricación", e["anio_fabricacion"]), ("Fecha de instalación", f"{e['fecha_instalacion']:%d/%m/%Y}" if e["fecha_instalacion"] else None), ("Reportes de servicio", e["telefono_reportes"] or config.telefono_cat)]
        b = io.BytesIO(); c = canvas.Canvas(b, pagesize=(100 * mm, 70 * mm))
        c.drawImage(LOGO, 5 * mm, 53 * mm, 13 * mm, 12.8 * mm, mask="auto"); c.setFont("Helvetica-Bold", 10); c.drawString(21 * mm, 58 * mm, e["codigo"])
        c.drawImage(qr("\n".join(f"{x}: {v if v is not None else 'Por definir'}" for x, v in datos)), 5 * mm, 13 * mm, 36 * mm, 36 * mm)
        y = 50 * mm
        for x, v in datos:
            par = Paragraph(f"<font color='#575b61'>{x}</font> <b>{esc(v if v is not None else 'Por definir')}</b>", ParagraphStyle("q", fontName="Helvetica", fontSize=6, leading=6.8)); _, h = par.wrap(53 * mm, 60 * mm); y -= h + 1; par.drawOn(c, 43 * mm, y)
        c.save()
        return b.getvalue()

    def pdf_reporte(self, t: dict, desde: date, hasta: date, alcance: str) -> bytes:
        z = t["totales"]; cu = [Paragraph(f"Periodo: <b>{desde:%d/%m/%Y}</b> al <b>{hasta:%d/%m/%Y}</b> · {esc(alcance)}", N), Spacer(1, 3 * mm),
            self._ficha([("Procedimientos realizados", z["realizadas"]), ("Pendientes", z["pendientes"]), ("Urgencias", z["urgencias"])])]
        def sec(titulo, enc, filas, anchos, der):
            if filas: cu.extend([Paragraph(titulo, H), self._tabla(enc, filas, anchos, der)])
        sec("Presupuesto del contrato", ["Contrato", "Partida", "Máximo", "Ejercido", "Disponible"], [[p["numero"], p["partida"], pesos(p["monto_maximo"]), pesos(p["ejercido"]), pesos(p["disponible"])] for p in t.get("presupuesto", [])], [46, 38, 34, 34, 34], (2, 3, 4))
        sec("Consumo por unidad médica", ["Unidad", "Procedimientos", "Importe"], [[f["nombre"], f["n"], pesos(f["importe"]) if "importe" in f else "—"] for f in t["por_unidad"]], [116, 34, 36], (1, 2))
        sec("Productividad por área de especialidad", ["Área", "Procedimientos", "Importe"], [[f["nombre"], f["n"], pesos(f["importe"]) if "importe" in f else "—"] for f in t["por_area"]], [116, 34, 36], (1, 2))
        for tit, k, uni in (("Tipo de procedimiento", "por_procedimiento", "Realizados"), ("Insumos más utilizados", "insumos", "Piezas"), ("Médico tratante", "por_medico", "Procedimientos")):
            sec(tit, ["Nombre", uni], [[f["nombre"], f["n"]] for f in t[k]], [150, 36], (1,))
        sec("Presupuesto mensual por unidad y área", ["Mes", "Unidad", "Área", "Proc.", "Importe"], [[f["mes"], f["unidad"], f["area"], f["n"], pesos(f["importe"])] for f in t.get("mensual_unidad", [])], [20, 84, 32, 16, 34], (3, 4))
        return self._pdf("Reporte de productividad", f"{desde:%Y%m%d}-{hasta:%Y%m%d}", cu)


def hoja_excel(hojas: dict[str, list[dict]]) -> bytes:
    """Un libro con una hoja por conjunto de datos. Neutraliza textos que Excel tomaría como fórmula."""
    wb = Workbook(); wb.remove(wb.active)
    for nombre, filas in hojas.items():
        ws = wb.create_sheet(nombre[:31])
        enc = list(filas[0]) if filas else ["Sin datos en el periodo"]
        ws.append(enc)
        for f in filas:
            ws.append([v.astimezone(ZONA).replace(tzinfo=None) if isinstance(v, datetime) and v.tzinfo else "'" + v if isinstance(v, str) and v[:1] in "=+-@" and len(v) > 1 else
                       str(v) if isinstance(v, (list, dict)) else v for v in f.values()])
        for i, e in enumerate(enc, 1):
            c = ws.cell(1, i); c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="2B2F36"); c.alignment = Alignment(vertical="center", wrap_text=True)
            largo = max([len(str(e))] + [len(str(f[e])) for f in filas[:200] if f[e] is not None]) if filas else 30
            ws.column_dimensions[get_column_letter(i)].width = min(48, max(11, largo + 2))
            if filas and any(isinstance(f[e], Decimal) for f in filas):
                for r in range(2, ws.max_row + 1): ws.cell(r, i).number_format = '"$"#,##0.00'
        ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
    b = io.BytesIO(); wb.save(b)
    return b.getvalue()
