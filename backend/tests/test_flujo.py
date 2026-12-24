"""Recorrido completo: requisición → compra → almacén → cirugía → conciliación → cédula → corte."""
import re
from datetime import date, timedelta
import psycopg, pytest
from conftest import CLAVE, manana

PDF = ("firmada.pdf", b"%PDF-1.4 prueba", "application/pdf")
ok = lambda r, c=200: (r.status_code == c or pytest.fail(f"{r.status_code}: {r.text}")) and r.json()
def falla(r, codigo, texto=""): assert r.status_code == codigo and texto in r.json()["error"], r.text


@pytest.fixture(scope="module")
def abasto(cliente, ids):
    """20 brocas en dos lotes (el segundo caduca antes) y 10 fresas."""
    r = ok(cliente("tecnico").post("/api/requisiciones", json={"unidad_id": ids["u1"], "renglones": [{"bien_id": ids["broca"], "cantidad": 20}, {"bien_id": ids["fresa"], "cantidad": 10}]}), 201)
    ok(cliente("coordinador").post(f"/api/requisiciones/{r['id']}/resolver", json={"autorizar": True}))
    L = lambda b, n, l, d: {"bien_id": b, "cantidad": n, "lote": l, "marca": "M", "registro_sanitario": "RS", "caducidad": str(date.today() + timedelta(days=d))}
    c = ok(cliente("compras").post("/api/compras", json={"requisicion_id": r["id"], "proveedor": "P", "lotes": [L(ids["broca"], 10, "TARDE", 800), L(ids["broca"], 10, "PRONTO", 400), L(ids["fresa"], 10, "F", 500)]}), 201)
    det = ok(cliente("almacen").get(f"/api/requisiciones/{r['id']}"))
    falla(cliente("almacen").post(f"/api/compras/{c['id']}/recibir", json={"cotejo": [{"lote_id": x["id"], "recibida": x["cantidad"] - 1} for x in det["lotes"]]}), 422, "explica la diferencia")
    assert ok(cliente("almacen").post(f"/api/compras/{c['id']}/recibir", json={"cotejo": [{"lote_id": x["id"], "recibida": x["cantidad"]} for x in det["lotes"]]})) == {"piezas": 30}
    assert cliente("almacen").get(f"/api/compras/{c['id']}/etiquetas.pdf").content.startswith(b"%PDF")
    return r


@pytest.fixture(scope="module")
def paciente(cliente, ids):
    return ok(cliente("medico").post("/api/pacientes", json={"unidad_id": ids["u1"], "expediente": "E1", "nombre": "Ana", "apellido_paterno": "Prueba", "fecha_nacimiento": "1980-01-01", "sexo": "F", "curp": "PUEA800101MDFRNN09"}), 201)["id"]


def cirugia(cliente, ids, paciente, bienes, tipo="PROGRAMADA", espera=201):
    return cliente("medico").post("/api/cirugias", json={"tipo": tipo, "unidad_id": ids["u1"], "paciente_id": paciente, "procedimiento_id": ids["proc"], "diagnostico": "S06.5", "primera_vez": True, "fecha_cirugia": manana(), "bienes": [{"bien_id": b, "cantidad": n} for b, n in bienes]})


def test_flujo_completo(cliente, ids, abasto, paciente, sql):
    T, A, M, S = (cliente(x) for x in ("tecnico", "almacen", "medico", "supervisor"))
    s = ok(cirugia(cliente, ids, paciente, [(ids["broca"], 3), (ids["set"], 1), (ids["nav"], 1)]), 201); i = s["id"]
    assert s["estado"] == "POR_ACUSAR" and not s["faltantes"]
    d = ok(T.get(f"/api/cirugias/{i}")); assert {p["lote"] for p in d["piezas"]} == {"PRONTO"}               # PCPS
    falla(T.post(f"/api/cirugias/{i}/acusar"), 409, "Neuronavegador")
    falla(T.post(f"/api/cirugias/{i}/autorizar/{ids['nav']}"), 403)
    ok(S.post(f"/api/cirugias/{i}/autorizar/{ids['nav']}")); ok(T.post(f"/api/cirugias/{i}/acusar"))
    falla(T.post(f"/api/cirugias/{i}/iniciar"), 409, "por surtir")
    ok(T.post(f"/api/cirugias/{i}/surtir", json={"codigos": [d["piezas"][0]["codigo"], d["piezas"][1]["epc"], d["piezas"][2]["codigo"]]}))   # QR y RFID
    fresa = ok(T.get(f"/api/piezas?unidad_id={ids['u1']}&bien_id={ids['fresa']}&estado=DISPONIBLE"))[0]["codigo"]
    falla(T.post(f"/api/cirugias/{i}/surtir", json={"codigos": [fresa]}), 409, "no está en la solicitud")
    ok(T.post(f"/api/cirugias/{i}/iniciar")); ok(T.post(f"/api/cirugias/{i}/surtir", json={"codigos": [fresa]}))            # extra en plena cirugía
    ok(T.post(f"/api/cirugias/{i}/terminar"))
    falla(T.post(f"/api/cirugias/{i}/cedula"), 409)
    c = [p["codigo"] for p in d["piezas"]]; eq = [{"bien_id": ids["set"], "usado": True}, {"bien_id": ids["nav"], "usado": True}]
    falla(T.post(f"/api/cirugias/{i}/conciliar", json={"piezas": [{"codigo": c[0], "destino": "USADA"}], "equipos": eq}), 422, "sin marcar")
    e2 = sql("SELECT id FROM sga.equipo WHERE unidad_id = %s LIMIT 1", ids["u2"])[0][0]; falla(T.post(f"/api/cirugias/{i}/conciliar", json={"piezas": [{"codigo": x, "destino": "USADA"} for x in c + [fresa]], "equipos": eq, "series": [e2]}), 422, "no está instalado")
    r = ok(T.post(f"/api/cirugias/{i}/conciliar", json={"piezas": [{"codigo": c[0], "destino": "USADA"}, {"codigo": c[1], "destino": "CONTAMINADA", "nota": "Cayó al piso"}, {"codigo": c[2], "destino": "DEVUELTA"}, {"codigo": fresa, "destino": "USADA"}], "equipos": eq}))
    assert r == {"estado": "POR_DEVOLVER", "por_devolver": 1}
    falla(T.post(f"/api/cirugias/{i}/cedula"), 409)                                                      # no hay cédula sin confirmar lo devuelto
    falla(T.post("/api/devoluciones", json={"unidad_id": ids["u1"], "codigos": [c[2]]}), 403)
    assert ok(A.post("/api/devoluciones", json={"unidad_id": ids["u1"], "codigos": [c[2]]}))["conciliadas"] == [s["folio"]]
    assert sql("SELECT estado, solicitud_id FROM sga.pieza WHERE codigo = %s", c[2]) == [("DISPONIBLE", None)]
    ced = ok(T.post(f"/api/cirugias/{i}/cedula"), 201); assert ced["subtotal"] == 4000                    # broca + fresa + set + neuronavegador; la contaminada no se cobra
    assert T.get(f"/api/cedulas/{ced['id']}/cedula.pdf").content.startswith(b"%PDF") and M.get(f"/api/cirugias/{i}/solicitud.pdf").content.startswith(b"%PDF")
    falla(S.post(f"/api/cedulas/{ced['id']}/validar", json={"aprobar": True}), 409)
    ok(T.post(f"/api/cedulas/{ced['id']}/firmada", files={"archivo": PDF}))
    ok(S.post(f"/api/cedulas/{ced['id']}/validar", json={"aprobar": False, "motivo": "Falta sello"})); ok(T.post(f"/api/cedulas/{ced['id']}/firmada", files={"archivo": PDF})); ok(S.post(f"/api/cedulas/{ced['id']}/validar", json={"aprobar": True}))
    m = date.fromisoformat(manana()[:10]); k = ok(cliente("facturacion").post("/api/cortes", json={"unidad_id": ids["u1"], "anio": m.year, "mes": m.month}), 201); assert k["subtotal"] == 4000
    assert ok(cliente("contrato").get("/api/contratos"))[0]["disponible"] == 46000
    t = ok(A.get(f"/api/trazabilidad/{c[0]}")); assert [x["tipo"] for x in t["movimientos"]] == ["ENTRADA", "RESERVA", "SALIDA_A_SALA", "CONSUMO"] and "cirugia" not in t
    q = f"?desde={m - timedelta(days=5)}&hasta={m + timedelta(days=5)}"
    assert ok(cliente("contrato").get("/api/tablero" + q))["totales"]["realizadas"] == 1
    x = cliente("contrato").get("/api/reporte.xlsx" + q); assert x.content[:2] == b"PK"
    import io, openpyxl
    f = list(openpyxl.load_workbook(io.BytesIO(x.content))["Procedimientos 4.10"].values); assert len(f) == 5 and "Etiquetas RFID" in f[0]
    assert cliente("contrato").get("/api/reporte.pdf" + q).content.startswith(b"%PDF")


def test_programada_sin_stock_no_aparta(cliente, ids, abasto, paciente, sql):
    antes = sql("SELECT count(*) FROM sga.pieza WHERE estado = 'DISPONIBLE'")
    s = ok(cirugia(cliente, ids, paciente, [(ids["fresa"], 1), (ids["broca"], 50)]), 201)
    assert s["estado"] == "SIN_STOCK" and s["faltantes"][0]["falta"] > 0 and sql("SELECT count(*) FROM sga.pieza WHERE estado = 'DISPONIBLE'") == antes
    falla(cliente("tecnico").post(f"/api/cirugias/{s['id']}/acusar"), 409)


def test_urgencia_sigue_y_deja_incidencia(cliente, ids, abasto, paciente, sql):
    s = ok(cirugia(cliente, ids, paciente, [(ids["broca"], 50)], "URGENCIA"), 201); assert s["estado"] == "POR_ACUSAR" and s["faltantes"]
    assert sql("SELECT tipo, automatica FROM sga.incidencia WHERE solicitud_id = %s", s["id"]) == [("FALTANTE", True)]
    ok(cliente("medico").post(f"/api/cirugias/{s['id']}/cancelar", json={"motivo": "Prueba"})); assert not sql("SELECT 1 FROM sga.pieza WHERE solicitud_id = %s", s["id"])


def test_reserva_de_urgencia(cliente, ids, abasto, paciente):
    n = next(e["disponible"] for e in ok(cliente("almacen").get(f"/api/existencias?unidad_id={ids['u1']}")) if e["bien_id"] == ids["fresa"])
    ok(cliente("almacen").put("/api/parametros", json={"unidad_id": ids["u1"], "bien_id": ids["fresa"], "minimo": 2, "reserva_urgencia": 2}))
    assert ok(cirugia(cliente, ids, paciente, [(ids["fresa"], n - 1)]), 201)["estado"] == "SIN_STOCK"
    s = ok(cirugia(cliente, ids, paciente, [(ids["fresa"], n)], "URGENCIA"), 201); assert not s["faltantes"]; ok(cliente("medico").post(f"/api/cirugias/{s['id']}/cancelar", json={"motivo": "x"}))


def test_presupuesto_no_se_rebasa(cliente, ids, abasto, paciente, sql):
    sql("UPDATE sga.bien SET precio_unitario = 60000 WHERE id = %s", ids["set"]); T = cliente("tecnico")
    i = ok(cirugia(cliente, ids, paciente, [(ids["set"], 1)]), 201)["id"]
    for p in ("acusar", "iniciar", "terminar"): ok(T.post(f"/api/cirugias/{i}/{p}"))
    ok(T.post(f"/api/cirugias/{i}/conciliar", json={"piezas": [], "equipos": [{"bien_id": ids["set"], "usado": True}]})); falla(T.post(f"/api/cirugias/{i}/cedula"), 409, "presupuesto")
    assert sql("SELECT estado FROM sga.solicitud WHERE id = %s", i) == [("CONCILIADA",)]                  # el error deshace todo
    sql("UPDATE sga.bien SET precio_unitario = NULL WHERE id = %s", ids["set"]); falla(T.post(f"/api/cirugias/{i}/cedula"), 409, "precio"); sql("UPDATE sga.bien SET precio_unitario = 1000 WHERE id = %s", ids["set"])


def test_catalogo_y_maximos(cliente, ids, sql):
    T = cliente("tecnico"); R = lambda b, n: {"unidad_id": ids["u1"], "renglones": [{"bien_id": b, "cantidad": n}]}
    falla(T.post("/api/requisiciones", json=R(ids["de_otra"], 1)), 422, "catálogo licitado")
    sql("UPDATE sga.bien SET maximo_contrato = 25 WHERE id = %s", ids["broca"]); falla(T.post("/api/requisiciones", json=R(ids["broca"], 6)), 409, "quedan 5 de 25"); sql("UPDATE sga.bien SET maximo_contrato = NULL WHERE id = %s", ids["broca"])


def test_alcance_y_perfiles(cliente, ids, paciente):
    M2 = cliente("medico2"); falla(M2.get(f"/api/pacientes?unidad_id={ids['u1']}"), 403, "alcance"); assert all(c["unidad_id"] == ids["u2"] for c in ok(M2.get("/api/cirugias?estado=TODAS"))); falla(M2.get("/api/cirugias/1"), 403)
    for u, ruta in (("medico", "/api/tablero"), ("tecnico", "/api/usuarios"), ("almacen", "/api/cirugias"), ("compras", "/api/bitacora"), ("biomedico", "/api/cedulas"), ("admin", "/api/cirugias"), ("tecnico", "/api/contratos")): falla(cliente(u).get(ruta), 403)
    falla(cliente("auditor").post("/api/requisiciones", json={"unidad_id": ids["u1"], "renglones": [{"bien_id": ids["broca"], "cantidad": 1}]}), 403)
    assert "presupuesto" not in ok(cliente("tecnico").get("/api/tablero")) and all(b["precio_unitario"] is None for b in ok(cliente("medico").get("/api/catalogos"))["bienes"])


def test_equipos_y_mesa_de_ayuda(cliente, ids, sql):
    B, T = cliente("biomedico"), cliente("tecnico"); e = next(x for x in ok(B.get(f"/api/equipos?unidad_id={ids['u1']}")) if x["tipo"] == "FIJO")
    base = {"marca": "M", "modelo": "X", "serie": "S1", "fecha_instalacion": str(date.today()), "estado": "OPERATIVO"}
    falla(B.put(f"/api/equipos/{e['id']}", json={**base, "anio_fabricacion": date.today().year - 6}), 422, "5 años"); ok(B.put(f"/api/equipos/{e['id']}", json={**base, "anio_fabricacion": date.today().year}))
    for n in (1, 2, 3):
        t = ok(T.post("/api/tickets", json={"unidad_id": ids["u1"], "tipo": "EQUIPO", "equipo_id": e["id"], "descripcion": "Falla"}), 201); assert t["fallas_30_dias"] == n and t["debe_sustituirse"] == (n == 3)
        falla(T.post(f"/api/tickets/{t['id']}/avanzar", json={}), 403); ok(B.post(f"/api/tickets/{t['id']}/avanzar", json={})); falla(B.post(f"/api/tickets/{t['id']}/avanzar", json={}), 422); ok(B.post(f"/api/tickets/{t['id']}/avanzar", json={"solucion": "Cambio de motor"}))
    ok(B.post(f"/api/equipos/{e['id']}/mantenimientos", json={"fechas": [str(date.today())]}), 201); mt = next(x for x in ok(B.get(f"/api/equipos/{e['id']}/mantenimientos")) if x["estado"] == "PROGRAMADO")
    falla(B.post(f"/api/mantenimientos/{mt['id']}/cerrar", json={"realizado": str(date.today())}), 409, "orden de servicio"); ok(B.post(f"/api/documentos/mantenimiento/{mt['id']}", data={"tipo": "ORDEN_SERVICIO"}, files={"archivo": PDF}), 201); ok(B.post(f"/api/mantenimientos/{mt['id']}/cerrar", json={"realizado": str(date.today())}))
    assert B.get(f"/api/equipos/{e['id']}/etiqueta.pdf").content.startswith(b"%PDF")


def test_revision_semanal(cliente, ids):
    ex = ok(cliente("tecnico").get(f"/api/existencias?unidad_id={ids['u1']}")); cont = [{"bien_id": e["bien_id"], "contado": e["disponible"]} for e in ex]
    falla(cliente("tecnico").post("/api/semanal", json={"unidad_id": ids["u1"], "conteo": cont[1:]}), 422); r = ok(cliente("tecnico").post("/api/semanal", json={"unidad_id": ids["u1"], "conteo": cont}), 201)
    falla(cliente("tecnico").post(f"/api/semanal/{r['id']}/validar"), 403); ok(cliente("supervisor").post(f"/api/semanal/{r['id']}/validar"))


def test_traslado(cliente, ids, abasto):
    A, C = cliente("almacen"), cliente("coordinador"); cod = ok(A.get(f"/api/piezas?unidad_id={ids['u1']}&estado=DISPONIBLE"))[0]["codigo"]
    t = ok(C.post("/api/traslados", json={"origen_id": ids["u1"], "destino_id": ids["u2"], "codigos": [cod]}), 201); ok(A.post(f"/api/traslados/{t['id']}/recibir")); assert any(p["codigo"] == cod for p in ok(A.get(f"/api/piezas?unidad_id={ids['u2']}")))


def test_rfid(cliente, app, ids, abasto, sql):
    from fastapi.testclient import TestClient
    adm, alm, tec = cliente("admin"), cliente("almacen"), cliente("tecnico"); u = ids["u1"]; L = TestClient(app)
    lec = ok(adm.post("/api/lectores", json={"unidad_id": u, "nombre": "Antena"}), 201); H = {"x-llave": lec["llave"]}
    manda = lambda epcs, h=H: L.post("/api/rfid/lecturas", json={"epcs": epcs}, headers=h)
    assert manda([], {"x-llave": "mala"}).status_code == 401 and manda(["no-es-epc"]).status_code == 422 and ok(manda([])) == {"recibidas": 0}
    ps = ok(alm.get(f"/api/piezas?unidad_id={u}")); en = [p for p in ps if p["estado"] in ("DISPONIBLE", "RESERVADA")]; fuera = [p for p in ps if p["estado"] not in ("DISPONIBLE", "RESERVADA", "BAJA")]; assert len(en) > 3 and fuera
    # Lo leído antes de abrir el conteo no cuenta
    ok(manda([en[0]["epc"]])); v = ok(tec.get(f"/api/rfid/vivo?unidad_id={u}")); assert [p["codigo"] for p in v["piezas"]] == [en[0]["codigo"]] and v["antenas"][0]["en_linea"]
    falla(cliente("medico").get(f"/api/rfid/vivo?unidad_id={u}"), 403); falla(cliente("supervisor").post("/api/rfid/conteos", json={"unidad_id": u}), 403)
    sql("UPDATE sga.lectura_rfid SET ultima = now() - interval '1 minute'")
    c = ok(tec.post("/api/rfid/conteos", json={"unidad_id": u, "lector_id": lec["id"]}), 201)["id"]; falla(alm.post("/api/rfid/conteos", json={"unidad_id": u}), 409, "conteo abierto")
    assert ok(tec.get(f"/api/rfid/conteos/{c}"))["encontradas"] == 0; falla(tec.post(f"/api/rfid/conteos/{c}/cerrar", json={}), 422, "ninguna pieza")
    # Una falta, una se marca con QR, una está donde no debe y otra etiqueta es ajena
    ok(manda([p["epc"] for p in en[2:]] * 2 + [fuera[0]["epc"], "F" * 24])); ok(tec.post(f"/api/rfid/conteos/{c}/piezas", json={"codigos": [en[1]["codigo"]]}))
    d = ok(tec.get(f"/api/rfid/conteos/{c}")); assert (d["esperadas"], d["encontradas"]) == (len(en), len(en) - 1) and [p["codigo"] for p in d["faltantes"]] == [en[0]["codigo"]] and [p["codigo"] for p in d["fuera_de_lugar"]] == [fuera[0]["codigo"]] and d["desconocidas"] == ["F" * 24]
    falla(tec.post(f"/api/rfid/conteos/{c}/cerrar", json={}), 422, "Explica"); r = ok(tec.post(f"/api/rfid/conteos/{c}/cerrar", json={"nota": "No aparece en anaquel"})); assert r["incidencia"].startswith("INC-")
    ok(manda([en[0]["epc"]])); assert {k: ok(alm.get(f"/api/rfid/conteos/{c}"))[k] for k in ("encontradas", "faltantes", "por_bien")} == {k: d[k] for k in ("encontradas", "faltantes", "por_bien")}   # cerrado, ya no cambia
    assert ok(alm.get(f"/api/rfid/conteos?unidad_id={u}"))[0]["vigente"]; falla(tec.post(f"/api/rfid/conteos/{c}/cerrar", json={"nota": "x"}), 409); assert all(p["estado"] == q["estado"] for p, q in zip(ps, ok(alm.get(f"/api/piezas?unidad_id={u}"))))   # contar no mueve inventario
    c2 = ok(alm.post("/api/rfid/conteos", json={"unidad_id": u}), 201)["id"]; ok(alm.post(f"/api/rfid/conteos/{c2}/cancelar"))
    ok(adm.patch(f"/api/lectores/{lec['id']}", json={"activo": False})); assert manda([]).status_code == 401
    # Etiquetas para la impresora RFID: un EPC grabado por pieza
    comp = sql("SELECT min(compra_id) FROM sga.lote WHERE recibida > 0")[0][0]; z = alm.get(f"/api/compras/{comp}/etiquetas.zpl"); assert z.status_code == 200
    epcs = {x[0] for x in sql(f"SELECT p.epc FROM sga.pieza p JOIN sga.lote l ON l.id = p.lote_id WHERE l.compra_id = {comp}")}; assert set(re.findall(r"\^RFW,H\^FD([0-9A-F]{24})\^FS", z.text)) == epcs and z.text.count("^XA") == z.text.count("^XZ") == len(epcs)


def test_seguridad(cliente, app, sql):
    from fastapi.testclient import TestClient
    c = TestClient(app); assert c.get("/api/cirugias").status_code == 401 and c.post("/api/entrar", json={"usuario": "x", "clave": "y"}).status_code == 403
    c.headers["x-sga"] = "1"
    a = cliente("admin"); uid = ok(a.post("/api/usuarios", json={"usuario": "nuevo", "nombre": "N", "perfil": "AUDITOR", "clave_temporal": CLAVE}), 201)["id"]
    ok(c.post("/api/entrar", json={"usuario": "nuevo", "clave": CLAVE})); falla(c.get("/api/bitacora"), 403, "contraseña temporal"); ok(c.post("/api/clave", json={"actual": CLAVE, "nueva": "OtraClave2027"})); ok(c.get("/api/bitacora"))
    for _ in range(5): assert c.post("/api/entrar", json={"usuario": "nuevo", "clave": "mala"}).status_code == 401
    falla(c.post("/api/entrar", json={"usuario": "nuevo", "clave": "OtraClave2027"}), 423); ok(a.patch(f"/api/usuarios/{uid}", json={"activo": False})); assert c.get("/api/yo").status_code == 401
    with pytest.raises(psycopg.errors.RaiseException): sql("DELETE FROM sga.bitacora")
    falla(cliente("tecnico").post("/api/documentos/solicitud/1", data={"tipo": "OTRO"}, files={"archivo": ("a.pdf", b"<script>", "application/pdf")}), 422)


def test_entrada_directa(cliente, ids, sql):
    A = cliente("almacen"); f = date.today() + timedelta(days=700); d = {"unidad_id": ids["u1"], "bien_id": ids["fresa"], "cantidad": 3, "lote": "NUEVO1", "caducidad": str(f), "marca": "M", "registro_sanitario": "RS", "proveedor": "P", "documento": "F-100"}
    e = lambda: next(x for x in ok(A.get(f"/api/existencias?unidad_id={ids['u1']}")) if x["bien_id"] == ids["fresa"]); a = e(); falla(cliente("tecnico").post("/api/entradas", json=d), 403)
    r = ok(A.post("/api/entradas", json=d), 201); n = int(r["primero"][-6:]); assert r["ultimo"] == f"{r['primero'][:-6]}{n + 2:06}"; r2 = ok(A.post("/api/entradas", json={**d, "cantidad": 1}), 201); assert int(r2["primero"][-6:]) == n + 3   # el consecutivo sigue
    b = e(); assert b["disponible"] == a["disponible"] + 4 and b["contrato_pedido"] == a["contrato_pedido"] + 4 and b["en_camino"] == a["en_camino"]
    falla(A.post("/api/entradas", json={**d, "caducidad": str(f + timedelta(days=1))}), 422, "ya está registrado con caducidad"); falla(A.post("/api/entradas", json={**d, "lote": "X", "caducidad": str(date.today())}), 422, "caducado"); falla(A.post("/api/entradas", json={**d, "lote": "Y", "caducidad": str(date.today() + timedelta(days=90))}), 422, "12 meses")
    sql("UPDATE sga.bien SET maximo_contrato = %s WHERE id = %s", b["contrato_pedido"] + 1, ids["fresa"]); falla(A.post("/api/entradas", json=d), 409, "quedan 1"); sql("UPDATE sga.bien SET maximo_contrato = NULL WHERE id = %s", ids["fresa"])
    assert A.get(f"/api/compras/{r['id']}/etiquetas.pdf").content[:4] == b"%PDF" and r["ultimo"] in A.get(f"/api/compras/{r['id']}/etiquetas.zpl").text
    t = ok(A.get(f"/api/trazabilidad/{r['primero']}")); assert t["compra"] == r["folio"] and t["documento"] == "F-100" and t["requisicion"] is None; assert ok(A.get(f"/api/entradas?unidad_id={ids['u1']}"))[1]["piezas"] == 3 and ok(A.get(f"/api/bienes/{ids['fresa']}/lotes"))[0]["lote"] == "NUEVO1"


def test_por_pedir(cliente, ids, sql):
    T, C = cliente("tecnico"), cliente("coordinador"); e = lambda u="u1", c=T: next(x for x in ok(c.get(f"/api/existencias?unidad_id={ids[u]}")) if x["bien_id"] == ids["fresa"]); a, a2 = e(), e("u2", C)
    q = ok(T.post("/api/requisiciones", json={"unidad_id": ids["u1"], "renglones": [{"bien_id": ids["fresa"], "cantidad": 5}]}), 201)["id"]
    b, b2 = e(), e("u2", C); assert b["en_camino"] == a["en_camino"] + 5 and b["contrato_pedido"] == a["contrato_pedido"] + 5 and b["disponible"] == a["disponible"]; assert b2["en_camino"] == a2["en_camino"] and b2["contrato_pedido"] == b["contrato_pedido"]   # el tope es del estado
    sql("UPDATE sga.bien SET maximo_contrato = %s WHERE id = %s", b["contrato_pedido"] + 3, ids["fresa"]); falla(T.post("/api/requisiciones", json={"unidad_id": ids["u1"], "renglones": [{"bien_id": ids["fresa"], "cantidad": 4}]}), 409, "quedan 3"); sql("UPDATE sga.bien SET maximo_contrato = NULL WHERE id = %s", ids["fresa"])
    ok(C.post(f"/api/requisiciones/{q}/resolver", json={"autorizar": False, "motivo": "x"})); assert e()["en_camino"] == a["en_camino"]


def test_reporte_insumo(cliente, ids):
    T = cliente("tecnico"); d = {"unidad_id": ids["u1"], "tipo": "INSUMO", "descripcion": "No quedan"}
    falla(T.post("/api/tickets", json=d), 422, "catálogo"); falla(T.post("/api/tickets", json={**d, "bien_id": 10 ** 6}), 422)
    t = ok(T.post("/api/tickets", json={**d, "bien_id": ids["broca"]}), 201); x = next(x for x in ok(T.get("/api/tickets")) if x["id"] == t["id"]); assert x["bien_id"] == ids["broca"] and x["insumo"] and x["insumo_clave"]


def test_qr_estandar(app):
    """Los códigos cortos no deben salir como Micro QR: los celulares no lo leen."""
    import segno
    from app.servicios import documentos
    creados, original = [], segno.make_qr
    documentos.segno.make_qr = lambda *a, **k: creados.append(original(*a, **k)) or creados[-1]
    try: documentos.qr("ZP-2B6YKPSM39")
    finally: documentos.segno.make_qr = original
    assert creados and not creados[0].is_micro and creados[0].symbol_size()[0] >= 21
