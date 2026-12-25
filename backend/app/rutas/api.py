"""API REST. Las rutas validan la entrada y delegan las reglas a los servicios."""
import base64, secrets
from datetime import date, datetime
from typing import Literal
from urllib.parse import quote
import segno
from fastapi import APIRouter, Depends, File, Form, Header, Query, Request, Response, UploadFile
from ..bd import BD, ErrorNegocio
from ..config import ZONA, config
from ..seguridad import (COOKIE, MAX_INTENTOS, Actor, actor_actual, actor_sesion, cifrar_clave, cifrar_secreto, comprobar_codigo, iniciar_sesion, ip_de, nuevos_respaldos, obtener_bd, resumen,
                         validar_clave_nueva, verificar_clave, verificar_totp)
from ..servicios.consultas import NOMBRE_PAC, ServicioConsultas
from ..servicios.documentos import ServicioDocumentos, hoja_excel
from ..servicios.equipos import ServicioEquipos
from ..servicios.rfid import ServicioRfid, registrar_lecturas
from . import modelos as m

api = APIRouter(prefix="/api")


class Ctx:
    """Lo que necesita cada ruta: conexión, persona en sesión y servicios."""
    def __init__(self, bd: BD = Depends(obtener_bd, scope="function"), a: Actor = Depends(actor_actual)):
        self.bd, self.a = bd, a
        self.op, self.con, self.doc, self.rf = ServicioEquipos(bd, a), ServicioConsultas(bd, a), ServicioDocumentos(bd, a), ServicioRfid(bd, a)

    def us(self, unidad_id: int | None) -> list[int]:
        return self.con._unidades(unidad_id)


def archivo(datos: bytes, mime: str, nombre: str, descargar: bool = False) -> Response:
    return Response(datos, media_type=mime, headers={"Content-Disposition": f"{'attachment' if descargar else 'inline'}; filename*=UTF-8''{quote(nombre)}", "Cache-Control": "no-store"})


XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

# ───────── Acceso ─────────
@api.post("/entrar")
def entrar(d: m.Acceso, req: Request, res: Response, bd: BD = Depends(obtener_bd, scope="function")):
    t = iniciar_sesion(bd, d.usuario, d.clave, ip_de(req), d.codigo)
    if not t:
        return {"ok": False, "falta_codigo": True}
    res.set_cookie(COOKIE, t, max_age=config.horas_sesion * 3600, httponly=True, secure=config.cookie_segura, samesite="strict", path="/api")
    return {"ok": True}

@api.post("/salir")
def salir(req: Request, res: Response, bd: BD = Depends(obtener_bd, scope="function")):
    if t := req.cookies.get(COOKIE):
        bd.ejecutar("DELETE FROM sesion WHERE token_hash = %s", resumen(t))
    res.delete_cookie(COOKIE, path="/api")
    return {"ok": True}

@api.post("/clave")
def cambiar_clave(d: m.CambioClave, req: Request, bd: BD = Depends(obtener_bd, scope="function"), a: Actor = Depends(actor_sesion)):
    if not verificar_clave(d.actual, bd.valor("SELECT clave_hash FROM usuario WHERE id = %s", a.id)):
        raise ErrorNegocio("La contraseña actual no es correcta", 422)
    validar_clave_nueva(d.nueva)
    if d.nueva == d.actual:
        raise ErrorNegocio("Elige una contraseña distinta a la actual", 422)
    bd.ejecutar("UPDATE usuario SET clave_hash = %s, debe_cambiar_clave = false WHERE id = %s", cifrar_clave(d.nueva), a.id)
    bd.ejecutar("DELETE FROM sesion WHERE usuario_id = %s AND token_hash <> %s", a.id, resumen(req.cookies[COOKIE]))
    a.auditar(bd, "Cambió su contraseña")
    return {"ok": True}

@api.post("/actividad")
def actividad(_: Actor = Depends(actor_sesion)): return {"ok": True}

@api.post("/2fa/iniciar")
def iniciar_2fa(bd: BD = Depends(obtener_bd, scope="function"), a: Actor = Depends(actor_sesion)):
    """Crea un secreto nuevo. No protege la cuenta hasta que se confirma con un código."""
    if a.debe_cambiar_clave: raise ErrorNegocio("Primero cambia tu contraseña temporal", 403)
    if a.totp_activo: raise ErrorNegocio("Ya tienes activo el código de verificación")
    sec = base64.b32encode(secrets.token_bytes(20)).decode(); bd.ejecutar("UPDATE usuario SET totp_secreto = %s, totp_paso = 0 WHERE id = %s", cifrar_secreto(sec), a.id)
    uri = f"otpauth://totp/{quote('SGA Neurocirugía:' + a.usuario)}?secret={sec}&issuer={quote('SGA Neurocirugía')}"
    return {"secreto": " ".join(sec[i:i + 4] for i in range(0, 32, 4)), "qr": segno.make_qr(uri, error="m").png_data_uri(scale=6, border=2)}
@api.post("/2fa/activar")
def activar_2fa(d: m.Codigo2fa, req: Request, bd: BD = Depends(obtener_bd, scope="function"), a: Actor = Depends(actor_sesion)):
    u = bd.exigir("SELECT id, totp_secreto, totp_paso, totp_activo FROM usuario WHERE id = %s FOR UPDATE", a.id)
    if u["totp_activo"] or not u["totp_secreto"]: raise ErrorNegocio("Vuelve a empezar la activación")
    paso = verificar_totp(u["totp_secreto"], d.codigo.replace(" ", ""), 0)
    if not paso: raise ErrorNegocio("El código no coincide. Revisa que la hora de tu teléfono sea automática", 422)
    r = nuevos_respaldos()
    bd.ejecutar("UPDATE usuario SET totp_activo = true, totp_paso = %s, totp_respaldo = %s WHERE id = %s", paso, [resumen(x) for x in r], a.id)
    bd.ejecutar("DELETE FROM sesion WHERE usuario_id = %s AND token_hash <> %s", a.id, resumen(req.cookies[COOKIE])); a.auditar(bd, "Activó código de verificación")
    return {"respaldo": [f"{x[:5]}-{x[5:]}" for x in r]}
@api.post("/2fa/quitar")
def quitar_2fa(d: m.Quitar2fa, bd: BD = Depends(obtener_bd, scope="function"), a: Actor = Depends(actor_sesion)):
    """Para cambiar de teléfono: pide contraseña y código, y permite activarlo otra vez. Los fallos cuentan para el bloqueo de la cuenta."""
    u = bd.exigir("SELECT * FROM usuario WHERE id = %s FOR UPDATE", a.id)
    if not u["totp_activo"]: raise ErrorNegocio("No tienes activo el código de verificación")
    if not verificar_clave(d.clave, u["clave_hash"]) or not comprobar_codigo(bd, u, d.codigo):
        n = u["intentos"] + 1; bd.ejecutar("UPDATE usuario SET intentos = %s, bloqueado = %s WHERE id = %s", n, n >= MAX_INTENTOS, a.id); a.auditar(bd, "Código de verificación incorrecto"); bd.con.commit()
        raise ErrorNegocio("La contraseña o el código no son correctos", 422)
    bd.ejecutar("UPDATE usuario SET totp_activo = false, totp_secreto = NULL, totp_respaldo = '{}', intentos = 0 WHERE id = %s", a.id); a.auditar(bd, "Quitó código de verificación")
    return {"ok": True}

@api.get("/yo")
def yo(bd: BD = Depends(obtener_bd, scope="function"), a: Actor = Depends(actor_sesion)):
    us = bd.todos("SELECT u.id, u.nombre, u.clues, u.partida_id, p.nombre partida FROM unidad u JOIN partida p ON p.id = u.partida_id WHERE u.id = ANY(%s) ORDER BY u.partida_id, u.nombre", a.unidades)
    return {"id": a.id, "usuario": a.usuario, "nombre": a.nombre, "perfil": a.perfil, "perfil_nombre": a.perfil_nombre, "organizacion": a.organizacion, "alcance": a.alcance,
            "debe_cambiar_clave": a.debe_cambiar_clave, "totp_activo": a.totp_activo, "exige_2fa": a.exige_2fa, "minutos_inactividad": config.minutos_inactividad, "permisos": sorted(a.permisos), "unidades": us}

# ───────── Tablero y reportes ─────────
def periodo(desde: date | None = None, hasta: date | None = None) -> tuple[date, date]:
    h = datetime.now(ZONA).date(); hasta = hasta or date(h.year, 12, 31); desde = desde or date(hasta.year, 1, 1)
    if desde > hasta:
        raise ErrorNegocio("La fecha inicial debe ser anterior a la final", 422)
    return desde, hasta

@api.get("/alertas")
def alertas(unidad_id: int | None = None, x: Ctx = Depends()):
    x.a.exigir("alertas.ver")
    return x.con.alertas(unidad_id)

@api.get("/tablero")
def tablero(p=Depends(periodo), unidad_id: int | None = None, contrato_id: int | None = None, area: str | None = None, x: Ctx = Depends()):
    x.a.exigir("tablero.ver")
    return {**x.con.tablero(*p, unidad_id, contrato_id, area), "desde": p[0], "hasta": p[1]}

@api.get("/reporte.{formato}")
def reporte(formato: str, p=Depends(periodo), unidad_id: int | None = None, contrato_id: int | None = None, area: str | None = None, x: Ctx = Depends()):
    x.a.exigir("reporte.exportar")
    t = x.con.tablero(*p, unidad_id, contrato_id, area)
    x.a.auditar(x.bd, "Descargó reporte", formato=formato, desde=str(p[0]), hasta=str(p[1]))
    nombre = f"Reporte {p[0]:%Y%m%d}-{p[1]:%Y%m%d}"
    if formato == "pdf":
        alc = x.bd.valor("SELECT nombre FROM unidad WHERE id = %s", unidad_id) if unidad_id else f"{len(x.a.unidades)} unidades médicas"
        return archivo(x.doc.pdf_reporte(t, *p, alc), "application/pdf", nombre + ".pdf")
    if formato != "xlsx":
        raise ErrorNegocio("Formato no disponible", 404)
    q = lambda s, *a: x.bd.todos(s, *a)
    hojas = {"Procedimientos 4.10": x.con.detalle(*p, unidad_id, contrato_id, area), "Consumo por unidad": t["por_unidad"], "Por área": t["por_area"], "Tipo de procedimiento": t["por_procedimiento"], "Insumos más usados": t["insumos"],
             "Médico tratante": t["por_medico"], "Tendencia mensual": t["mensual"], "Presupuesto": t.get("presupuesto", []), "Mensual por unidad": t.get("mensual_unidad", []),
             "Existencias": q("SELECT u.nombre unidad, e.clave, e.nombre insumo, disponible, reservada, en_sala, consumida, minimo, proxima_caducidad FROM v_existencia e JOIN unidad u ON u.id = e.unidad_id WHERE unidad_id = ANY(%s) ORDER BY 1, renglon", x.us(unidad_id)),
             "Equipo médico": q("SELECT u.nombre unidad, codigo, e.nombre equipo, tipo, marca, modelo, serie, anio_fabricacion, fecha_instalacion, estado FROM equipo e JOIN unidad u ON u.id = e.unidad_id WHERE unidad_id = ANY(%s) ORDER BY 1, 2", x.us(unidad_id)) if x.a.puede("equipo.ver") else []}
    return archivo(hoja_excel(hojas), XLSX, nombre + ".xlsx", True)

# ───────── Catálogos de consulta ─────────
@api.get("/catalogos")
def catalogos(x: Ctx = Depends()):
    ps = [f["partida_id"] for f in x.bd.todos("SELECT DISTINCT partida_id FROM unidad WHERE id = ANY(%s)", x.a.unidades)]
    precio = "b.precio_unitario" if x.a.puede("presupuesto.ver") else "NULL::numeric AS precio_unitario"
    val: dict = {}
    for v in x.bd.todos("SELECT id, catalogo, clave, nombre, activo FROM catalogo_valor ORDER BY catalogo, nombre"): val.setdefault(v["catalogo"], []).append(v)
    return {"bienes": x.bd.todos(f"SELECT b.id, b.partida_id, b.renglon, b.clave, b.nombre, b.descripcion, b.unidad_medida, b.tipo, b.requiere_autorizacion, b.maximo_contrato, b.activo, {precio} FROM bien b WHERE b.partida_id = ANY(%s) ORDER BY b.partida_id, b.renglon", ps),
            "procedimientos": x.bd.todos("""SELECT p.*, a.nombre area_nombre, coalesce((SELECT json_object_agg(unidad_id, estimado_anual) FROM procedimiento_unidad WHERE procedimiento_id = p.id), '{}') unidades,
                coalesce((SELECT json_agg(json_build_object('bien_id', bien_id, 'cantidad', cantidad)) FROM paquete_bien WHERE procedimiento_id = p.id), '[]') paquete
                FROM procedimiento p JOIN area_servicio a ON a.clave = p.area WHERE partida_id = ANY(%s) ORDER BY p.clave""", ps),
            "areas": x.bd.todos("SELECT * FROM area_servicio ORDER BY nombre"), "partidas": x.bd.todos("SELECT * FROM partida WHERE id = ANY(%s) ORDER BY id", ps),
            "contratos": x.bd.todos("SELECT id, numero, partida_id FROM contrato WHERE partida_id = ANY(%s) ORDER BY id", ps), "listas": x.bd.todos("SELECT * FROM catalogo ORDER BY nombre"), "valores": val}

# ───────── Abasto y almacén ─────────
REQ = """SELECT r.id, r.folio, r.estado, r.urgente, r.notas, r.motivo_rechazo, r.creado_en, r.solicito solicito_id, u.nombre unidad, r.unidad_id, s.nombre solicito, a.nombre autorizo, c.id compra_id, c.folio compra, c.proveedor, c.estado compra_estado, c.compro compro_id
         FROM requisicion r JOIN unidad u ON u.id = r.unidad_id JOIN usuario s ON s.id = r.solicito LEFT JOIN usuario a ON a.id = r.autorizo LEFT JOIN compra c ON c.requisicion_id = r.id"""

@api.get("/requisiciones")
def requisiciones(unidad_id: int | None = None, x: Ctx = Depends()):
    x.a.exigir("requisicion.ver")
    return x.bd.todos(REQ + " WHERE r.unidad_id = ANY(%s) ORDER BY r.id DESC LIMIT 300", x.us(unidad_id))

@api.get("/requisiciones/{id}")
def requisicion(id: int, x: Ctx = Depends()):
    x.a.exigir("requisicion.ver")
    r = x.bd.exigir(REQ + " WHERE r.id = %s", id, que="Requisición"); x.a.exigir_unidad(r["unidad_id"])
    r["detalle"] = x.bd.todos("SELECT d.*, b.clave, b.nombre, b.unidad_medida, b.partida_id FROM requisicion_detalle d JOIN bien b ON b.id = d.bien_id WHERE requisicion_id = %s ORDER BY b.renglon", id)
    r["lotes"] = x.bd.todos("SELECT l.*, b.clave, b.nombre FROM lote l JOIN bien b ON b.id = l.bien_id WHERE compra_id = %s ORDER BY l.id", r["compra_id"]) if r["compra_id"] else []
    return r

@api.post("/requisiciones", status_code=201)
def nueva_requisicion(d: m.Requisicion, x: Ctx = Depends()): return x.op.crear_requisicion(d.unidad_id, [r.model_dump() for r in d.renglones], d.urgente, d.notas)
@api.post("/requisiciones/{id}/resolver")
def resolver(id: int, d: m.Resolucion, x: Ctx = Depends()): x.op.resolver_requisicion(id, d.autorizar, d.cantidades, d.motivo); return {"ok": True}
@api.post("/compras", status_code=201)
def comprar(d: m.Compra, x: Ctx = Depends()): return x.op.registrar_compra(d.requisicion_id, d.proveedor, [l.model_dump() for l in d.lotes])
@api.post("/compras/{id}/recibir")
def recibir(id: int, d: m.Recepcion, x: Ctx = Depends()): return x.op.recibir_compra(id, [c.model_dump() for c in d.cotejo])
@api.get("/compras/{id}/etiquetas.pdf")
def etiquetas(id: int, x: Ctx = Depends()): return archivo(x.doc.etiquetas_piezas(id), "application/pdf", f"Etiquetas {id}.pdf")
@api.get("/compras/{id}/etiquetas.zpl")
def etiquetas_rfid(id: int, ppp: Literal["203", "300"] = "203", x: Ctx = Depends()): return archivo(x.doc.etiquetas_rfid(id, int(ppp)), "application/octet-stream", f"Etiquetas RFID {id}.zpl", True)

@api.get("/entradas")
def entradas(unidad_id: int, x: Ctx = Depends()):
    x.a.exigir("almacen.ver"); x.a.exigir_unidad(unidad_id)
    return x.bd.todos("""SELECT c.id, c.folio, c.recibido_en, c.proveedor, c.documento, b.clave, b.nombre, l.lote, l.caducidad, l.recibida piezas, u.nombre recibio, (SELECT min(codigo) FROM pieza WHERE lote_id = l.id) primero, (SELECT max(codigo) FROM pieza WHERE lote_id = l.id) ultimo
        FROM compra c JOIN lote l ON l.compra_id = c.id JOIN bien b ON b.id = l.bien_id JOIN usuario u ON u.id = c.recibio WHERE c.requisicion_id IS NULL AND c.unidad_id = %s ORDER BY c.id DESC LIMIT 200""", unidad_id)
@api.get("/bienes/{id}/lotes")
def lotes_conocidos(id: int, x: Ctx = Depends()):
    """Lo último capturado de este insumo, para no volver a escribirlo."""
    x.a.exigir("almacen.recibir")
    return x.bd.todos("""SELECT * FROM (SELECT DISTINCT ON (upper(l.lote)) l.id, l.lote, l.caducidad, l.marca, l.modelo, l.registro_sanitario, c.proveedor FROM lote l JOIN compra c ON c.id = l.compra_id
        WHERE l.bien_id = %s ORDER BY upper(l.lote), l.id DESC) t ORDER BY id DESC LIMIT 20""", id)
@api.post("/entradas", status_code=201)
def entrada(d: m.Entrada, x: Ctx = Depends()): v = d.model_dump(); return x.op.entrada_directa(v.pop("unidad_id"), v.pop("bien_id"), v.pop("cantidad"), v)

@api.get("/existencias")
def existencias(unidad_id: int, x: Ctx = Depends()):
    x.a.exigir("almacen.ver", "cirugia.solicitar"); x.a.exigir_unidad(unidad_id)
    # en_camino: pedido en esta unidad que aún no entra al almacén. contrato_pedido: lo pedido en toda la partida (estado) contra el tope de piezas, si lo hay.
    return x.bd.todos("""SELECT e.*, coalesce(p.en_camino, 0)::int en_camino, b.maximo_contrato, (coalesce(p.contrato_pedido, 0) + coalesce(i.piezas, 0))::int contrato_pedido
        FROM v_existencia e JOIN bien b ON b.id = e.bien_id LEFT JOIN (SELECT d.bien_id, sum(coalesce(d.autorizada, d.cantidad)) contrato_pedido,
            sum(coalesce(d.autorizada, d.cantidad)) FILTER (WHERE q.unidad_id = %s AND q.estado <> 'RECIBIDA') en_camino
            FROM requisicion_detalle d JOIN requisicion q ON q.id = d.requisicion_id WHERE q.estado <> 'RECHAZADA' GROUP BY d.bien_id) p ON p.bien_id = e.bien_id
            LEFT JOIN (SELECT l.bien_id, sum(l.recibida) piezas FROM lote l JOIN compra c ON c.id = l.compra_id WHERE c.requisicion_id IS NULL GROUP BY l.bien_id) i ON i.bien_id = e.bien_id
        WHERE e.unidad_id = %s ORDER BY e.renglon""", unidad_id, unidad_id)

@api.get("/piezas")
def piezas(unidad_id: int, bien_id: int | None = None, estado: str | None = None, x: Ctx = Depends()):
    x.a.exigir("almacen.ver", "almacen.devolucion"); x.a.exigir_unidad(unidad_id)
    return x.bd.todos("""SELECT p.id, p.codigo, p.epc, p.estado, p.caducidad, p.entrada_en, b.clave, b.nombre, l.lote, l.marca, l.modelo, l.registro_sanitario, s.folio solicitud FROM pieza p JOIN bien b ON b.id = p.bien_id JOIN lote l ON l.id = p.lote_id
        LEFT JOIN solicitud s ON s.id = p.solicitud_id WHERE p.unidad_id = %s AND (%s::int IS NULL OR p.bien_id = %s) AND (%s::text IS NULL OR p.estado = %s) ORDER BY p.caducidad NULLS LAST, p.entrada_en, p.id LIMIT 500""", unidad_id, bien_id, bien_id, estado, estado)

@api.get("/trazabilidad/{codigo}")
def trazabilidad(codigo: str, x: Ctx = Depends()):
    x.a.exigir("almacen.ver")
    p = x.bd.exigir("""SELECT p.id, p.codigo, p.epc, p.estado, p.caducidad, p.unidad_id, u.nombre unidad, b.clave, b.nombre, b.descripcion, l.lote, l.marca, l.modelo, l.registro_sanitario, c.folio compra, c.documento, c.proveedor, r.folio requisicion
        FROM pieza p JOIN unidad u ON u.id = p.unidad_id JOIN bien b ON b.id = p.bien_id JOIN lote l ON l.id = p.lote_id JOIN compra c ON c.id = l.compra_id LEFT JOIN requisicion r ON r.id = c.requisicion_id WHERE p.codigo = upper(%s) OR p.epc = upper(%s)""", codigo, codigo, que="Pieza")
    x.a.exigir_unidad(p["unidad_id"])
    p["movimientos"] = x.bd.todos("SELECT v.tipo, v.referencia, v.nota, v.creado_en, u.nombre usuario, n.nombre unidad FROM movimiento v JOIN usuario u ON u.id = v.usuario_id JOIN unidad n ON n.id = v.unidad_id WHERE pieza_id = %s ORDER BY v.id", p["id"])
    if x.a.puede("cirugia.ver"):
        p["cirugia"] = x.bd.uno(f"SELECT s.id, s.folio, {NOMBRE_PAC} paciente, pa.expediente FROM pieza p JOIN solicitud s ON s.id = p.solicitud_id JOIN paciente pa ON pa.id = s.paciente_id WHERE p.id = %s", p["id"])
    x.a.auditar(x.bd, "Consultó trazabilidad", "pieza", p["id"], p["codigo"], p["unidad_id"])
    return p

@api.post("/devoluciones")
def devoluciones(d: m.CodigosUnidad, x: Ctx = Depends()): return x.op.confirmar_devolucion(d.codigos, d.unidad_id)
@api.get("/traslados")
def traslados(x: Ctx = Depends()):
    x.a.exigir("almacen.ver")
    return x.bd.todos("""SELECT t.*, o.nombre origen, d.nombre destino, e.nombre envia, (SELECT count(*) FROM traslado_pieza WHERE traslado_id = t.id) piezas FROM traslado t JOIN unidad o ON o.id = t.origen_id JOIN unidad d ON d.id = t.destino_id
                         JOIN usuario e ON e.id = t.envio WHERE origen_id = ANY(%s) OR destino_id = ANY(%s) ORDER BY t.id DESC LIMIT 200""", x.a.unidades, x.a.unidades)
@api.post("/traslados", status_code=201)
def trasladar(d: m.Traslado, x: Ctx = Depends()): return x.op.trasladar(d.origen_id, d.destino_id, d.codigos)
@api.post("/traslados/{id}/recibir")
def recibir_traslado(id: int, x: Ctx = Depends()): x.op.recibir_traslado(id); return {"ok": True}
@api.post("/bajas")
def baja(d: m.Baja, x: Ctx = Depends()): x.op.dar_baja(d.codigo, d.unidad_id, d.motivo); return {"ok": True}

@api.put("/parametros")
def parametros(d: m.Parametro, x: Ctx = Depends()):
    x.a.exigir("almacen.parametros"); x.a.exigir_unidad(d.unidad_id)
    if d.maximo is not None and d.maximo < d.minimo:
        raise ErrorNegocio("El máximo no puede ser menor que el mínimo", 422)
    x.bd.ejecutar("""INSERT INTO stock_parametro VALUES (%s,%s,%s,%s,%s) ON CONFLICT (unidad_id, bien_id) DO UPDATE SET minimo = excluded.minimo, maximo = excluded.maximo, reserva_urgencia = excluded.reserva_urgencia""",
                  d.unidad_id, d.bien_id, d.minimo, d.maximo, d.reserva_urgencia)
    x.a.auditar(x.bd, "Cambió mínimos de inventario", "bien", d.bien_id, None, d.unidad_id, minimo=d.minimo, reserva=d.reserva_urgencia)
    return {"ok": True}

# ───────── RFID ─────────
@api.post("/rfid/lecturas")
def lecturas(d: m.LecturaRFID, x_llave: str = Header(max_length=100), bd: BD = Depends(obtener_bd, scope="function")):
    """La consumen los lectores UHF, sin sesión de usuario, con la llave del dispositivo."""
    return registrar_lecturas(bd, resumen(x_llave), d.epcs)
@api.get("/rfid/vivo")
def rfid_vivo(unidad_id: int, segundos: int = Query(60, ge=5, le=600), lector_id: int | None = None, x: Ctx = Depends()): return x.rf.en_vivo(unidad_id, segundos, lector_id)
@api.get("/rfid/conteos")
def conteos(unidad_id: int, x: Ctx = Depends()): return x.rf.conteos(unidad_id)
@api.post("/rfid/conteos", status_code=201)
def abrir_conteo(d: m.ConteoRfid, x: Ctx = Depends()): return x.rf.abrir_conteo(d.unidad_id, d.lector_id)
@api.get("/rfid/conteos/{id}")
def conteo(id: int, x: Ctx = Depends()): return x.rf.conteo(id)
@api.post("/rfid/conteos/{id}/piezas")
def marcar_conteo(id: int, d: m.Codigos, x: Ctx = Depends()): x.rf.marcar(id, d.codigos); return {"ok": True}
@api.post("/rfid/conteos/{id}/cerrar")
def cerrar_conteo(id: int, d: m.CierreConteo, x: Ctx = Depends()): return x.rf.cerrar_conteo(id, d.nota)
@api.post("/rfid/conteos/{id}/cancelar")
def cancelar_conteo(id: int, x: Ctx = Depends()): x.rf.cancelar_conteo(id); return {"ok": True}

# ───────── Pacientes y cirugías ─────────
@api.get("/pacientes")
def pacientes(unidad_id: int, q: str = "", x: Ctx = Depends()):
    x.a.exigir("cirugia.ver"); x.a.exigir_unidad(unidad_id)
    return x.bd.todos(f"""SELECT pa.*, {NOMBRE_PAC} nombre_completo, (SELECT count(*) FROM solicitud WHERE paciente_id = pa.id)::int procedimientos FROM paciente pa WHERE pa.unidad_id = %s
        AND (pa.expediente ILIKE %s OR pa.curp ILIKE %s OR {NOMBRE_PAC} ILIKE %s) ORDER BY pa.id DESC LIMIT 25""", unidad_id, *[f"%{q.strip()}%"] * 3)
@api.post("/pacientes", status_code=201)
def nuevo_paciente(d: m.Paciente, x: Ctx = Depends()): return x.op.registrar_paciente(d.model_dump())

SOL = f"""SELECT s.*, {NOMBRE_PAC} paciente, pa.expediente, pa.curp, pa.fecha_nacimiento, pa.sexo, extract(year FROM age(s.fecha_cirugia, pa.fecha_nacimiento))::int edad, pr.nombre procedimiento, pr.clave procedimiento_clave, u.nombre unidad, m.nombre medico, tc.nombre tecnico,
          c.id cedula_id, c.folio cedula, c.estado cedula_estado FROM solicitud s JOIN paciente pa ON pa.id = s.paciente_id JOIN procedimiento pr ON pr.id = s.procedimiento_id JOIN unidad u ON u.id = s.unidad_id JOIN usuario m ON m.id = s.medico_id
          LEFT JOIN usuario tc ON tc.id = s.tecnico_id LEFT JOIN cedula c ON c.solicitud_id = s.id"""

@api.get("/cirugias")
def cirugias(unidad_id: int | None = None, estado: str | None = None, q: str = "", x: Ctx = Depends()):
    x.a.exigir("cirugia.ver")
    abiertas = "s.estado NOT IN ('CON_CEDULA','CANCELADA')"
    w = {"ABIERTAS": abiertas, "TODAS": "true"}.get(estado or "ABIERTAS", "s.estado = %s"); p = [] if "%s" not in w else [estado]
    return x.bd.todos(f"{SOL} WHERE s.unidad_id = ANY(%s) AND {w} AND (s.folio ILIKE %s OR pa.expediente ILIKE %s OR {NOMBRE_PAC} ILIKE %s) ORDER BY {abiertas} DESC, CASE WHEN {abiertas} THEN s.fecha_cirugia END, s.fecha_cirugia DESC LIMIT 300",
                      x.us(unidad_id), *p, *[f"%{q.strip()}%"] * 3)

@api.get("/cirugias/{id}")
def cirugia(id: int, x: Ctx = Depends()):
    x.a.exigir("cirugia.ver")
    s = x.bd.exigir(SOL + " WHERE s.id = %s", id, que="Solicitud"); x.a.exigir_unidad(s["unidad_id"])
    s["bienes"] = x.bd.todos("""SELECT sb.*, b.clave, b.nombre, b.tipo, b.unidad_medida, b.requiere_autorizacion, a.nombre autorizo,
        (SELECT coalesce(json_object_agg(estado, n), '{}') FROM (SELECT estado, count(*) n FROM pieza WHERE solicitud_id = sb.solicitud_id AND bien_id = sb.bien_id GROUP BY estado) z) piezas
        FROM solicitud_bien sb JOIN bien b ON b.id = sb.bien_id LEFT JOIN usuario a ON a.id = sb.autorizado_por WHERE sb.solicitud_id = %s ORDER BY b.renglon""", id)
    s["piezas"] = x.bd.todos("SELECT p.codigo, p.epc, p.estado, p.bien_id, b.nombre, l.lote, p.caducidad FROM pieza p JOIN bien b ON b.id = p.bien_id JOIN lote l ON l.id = p.lote_id WHERE p.solicitud_id = %s ORDER BY b.renglon, p.caducidad NULLS LAST, p.id", id)
    s["historia"] = x.bd.todos("SELECT b.accion, b.creado_en, u.nombre usuario FROM bitacora b LEFT JOIN usuario u ON u.id = b.usuario_id WHERE entidad = 'solicitud' AND entidad_id = %s AND accion <> 'Consultó expediente' ORDER BY b.id", id)
    x.a.auditar(x.bd, "Consultó expediente", "solicitud", id, s["folio"], s["unidad_id"])
    return s

@api.post("/cirugias", status_code=201)
def nueva_cirugia(d: m.Solicitud, x: Ctx = Depends()):
    v = d.model_dump(); return x.op.crear(v, v.pop("bienes"))
@api.post("/cirugias/{id}/reintentar")
def reintentar(id: int, x: Ctx = Depends()): return x.op.reintentar(id)
@api.post("/cirugias/{id}/cancelar")
def cancelar(id: int, d: m.Motivo, x: Ctx = Depends()): x.op.cancelar(id, d.motivo); return {"ok": True}
@api.post("/cirugias/{id}/autorizar/{bien_id}")
def autorizar_equipo(id: int, bien_id: int, x: Ctx = Depends()): x.op.autorizar_equipo(id, bien_id); return {"ok": True}
@api.post("/cirugias/{id}/acusar")
def acusar(id: int, x: Ctx = Depends()): x.op.acusar(id); return {"ok": True}
@api.post("/cirugias/{id}/surtir")
def surtir(id: int, d: m.Codigos, x: Ctx = Depends()): return x.op.surtir(id, d.codigos)
@api.post("/cirugias/{id}/iniciar")
def iniciar(id: int, x: Ctx = Depends()): x.op.iniciar(id); return {"ok": True}
@api.post("/cirugias/{id}/terminar")
def terminar(id: int, x: Ctx = Depends()): x.op.terminar(id); return {"ok": True}
@api.post("/cirugias/{id}/conciliar")
def conciliar(id: int, d: m.Conciliacion, x: Ctx = Depends()): return x.op.conciliar(id, [p.model_dump() for p in d.piezas], [e.model_dump() for e in d.equipos], d.series)
@api.post("/cirugias/{id}/cedula", status_code=201)
def generar_cedula(id: int, x: Ctx = Depends()): return x.op.generar_cedula(id)
@api.get("/cirugias/{id}/solicitud.pdf")
def pdf_solicitud(id: int, x: Ctx = Depends()): return archivo(x.doc.pdf_solicitud(id), "application/pdf", f"Solicitud {id}.pdf")

# ───────── Cédulas y cortes ─────────
@api.get("/cedulas")
def cedulas(unidad_id: int | None = None, x: Ctx = Depends()):
    x.a.exigir("cedula.ver")
    monto = "c.subtotal" if x.a.puede("presupuesto.ver") or x.a.puede("cedula.generar") else "NULL::numeric AS subtotal"
    return x.bd.todos(f"""SELECT c.id, c.folio, c.estado, {monto}, c.generada_en, c.motivo_rechazo, s.id solicitud_id, s.folio solicitud, s.fecha_cirugia, {NOMBRE_PAC} paciente, u.nombre unidad, s.unidad_id, k.folio corte FROM cedula c JOIN solicitud s ON s.id = c.solicitud_id
        JOIN paciente pa ON pa.id = s.paciente_id JOIN unidad u ON u.id = s.unidad_id LEFT JOIN corte k ON k.id = c.corte_id WHERE s.unidad_id = ANY(%s) ORDER BY c.id DESC LIMIT 400""", x.us(unidad_id))
@api.get("/cedulas/{id}/cedula.pdf")
def pdf_cedula(id: int, x: Ctx = Depends()): return archivo(x.doc.pdf_cedula(id), "application/pdf", f"Cédula {id}.pdf")
@api.post("/cedulas/{id}/firmada")
def cedula_firmada(id: int, archivo: UploadFile = File(), x: Ctx = Depends()):
    x.doc.guardar("cedula", id, "CEDULA_FIRMADA", archivo.filename or "cedula", archivo.content_type or "", archivo.file.read(config.max_archivo + 1)); x.op.firmar_cedula(id); return {"ok": True}
@api.post("/cedulas/{id}/validar")
def validar_cedula(id: int, d: m.Validacion, x: Ctx = Depends()): x.op.validar_cedula(id, d.aprobar, d.motivo); return {"ok": True}
@api.get("/cortes")
def cortes(x: Ctx = Depends()):
    x.a.exigir("cedula.ver"); x.a.exigir("presupuesto.ver")
    return x.bd.todos("SELECT k.*, u.nombre unidad, (SELECT count(*) FROM cedula WHERE corte_id = k.id)::int cedulas FROM corte k JOIN unidad u ON u.id = k.unidad_id WHERE k.unidad_id = ANY(%s) ORDER BY k.id DESC", x.a.unidades)
@api.post("/cortes", status_code=201)
def nuevo_corte(d: m.Corte, x: Ctx = Depends()): return x.op.corte_mensual(d.unidad_id, d.anio, d.mes, d.cfdi_uuid)

# ───────── Expediente digital ─────────
@api.get("/documentos/{entidad}/{id}")
def documentos(entidad: str, id: int, x: Ctx = Depends()): return x.doc.listar(entidad, id)
@api.post("/documentos/{entidad}/{id}", status_code=201)
def subir(entidad: str, id: int, tipo: str = Form(max_length=40), archivo: UploadFile = File(), x: Ctx = Depends()):
    return x.doc.guardar(entidad, id, tipo, archivo.filename or "documento", archivo.content_type or "", archivo.file.read(config.max_archivo + 1))
@api.get("/documento/{id}")
def descargar(id: int, x: Ctx = Depends()):
    d, datos = x.doc.abrir(id); return archivo(datos, d["mime"], d["nombre"], "xml" in d["mime"])

# ───────── Equipos y mesa de ayuda ─────────
@api.get("/equipos")
def equipos(unidad_id: int | None = None, x: Ctx = Depends()):
    x.a.exigir("equipo.ver", "ticket.crear")
    return x.bd.todos("""SELECT e.*, u.nombre unidad, (SELECT min(programado) FROM mantenimiento WHERE equipo_id = e.id AND estado = 'PROGRAMADO') proximo_mantenimiento,
        (SELECT max(realizado) FROM mantenimiento WHERE equipo_id = e.id AND tipo = 'PREVENTIVO') ultimo_mantenimiento FROM equipo e JOIN unidad u ON u.id = e.unidad_id WHERE e.unidad_id = ANY(%s) ORDER BY e.tipo, e.codigo""", x.us(unidad_id))
@api.get("/equipos/{id}/mantenimientos")
def mantenimientos(id: int, x: Ctx = Depends()):
    x.a.exigir("equipo.ver"); x.op._equipo(id)
    return x.bd.todos("SELECT m.*, u.nombre realizo_nombre, (SELECT max(id) FROM documento WHERE entidad = 'mantenimiento' AND entidad_id = m.id) orden_id FROM mantenimiento m LEFT JOIN usuario u ON u.id = m.realizo WHERE equipo_id = %s ORDER BY programado DESC", id)
@api.put("/equipos/{id}")
def editar_equipo(id: int, d: m.Equipo, x: Ctx = Depends()): x.op.actualizar(id, d.model_dump()); return {"ok": True}
@api.post("/equipos/{id}/mantenimientos", status_code=201)
def programar(id: int, d: m.Programa, x: Ctx = Depends()): x.op.programar(id, d.fechas, d.notas); return {"ok": True}
@api.post("/mantenimientos/{id}/cerrar")
def cerrar_mto(id: int, d: m.CierreMto, x: Ctx = Depends()): x.op.cerrar_mantenimiento(id, d.realizado, d.notas); return {"ok": True}
@api.get("/equipos/{id}/etiqueta.pdf")
def etiqueta(id: int, x: Ctx = Depends()): return archivo(x.doc.etiqueta_equipo(id), "application/pdf", f"Etiqueta equipo {id}.pdf")

@api.get("/tickets")
def tickets(unidad_id: int | None = None, x: Ctx = Depends()):
    x.a.exigir("ticket.crear", "ticket.atender", "equipo.ver")
    return x.bd.todos("""SELECT t.*, u.nombre unidad, e.nombre equipo, e.codigo equipo_codigo, b.nombre insumo, b.clave insumo_clave, r.nombre reporto_nombre, a.nombre atiende_nombre, (t.estado <> 'CERRADO' AND t.limite_en < now()) OR (t.cerrado_en > t.limite_en) vencido FROM ticket t LEFT JOIN bien b ON b.id = t.bien_id JOIN unidad u ON u.id = t.unidad_id
        LEFT JOIN equipo e ON e.id = t.equipo_id JOIN usuario r ON r.id = t.reporto LEFT JOIN usuario a ON a.id = t.atiende WHERE t.unidad_id = ANY(%s) ORDER BY t.estado = 'CERRADO', t.limite_en LIMIT 300""", x.us(unidad_id))
@api.post("/tickets", status_code=201)
def nuevo_ticket(d: m.Ticket, x: Ctx = Depends()): return x.op.abrir_ticket(d.unidad_id, d.tipo, d.equipo_id, d.descripcion, d.bien_id)
@api.post("/tickets/{id}/avanzar")
def avanzar_ticket(id: int, d: m.Solucion, x: Ctx = Depends()): x.op.mover_ticket(id, d.solucion); return {"ok": True}

@api.get("/tecnicos")
def tecnicos(x: Ctx = Depends()):
    x.a.exigir("tecnico.solicitar", "tecnico.asignar", "cirugia.acusar")
    return {"solicitudes": x.bd.todos("""SELECT t.*, u.nombre unidad, s.nombre solicito_nombre, a.nombre tecnico FROM solicitud_tecnico t JOIN unidad u ON u.id = t.unidad_id JOIN usuario s ON s.id = t.solicito LEFT JOIN usuario a ON a.id = t.tecnico_id WHERE t.unidad_id = ANY(%s) ORDER BY t.id DESC LIMIT 200""", x.a.unidades),
            "disponibles": x.bd.todos("SELECT DISTINCT u.id, u.nombre FROM usuario u JOIN usuario_alcance a ON a.usuario_id = u.id LEFT JOIN unidad n ON n.partida_id = a.partida_id WHERE u.perfil = 'TECNICO' AND u.activo AND coalesce(a.unidad_id, n.id) = ANY(%s) ORDER BY u.nombre", x.a.unidades) if x.a.puede("tecnico.asignar") else []}
@api.post("/tecnicos", status_code=201)
def pedir_tecnico(d: m.PedirTecnico, x: Ctx = Depends()): return x.op.pedir_tecnico(d.unidad_id, d.requerido_en, d.motivo)
@api.post("/tecnicos/{id}/asignar")
def asignar(id: int, d: m.Asignar, x: Ctx = Depends()): x.op.asignar_tecnico(id, d.tecnico_id); return {"ok": True}

# ───────── Supervisión semanal ─────────
@api.get("/semanal")
def semanal(unidad_id: int | None = None, x: Ctx = Depends()):
    x.a.exigir("inventario.revisar", "inventario.validar", "incidencia.registrar", "reporte.exportar"); us = x.us(unidad_id)
    return {"revisiones": x.bd.todos("SELECT r.*, u.nombre unidad, q.nombre reviso_nombre, v.nombre valido_nombre FROM revision_inventario r JOIN unidad u ON u.id = r.unidad_id JOIN usuario q ON q.id = r.reviso LEFT JOIN usuario v ON v.id = r.valido WHERE r.unidad_id = ANY(%s) ORDER BY r.id DESC LIMIT 100", us),
            "incidencias": x.bd.todos("SELECT i.*, u.nombre unidad, q.nombre reporto_nombre, v.nombre tipo_nombre FROM incidencia i JOIN unidad u ON u.id = i.unidad_id JOIN usuario q ON q.id = i.reporto LEFT JOIN catalogo_valor v ON v.catalogo = 'INCIDENCIA' AND v.clave = i.tipo WHERE i.unidad_id = ANY(%s) ORDER BY i.id DESC LIMIT 200", us)}
@api.get("/semanal/{id}")
def revision(id: int, x: Ctx = Depends()):
    r = x.bd.exigir("SELECT * FROM revision_inventario WHERE id = %s", id, que="Revisión"); x.a.exigir("inventario.revisar", "inventario.validar", "reporte.exportar"); x.a.exigir_unidad(r["unidad_id"])
    r["detalle"] = x.bd.todos("SELECT d.*, b.clave, b.nombre FROM revision_detalle d JOIN bien b ON b.id = d.bien_id WHERE revision_id = %s ORDER BY b.renglon", id)
    return r
@api.post("/semanal", status_code=201)
def revisar(d: m.Revision, x: Ctx = Depends()): return x.op.revisar_inventario(d.unidad_id, [c.model_dump() for c in d.conteo], d.observaciones)
@api.post("/semanal/{id}/validar")
def validar_rev(id: int, x: Ctx = Depends()): x.op.validar_revision(id); return {"ok": True}
@api.post("/incidencias", status_code=201)
def incidencia(d: m.Incidencia, x: Ctx = Depends()):
    x.a.exigir("incidencia.registrar"); x.a.exigir_unidad(d.unidad_id)
    return {"folio": x.op.registrar_incidencia(d.unidad_id, d.tipo, d.descripcion)}

# ───────── Administración ─────────
@api.get("/usuarios")
def usuarios(x: Ctx = Depends()):
    x.a.exigir("usuario.gestionar")
    return {"usuarios": x.bd.todos("""SELECT u.id, u.usuario, u.nombre, u.correo, u.perfil, p.nombre perfil_nombre, p.organizacion, u.bloqueado, u.activo, u.totp_activo, coalesce((SELECT array_agg(unidad_id) FROM usuario_alcance WHERE usuario_id = u.id AND unidad_id IS NOT NULL), '{}') unidades,
              coalesce((SELECT array_agg(partida_id) FROM usuario_alcance WHERE usuario_id = u.id AND partida_id IS NOT NULL), '{}') partidas FROM usuario u JOIN perfil p ON p.clave = u.perfil ORDER BY p.organizacion DESC, p.nombre, u.nombre"""),
            "perfiles": x.bd.todos("SELECT p.*, coalesce((SELECT array_agg(permiso ORDER BY permiso) FROM perfil_permiso WHERE perfil = p.clave), '{}') permisos FROM perfil p ORDER BY organizacion DESC, nombre"), "permisos": x.bd.todos("SELECT * FROM permiso")}

def _alcance(x: Ctx, uid: int, perfil: str, unidades: list[int], partidas: list[int]) -> None:
    alc = x.bd.exigir("SELECT alcance FROM perfil WHERE clave = %s AND activo", perfil, que="Perfil")["alcance"]
    if alc != "GLOBAL" and not (unidades or partidas):
        raise ErrorNegocio("Asigna al menos una unidad o partida a este perfil", 422)
    x.bd.ejecutar("DELETE FROM usuario_alcance WHERE usuario_id = %s", uid)
    if alc != "GLOBAL":
        x.bd.muchos("INSERT INTO usuario_alcance VALUES (%s,%s,%s)", [(uid, u, None) for u in set(unidades)] + [(uid, None, p) for p in set(partidas)])

@api.post("/usuarios", status_code=201)
def nuevo_usuario(d: m.UsuarioNuevo, x: Ctx = Depends()):
    x.a.exigir("usuario.gestionar"); validar_clave_nueva(d.clave_temporal)
    if x.bd.uno("SELECT 1 FROM usuario WHERE usuario = %s", d.usuario):
        raise ErrorNegocio("Ese nombre de usuario ya existe")
    x.bd.exigir("SELECT 1 FROM perfil WHERE clave = %s", d.perfil, que="Perfil")
    uid = x.bd.valor("INSERT INTO usuario (usuario, nombre, correo, cedula_profesional, perfil, clave_hash) VALUES (%s,%s,%s,%s,%s,%s) RETURNING id", d.usuario, d.nombre, d.correo, d.cedula_profesional, d.perfil, cifrar_clave(d.clave_temporal))
    _alcance(x, uid, d.perfil, d.unidades, d.partidas); x.a.auditar(x.bd, "Creó usuario", "usuario", uid, d.usuario, perfil=d.perfil)
    return {"id": uid}

@api.patch("/usuarios/{id}")
def editar_usuario(id: int, d: m.UsuarioCambio, x: Ctx = Depends()):
    x.a.exigir("usuario.gestionar")
    u = x.bd.exigir("SELECT * FROM usuario WHERE id = %s FOR UPDATE", id, que="Usuario")
    if id == x.a.id and (d.activo is False or (d.perfil and d.perfil != u["perfil"])):
        raise ErrorNegocio("No puedes desactivarte ni cambiar tu propio perfil")
    if d.clave_temporal:
        validar_clave_nueva(d.clave_temporal)
        x.bd.ejecutar("UPDATE usuario SET clave_hash = %s, debe_cambiar_clave = true, bloqueado = false, intentos = 0 WHERE id = %s", cifrar_clave(d.clave_temporal), id)
    if d.desbloquear:
        x.bd.ejecutar("UPDATE usuario SET bloqueado = false, intentos = 0 WHERE id = %s", id)
    if d.quitar_2fa and id == x.a.id:
        raise ErrorNegocio("El tuyo se cambia en Seguridad de la cuenta, con tu código")
    if d.quitar_2fa:
        x.bd.ejecutar("UPDATE usuario SET totp_activo = false, totp_secreto = NULL, totp_respaldo = '{}' WHERE id = %s", id)
        x.a.auditar(x.bd, "Restableció código de verificación", "usuario", id, u["usuario"])
    x.bd.ejecutar("UPDATE usuario SET nombre = coalesce(%s, nombre), perfil = coalesce(%s, perfil), activo = coalesce(%s, activo) WHERE id = %s", d.nombre, d.perfil, d.activo, id)
    if d.unidades is not None or d.partidas is not None or d.perfil:
        _alcance(x, id, d.perfil or u["perfil"], d.unidades or [], d.partidas or [])
    if d.activo is False or d.clave_temporal or d.perfil or d.quitar_2fa:
        x.bd.ejecutar("DELETE FROM sesion WHERE usuario_id = %s", id)
    x.a.auditar(x.bd, "Editó usuario", "usuario", id, u["usuario"], cambios=[k for k, v in d.model_dump(exclude={"clave_temporal"}).items() if v not in (None, False)] + (["clave"] if d.clave_temporal else []))
    return {"ok": True}

@api.put("/perfiles/{clave}/permisos")
def permisos_perfil(clave: str, d: m.PerfilPermisos, x: Ctx = Depends()):
    x.a.exigir("usuario.gestionar"); x.bd.exigir("SELECT 1 FROM perfil WHERE clave = %s", clave, que="Perfil")
    if clave == x.a.perfil and "usuario.gestionar" not in d.permisos:
        raise ErrorNegocio("Tu propio perfil debe conservar la gestión de usuarios")
    if d.exige_2fa is not None and d.exige_2fa != x.bd.valor("SELECT exige_2fa FROM perfil WHERE clave = %s", clave):
        x.bd.ejecutar("UPDATE perfil SET exige_2fa = %s WHERE clave = %s", d.exige_2fa, clave); x.a.auditar(x.bd, "Hizo obligatorio el código de verificación" if d.exige_2fa else "Hizo opcional el código de verificación", "perfil", None, clave)
    antes = {f["permiso"] for f in x.bd.todos("SELECT permiso FROM perfil_permiso WHERE perfil = %s", clave)}
    x.bd.ejecutar("DELETE FROM perfil_permiso WHERE perfil = %s", clave)
    x.bd.muchos("INSERT INTO perfil_permiso SELECT %s, clave FROM permiso WHERE clave = %s", [(clave, p) for p in set(d.permisos)])
    x.a.auditar(x.bd, "Cambió permisos de perfil", "perfil", None, clave, agregados=sorted(set(d.permisos) - antes), retirados=sorted(antes - set(d.permisos)))
    return {"ok": True}

@api.put("/bienes/{id}")
def editar_bien(id: int, d: m.Bien, x: Ctx = Depends()):
    x.a.exigir("catalogo.editar"); b = x.bd.exigir("SELECT * FROM bien WHERE id = %s", id, que="Bien")
    x.bd.ejecutar("UPDATE bien SET nombre = %s, precio_unitario = %s, maximo_contrato = %s, activo = %s WHERE id = %s", d.nombre, d.precio_unitario, d.maximo_contrato, d.activo, id)
    x.a.auditar(x.bd, "Editó insumo o equipo del catálogo", "bien", id, b["clave"], precio_anterior=str(b["precio_unitario"]), precio_nuevo=str(d.precio_unitario)); return {"ok": True}

@api.put("/procedimientos/{id}")
def editar_procedimiento(id: int, d: m.Procedimiento, x: Ctx = Depends()):
    """Con id 0 crea uno nuevo."""
    x.a.exigir("catalogo.editar")
    if not x.bd.uno("SELECT 1 FROM area_servicio WHERE clave = %s", d.area): raise ErrorNegocio("Área de servicio no válida", 422)
    if x.bd.uno("SELECT 1 FROM procedimiento WHERE (clave = %s OR (partida_id = %s AND nombre = %s)) AND id <> %s", d.clave, d.partida_id, d.nombre, id): raise ErrorNegocio("Ya existe un procedimiento con esa clave o nombre")
    if id: x.bd.exigir("UPDATE procedimiento SET clave = %s, nombre = %s, area = %s, activo = %s WHERE id = %s RETURNING id", d.clave, d.nombre, d.area, d.activo, id, que="Procedimiento")
    else: id = x.bd.valor("INSERT INTO procedimiento (partida_id, clave, nombre, area) VALUES (%s,%s,%s,%s) RETURNING id", d.partida_id, d.clave, d.nombre, d.area)
    x.bd.ejecutar("DELETE FROM procedimiento_unidad WHERE procedimiento_id = %s", id)
    x.bd.muchos("INSERT INTO procedimiento_unidad SELECT %s, id, %s FROM unidad WHERE id = %s AND partida_id = %s", [(id, n, u, d.partida_id) for u, n in d.unidades.items()])
    x.a.auditar(x.bd, "Editó procedimiento", "procedimiento", id, d.clave); return {"id": id}

@api.put("/procedimientos/{id}/paquete")
def editar_paquete(id: int, d: m.Paquete, x: Ctx = Depends()):
    x.a.exigir("catalogo.editar"); p = x.bd.exigir("SELECT * FROM procedimiento WHERE id = %s", id, que="Procedimiento")
    x.bd.ejecutar("DELETE FROM paquete_bien WHERE procedimiento_id = %s", id)
    x.bd.muchos("INSERT INTO paquete_bien SELECT %s, id, %s FROM bien WHERE id = %s AND partida_id = %s", [(id, b.cantidad, b.bien_id, p["partida_id"]) for b in d.bienes])
    x.a.auditar(x.bd, "Editó paquete", "procedimiento", id, p["clave"], renglones=len(d.bienes)); return {"ok": True}

@api.post("/listas", status_code=201)
def nueva_lista(d: m.Catalogo, x: Ctx = Depends()):
    x.a.exigir("catalogo.editar")
    if x.bd.uno("SELECT 1 FROM catalogo WHERE clave = %s", d.clave): raise ErrorNegocio("Ese catálogo ya existe")
    x.bd.ejecutar("INSERT INTO catalogo VALUES (%s,%s)", d.clave, d.nombre); x.a.auditar(x.bd, "Creó catálogo", "catalogo", None, d.clave); return {"ok": True}
@api.put("/listas/{clave}")
def editar_lista(clave: str, d: m.Valor, x: Ctx = Depends()):
    x.a.exigir("catalogo.editar"); x.bd.exigir("SELECT 1 FROM catalogo WHERE clave = %s", clave, que="Catálogo")
    x.bd.ejecutar("INSERT INTO catalogo_valor (catalogo, clave, nombre, activo) VALUES (%s,%s,%s,%s) ON CONFLICT (catalogo, clave) DO UPDATE SET nombre = excluded.nombre, activo = excluded.activo", clave, d.clave, d.nombre, d.activo)
    x.a.auditar(x.bd, "Editó catálogo", "catalogo", None, f"{clave}/{d.clave}"); return {"ok": True}

@api.get("/contratos")
def contratos(x: Ctx = Depends()): x.a.exigir("presupuesto.ver"); return x.con.presupuesto()
@api.post("/contratos", status_code=201)
def nuevo_contrato(d: m.Contrato, x: Ctx = Depends()):
    x.a.exigir("contrato.editar")
    if d.fecha_fin < d.fecha_inicio: raise ErrorNegocio("La vigencia termina antes de empezar", 422)
    if x.bd.uno("SELECT 1 FROM contrato WHERE numero = %s", d.numero): raise ErrorNegocio("Ese número de contrato ya existe")
    if d.contrato_origen_id and not x.bd.uno("SELECT 1 FROM contrato WHERE id = %s AND partida_id = %s", d.contrato_origen_id, d.partida_id): raise ErrorNegocio("El contrato de origen es de otra partida", 422)
    v = d.model_dump(); i = x.bd.valor(f"INSERT INTO contrato ({', '.join(v)}) VALUES ({', '.join(['%s'] * len(v))}) RETURNING id", *v.values())
    x.a.auditar(x.bd, "Registró contrato", "contrato", i, d.numero, monto_maximo=str(d.monto_maximo)); return {"id": i}

@api.get("/lectores")
def lectores(x: Ctx = Depends()): x.a.exigir("usuario.gestionar"); return x.bd.todos("SELECT l.id, l.nombre, l.activo, l.ultima_lectura, u.nombre unidad FROM lector l JOIN unidad u ON u.id = l.unidad_id ORDER BY l.id")
@api.post("/lectores", status_code=201)
def nuevo_lector(d: m.Lector, x: Ctx = Depends()):
    x.a.exigir("usuario.gestionar"); llave = secrets.token_urlsafe(24)
    i = x.bd.valor("INSERT INTO lector (unidad_id, nombre, llave_hash) VALUES (%s,%s,%s) RETURNING id", d.unidad_id, d.nombre, resumen(llave))
    x.a.auditar(x.bd, "Registró lector RFID", "lector", i, d.nombre, d.unidad_id); return {"id": i, "llave": llave}
@api.patch("/lectores/{id}")
def cambiar_lector(id: int, d: m.Activo, x: Ctx = Depends()):
    x.a.exigir("usuario.gestionar"); l = x.bd.exigir("UPDATE lector SET activo = %s WHERE id = %s RETURNING nombre, unidad_id", d.activo, id, que="Lector")
    x.a.auditar(x.bd, "Activó lector RFID" if d.activo else "Desactivó lector RFID", "lector", id, l["nombre"], l["unidad_id"]); return {"ok": True}

@api.get("/bitacora")
def bitacora(q: str = "", desde: date | None = None, hasta: date | None = None, x: Ctx = Depends()):
    x.a.exigir("bitacora.ver")
    return x.bd.todos("""SELECT b.id, b.creado_en, u.usuario, u.nombre, b.accion, b.entidad, b.folio, n.nombre unidad, b.detalle, b.ip FROM bitacora b LEFT JOIN usuario u ON u.id = b.usuario_id LEFT JOIN unidad n ON n.id = b.unidad_id
        WHERE (concat_ws(' ', u.usuario, u.nombre, b.accion, b.folio) ILIKE %s) AND (%s::date IS NULL OR b.creado_en >= %s) AND (%s::date IS NULL OR b.creado_en < %s::date + 1) ORDER BY b.id DESC LIMIT 300""", f"%{q.strip()}%", desde, desde, hasta, hasta)
