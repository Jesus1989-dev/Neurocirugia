"""Tablero, alertas y reportes. Todo se filtra por las unidades al alcance de la persona."""
from datetime import date
from .base import Servicio

NOMBRE_PAC = "concat_ws(' ', pa.nombre, pa.apellido_paterno, pa.apellido_materno)"


class ServicioConsultas(Servicio):
    def _unidades(self, unidad_id: int | None) -> list[int]:
        if unidad_id:
            self.actor.exigir_unidad(unidad_id)
            return [unidad_id]
        return self.actor.unidades

    def alertas(self, unidad_id: int | None = None) -> list[dict]:
        us, a, r = self._unidades(unidad_id), self.actor, []
        def agrega(nivel, titulo, detalle, ruta): r.append({"nivel": nivel, "titulo": titulo, "detalle": detalle, "ruta": ruta})
        if a.puede("almacen.ver"):
            for f in self.bd.todos("""SELECT e.nombre, e.disponible, e.minimo, u.nombre unidad FROM v_existencia e JOIN unidad u ON u.id = e.unidad_id
                                      WHERE e.unidad_id = ANY(%s) AND e.minimo > 0 AND e.disponible < e.minimo ORDER BY e.disponible::float / e.minimo, e.nombre LIMIT 12""", us):
                agrega("critico" if f["disponible"] * 2 <= f["minimo"] else "aviso", f"{f['nombre']}: {f['disponible']} de {f['minimo']}", f["unidad"], "/almacen")
            for f in self.bd.todos("""SELECT b.nombre, count(*) n, min(p.caducidad) cad, u.nombre unidad FROM pieza p JOIN bien b ON b.id = p.bien_id JOIN unidad u ON u.id = p.unidad_id
                                      WHERE p.unidad_id = ANY(%s) AND p.estado = 'DISPONIBLE' AND p.caducidad <= current_date + 30 GROUP BY b.id, u.id ORDER BY cad LIMIT 8""", us):
                agrega("aviso", f"{f['nombre']}: {f['n']} por caducar", f"Desde el {f['cad']:%d/%m/%Y} · {f['unidad']}", "/almacen")
        if a.puede("cirugia.ver"):
            for f in self.bd.todos("SELECT folio, id, fecha_cirugia FROM solicitud WHERE unidad_id = ANY(%s) AND estado = 'SIN_STOCK' ORDER BY fecha_cirugia LIMIT 8", us):
                agrega("critico", f"{f['folio']} sin existencias", f"Cirugía del {f['fecha_cirugia']:%d/%m/%Y %H:%M}", f"/cirugias/{f['id']}")
        if a.puede("almacen.devolucion"):
            n = self.bd.valor("SELECT count(*) FROM pieza WHERE unidad_id = ANY(%s) AND estado = 'EN_DEVOLUCION'", us)
            if n: agrega("aviso", f"{n} piezas por confirmar en almacén", "Sin confirmarlas no se puede generar la cédula", "/devoluciones")
        if a.puede("equipo.ver"):
            for f in self.bd.todos("""SELECT e.codigo, e.nombre, count(*) n FROM ticket t JOIN equipo e ON e.id = t.equipo_id WHERE t.unidad_id = ANY(%s) AND t.creado_en > now() - interval '30 days'
                                      GROUP BY e.id HAVING count(*) >= 3""", us):
                agrega("critico", f"{f['nombre']} {f['codigo']}: {f['n']} fallas en 30 días", "Debe sustituirse en máximo 12 horas", "/equipos")
            for f in self.bd.todos("""SELECT e.codigo, e.nombre, m.programado FROM mantenimiento m JOIN equipo e ON e.id = m.equipo_id WHERE e.unidad_id = ANY(%s)
                                      AND m.estado = 'PROGRAMADO' AND m.programado <= current_date + 7 ORDER BY m.programado LIMIT 6""", us):
                agrega("aviso", f"Mantenimiento de {f['nombre']} {f['codigo']}", f"Programado para el {f['programado']:%d/%m/%Y}", "/equipos")
        if a.puede("ticket.atender"):
            for f in self.bd.todos("SELECT folio, limite_en, limite_en < now() vencido FROM ticket WHERE unidad_id = ANY(%s) AND estado <> 'CERRADO' ORDER BY limite_en LIMIT 6", us):
                agrega("critico" if f["vencido"] else "aviso", f"{f['folio']} {'fuera de plazo' if f['vencido'] else 'por atender'}", f"Límite: {f['limite_en']:%d/%m/%Y %H:%M}", "/mesa-ayuda")
        if a.puede("presupuesto.ver"):
            for f in self.presupuesto():
                if f["monto_maximo"] and f["ejercido"] / f["monto_maximo"] >= 0.8:
                    agrega("critico" if f["ejercido"] / f["monto_maximo"] >= 0.95 else "aviso", f"{f['partida']}: {f['ejercido'] / f['monto_maximo']:.0%} del presupuesto ejercido", f["numero"], "/reportes")
        return sorted(r, key=lambda x: x["nivel"] != "critico")

    def presupuesto(self) -> list[dict]:
        return self.bd.todos("""SELECT v.* FROM v_presupuesto v WHERE v.partida_id IN (SELECT partida_id FROM unidad WHERE id = ANY(%s)) ORDER BY v.partida_id, v.contrato_id""", self.actor.unidades)

    def presupuesto_unidad(self) -> list[dict]:
        """Lo ejercido de cada unidad médica contra el contrato de su partida (alcance PARTIDA: un coordinador estatal)."""
        return self.bd.todos("""SELECT u.id unidad_id, u.nombre unidad, v.contrato_id, v.numero, v.monto_maximo,
                coalesce(sum(c.subtotal) FILTER (WHERE c.estado <> 'RECHAZADA'), 0)::numeric(16,2) ejercido
              FROM unidad u JOIN v_presupuesto v ON v.partida_id = u.partida_id
              LEFT JOIN solicitud s ON s.unidad_id = u.id LEFT JOIN cedula c ON c.solicitud_id = s.id AND c.contrato_id = v.contrato_id
              WHERE u.id = ANY(%s) GROUP BY u.id, u.nombre, v.contrato_id, v.numero, v.monto_maximo ORDER BY u.nombre""", self.actor.unidades)

    def _filtro(self, desde: date, hasta: date, unidad_id: int | None, contrato_id: int | None, area: str | None) -> tuple[str, list]:
        w, p = "s.unidad_id = ANY(%s) AND s.fecha_cirugia >= %s AND s.fecha_cirugia < %s::date + 1", [self._unidades(unidad_id), desde, hasta]
        if contrato_id:
            w += " AND c.contrato_id = %s"; p.append(contrato_id)
        if area:
            w += " AND pr.area = %s"; p.append(area)
        return w, p

    BASE = """FROM solicitud s JOIN procedimiento pr ON pr.id = s.procedimiento_id JOIN unidad u ON u.id = s.unidad_id JOIN paciente pa ON pa.id = s.paciente_id
              JOIN usuario m ON m.id = s.medico_id JOIN area_servicio ar ON ar.clave = pr.area LEFT JOIN cedula c ON c.solicitud_id = s.id"""
    HECHA = "s.estado IN ('POR_CONCILIAR','POR_DEVOLVER','CONCILIADA','CON_CEDULA')"

    def tablero(self, desde: date, hasta: date, unidad_id=None, contrato_id=None, area=None) -> dict:
        w, p = self._filtro(desde, hasta, unidad_id, contrato_id, area)
        t, B, H = self.bd.todos, self.BASE, self.HECHA
        r = {
            "totales": self.bd.uno(f"""SELECT count(*) FILTER (WHERE {H})::int realizadas, count(*) FILTER (WHERE s.estado IN ('POR_ACUSAR','PROGRAMADA','EN_CIRUGIA'))::int pendientes,
                count(*) FILTER (WHERE s.estado = 'SIN_STOCK')::int sin_stock, count(*) FILTER (WHERE s.tipo = 'URGENCIA')::int urgencias {B} WHERE {w}""", *p),
            "por_procedimiento": t(f"SELECT pr.nombre, count(*)::int n {B} WHERE {w} AND {H} GROUP BY pr.nombre ORDER BY n DESC, 1 LIMIT 10", *p),
            "por_unidad": t(f"SELECT u.nombre, count(*)::int n, coalesce(sum(c.subtotal), 0) importe {B} WHERE {w} AND {H} GROUP BY u.id ORDER BY n DESC, 1", *p),
            "por_area": t(f"SELECT ar.nombre, count(*)::int n, coalesce(sum(c.subtotal), 0) importe {B} WHERE {w} AND {H} GROUP BY ar.clave ORDER BY n DESC", *p),
            "por_medico": t(f"SELECT m.nombre, count(*)::int n {B} WHERE {w} AND {H} GROUP BY m.id ORDER BY n DESC, 1 LIMIT 10", *p),
            "insumos": t(f"""SELECT b.nombre, count(*)::int n {B} JOIN pieza pz ON pz.solicitud_id = s.id AND pz.estado = 'CONSUMIDA' JOIN bien b ON b.id = pz.bien_id
                             WHERE {w} GROUP BY b.id ORDER BY n DESC, 1 LIMIT 10""", *p),
            "mensual": t(f"""SELECT to_char(date_trunc('month', s.fecha_cirugia), 'YYYY-MM') mes, count(*) FILTER (WHERE {H})::int procedimientos, coalesce(sum(c.subtotal), 0) importe,
                (SELECT 0)::int piezas {B} WHERE {w} GROUP BY 1 ORDER BY 1""", *p),
        }
        piezas = {f["mes"]: f["n"] for f in t(f"""SELECT to_char(date_trunc('month', s.fecha_cirugia), 'YYYY-MM') mes, count(*)::int n {B}
                   JOIN pieza pz ON pz.solicitud_id = s.id AND pz.estado = 'CONSUMIDA' WHERE {w} GROUP BY 1""", *p)}
        for m in r["mensual"]: m["piezas"] = piezas.get(m["mes"], 0)
        if self.actor.puede("presupuesto.ver"):
            r["presupuesto"] = self.presupuesto()
            r["presupuesto_unidad"] = self.presupuesto_unidad()
            r["mensual_unidad"] = t(f"""SELECT to_char(date_trunc('month', s.fecha_cirugia), 'YYYY-MM') mes, u.nombre unidad, ar.nombre area, count(*)::int n, sum(c.subtotal) importe
                                        {B} WHERE {w} AND c.id IS NOT NULL GROUP BY 1, u.id, ar.clave ORDER BY 1 DESC, 2, 3""", *p)
        else:
            for k in ("por_unidad", "por_area", "mensual"):
                for f in r[k]: f.pop("importe")
        return r

    def detalle(self, desde: date, hasta: date, unidad_id=None, contrato_id=None, area=None) -> list[dict]:
        """Los 16 datos mínimos del numeral 4.10, un renglón por bien de consumo."""
        w, p = self._filtro(desde, hasta, unidad_id, contrato_id, area)
        return self.bd.todos(f"""SELECT s.folio "Folio servicio", to_char(s.fecha_cirugia, 'DD/MM/YYYY HH24:MI') "Fecha del procedimiento", pr.clave "Clave", u.nombre "Unidad médica",
              {NOMBRE_PAC} "Paciente", pa.expediente "Expediente", to_char(pa.fecha_nacimiento, 'DD/MM/YYYY') "Fecha de nacimiento", extract(year FROM age(s.fecha_cirugia, pa.fecha_nacimiento))::int "Edad",
              pa.sexo "Sexo", m.nombre "Médico tratante", pr.nombre "Procedimiento", CASE WHEN s.primera_vez THEN 'Primera vez' ELSE 'Subsecuente' END "Primera vez o subsecuente",
              concat_ws(' ', s.diagnostico_clave, s.diagnostico) "Diagnóstico", s.tipo "Tipo", b.clave "Clave del bien", b.descripcion "Descripción del bien", d.cantidad "Cantidad",
              (SELECT string_agg(pz.epc, ', ' ORDER BY pz.id) FROM pieza pz WHERE pz.solicitud_id = s.id AND pz.bien_id = b.id AND pz.estado = 'CONSUMIDA') "Etiquetas RFID",
              (SELECT string_agg(DISTINCT concat_ws(' / ', l.marca, l.modelo, l.lote), '; ') FROM pieza pz JOIN lote l ON l.id = pz.lote_id WHERE pz.solicitud_id = s.id AND pz.bien_id = b.id AND pz.estado = 'CONSUMIDA') "Marca / modelo / lote",
              d.precio_unitario "Precio unitario", d.importe "Importe", c.subtotal "Costo del procedimiento", c.folio "Cédula", c.estado "Estado de la cédula", k.numero "Contrato"
              {self.BASE} JOIN cedula_detalle d ON d.cedula_id = c.id JOIN bien b ON b.id = d.bien_id JOIN contrato k ON k.id = c.contrato_id WHERE {w} ORDER BY s.fecha_cirugia, s.id, b.renglon""", *p)
