"""Código de verificación, cierre por inactividad y límite de intentos por dirección."""
import time
from fastapi.testclient import TestClient
from conftest import CLAVE
from test_flujo import falla, ok


def nuevo(app, usuario="", ip="10.0.0.1"): return TestClient(app, headers={"x-sga": "1", "x-real-ip": ip})
def entrar(c, u, codigo=None): return c.post("/api/entrar", json={"usuario": u, "clave": CLAVE, "codigo": codigo})


def test_vector_rfc6238():
    import base64
    from app.seguridad import codigo_totp
    s = base64.b32encode(b"12345678901234567890").decode(); assert [codigo_totp(s, t // 30) for t in (59, 1111111109, 1234567890, 20000000000)] == ["287082", "081804", "005924", "353130"]


def test_codigo_de_verificacion(app, cliente, sql):
    from app.seguridad import codigo_totp
    c = nuevo(app); ok(entrar(c, "facturacion")); d = ok(c.post("/api/2fa/iniciar")); s = d["secreto"].replace(" ", ""); cod = lambda k=0: codigo_totp(s, int(time.time()) // 30 + k)
    assert d["qr"].startswith("data:image/png") and s not in sql("SELECT totp_secreto FROM sga.usuario WHERE usuario = 'facturacion'")[0][0]          # se guarda cifrado
    assert ok(entrar(nuevo(app), "facturacion")) == {"ok": True}                                                                                    # sin confirmar no se exige
    falla(c.post("/api/2fa/activar", json={"codigo": "000000" if cod() != "000000" else "111111"}), 422); r = ok(c.post("/api/2fa/activar", json={"codigo": cod(-1)}))["respaldo"]; assert len(set(r)) == 8
    n = nuevo(app); assert ok(entrar(n, "facturacion")) == {"ok": False, "falta_codigo": True} and n.get("/api/yo").status_code == 401               # la contraseña sola no abre sesión
    usado = cod(); ok(entrar(n, "facturacion", usado)); assert n.get("/api/yo").json()["totp_activo"]; falla(entrar(nuevo(app), "facturacion", usado), 401)   # un código no sirve dos veces
    ok(entrar(nuevo(app), "facturacion", r[0].upper())); falla(entrar(nuevo(app), "facturacion", r[0]), 401)                                          # respaldo de un solo uso
    falla(n.post("/api/2fa/quitar", json={"clave": "mala", "codigo": r[1]}), 422); ok(n.post("/api/2fa/quitar", json={"clave": CLAVE, "codigo": r[1]})); assert ok(entrar(nuevo(app), "facturacion")) == {"ok": True}


def test_codigos_malos_bloquean(app, cliente, sql):
    from app.seguridad import codigo_totp
    c = nuevo(app, ip="10.0.0.2"); ok(entrar(c, "contrato")); s = ok(c.post("/api/2fa/iniciar"))["secreto"].replace(" ", ""); ok(c.post("/api/2fa/activar", json={"codigo": codigo_totp(s, int(time.time()) // 30)}))
    for _ in range(5): assert entrar(nuevo(app, ip="10.0.0.2"), "contrato").status_code == 200 and entrar(nuevo(app, ip="10.0.0.2"), "contrato", "zzzzzzzz").status_code == 401   # acertar la contraseña no reinicia la cuenta
    falla(entrar(nuevo(app, ip="10.0.0.2"), "contrato"), 423); uid = sql("SELECT id FROM sga.usuario WHERE usuario = 'contrato'")[0][0]
    ok(cliente("admin").patch(f"/api/usuarios/{uid}", json={"desbloquear": True, "quitar_2fa": True})); assert ok(entrar(nuevo(app, ip="10.0.0.2"), "contrato")) == {"ok": True}
    assert {"Código de verificación incorrecto", "Restableció código de verificación", "Activó código de verificación"} <= {x[0] for x in sql("SELECT accion FROM sga.bitacora")}


def test_perfil_que_lo_exige(app, cliente, sql):
    A = cliente("admin"); p = next(x for x in ok(A.get("/api/usuarios"))["perfiles"] if x["clave"] == "AUDITOR"); ok(A.put("/api/perfiles/AUDITOR/permisos", json={"permisos": p["permisos"], "exige_2fa": True}))
    c = nuevo(app, ip="10.0.0.3"); ok(entrar(c, "auditor")); falla(c.get("/api/cirugias"), 403, "Activa tu código"); assert c.get("/api/yo").json()["exige_2fa"]; ok(c.post("/api/2fa/iniciar"))
    ok(A.put("/api/perfiles/AUDITOR/permisos", json={"permisos": p["permisos"], "exige_2fa": False})); ok(c.get("/api/cirugias"))


def test_inactividad(app, cliente, sql):
    c = nuevo(app, ip="10.0.0.4"); ok(entrar(c, "direccion")); atras = lambda m: sql("UPDATE sga.sesion SET ultima_actividad = now() - make_interval(mins => %s) WHERE ip = '10.0.0.4'", m)
    atras(14); ok(c.get("/api/yo")); atras(14); ok(c.post("/api/actividad", headers={"x-activa": "1"})); assert sql("SELECT ultima_actividad > now() - interval '1 minute' FROM sga.sesion WHERE ip = '10.0.0.4'")[0][0]
    atras(10); ok(c.get("/api/yo")); assert not sql("SELECT ultima_actividad > now() - interval '5 minutes' FROM sga.sesion WHERE ip = '10.0.0.4'")[0][0]   # una consulta automática no la alarga
    atras(16); assert c.get("/api/yo").status_code == 401 and c.post("/api/actividad", headers={"x-activa": "1"}).status_code == 401


def test_limite_por_direccion(app, cliente, sql):
    for i in range(30): assert nuevo(app, ip="10.9.9.9").post("/api/entrar", json={"usuario": f"nadie{i}", "clave": "x"}).status_code == 401
    falla(entrar(nuevo(app, ip="10.9.9.9"), "medico"), 429, "15 minutos"); ok(entrar(nuevo(app, ip="10.9.9.8"), "medico"))
    sql("UPDATE sga.acceso_fallido SET creado_en = now() - interval '16 minutes'"); ok(entrar(nuevo(app, ip="10.9.9.9"), "medico"))
