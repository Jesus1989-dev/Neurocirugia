"""Crea una base limpia por corrida. Necesita PostgreSQL y SGA_PRUEBAS_ADMIN con permiso de crear bases."""
import os, tempfile
from datetime import date, datetime, timedelta
from pathlib import Path
import psycopg, pytest
from psycopg.conninfo import make_conninfo

ADMIN = os.environ.get("SGA_PRUEBAS_ADMIN", "postgresql://postgres@localhost:5432/postgres")
BASE = make_conninfo(ADMIN, dbname="sga_pruebas")
os.environ.update(SGA_BD=BASE, SGA_COOKIE_SEGURA="0", SGA_ARCHIVOS=tempfile.mkdtemp(), SGA_SECRETO="secreto-solo-para-pruebas-000000")
CLAVE = "Prueba12345"


@pytest.fixture(scope="session")
def app():
    with psycopg.connect(ADMIN, autocommit=True) as c:
        c.execute("DROP DATABASE IF EXISTS sga_pruebas WITH (FORCE)"); c.execute("CREATE DATABASE sga_pruebas")
    from app.seguridad import cifrar_clave
    with psycopg.connect(BASE) as c:
        for f in sorted((Path(__file__).parents[2] / "base_datos").glob("0*.sql")): c.execute(f.read_text("utf8"))
        c.execute("UPDATE sga.perfil SET exige_2fa = false"); h = cifrar_clave(CLAVE); u1 = c.execute("SELECT id FROM sga.unidad WHERE clues = 'SPIMB002574'").fetchone()[0]; u2 = c.execute("SELECT id FROM sga.unidad WHERE clues = 'SPIMB000240'").fetchone()[0]
        def alta(u, p, un=None, pa=None):
            i = c.execute("INSERT INTO sga.usuario (usuario, nombre, perfil, clave_hash, debe_cambiar_clave) VALUES (%s,%s,%s,%s,false) RETURNING id", (u, u, p, h)).fetchone()[0]
            if un or pa: c.execute("INSERT INTO sga.usuario_alcance VALUES (%s,%s,%s)", (i, un, pa))
        for u, p in (("medico", "MEDICO"), ("tecnico", "TECNICO"), ("supervisor", "SUPERVISOR"), ("direccion", "DIRECCION")): alta(u, p, u1)
        alta("medico2", "MEDICO", u2)
        for u, p in (("almacen", "ALMACEN"), ("coordinador", "COORDINADOR"), ("biomedico", "BIOMEDICO")): alta(u, p, None, 5)
        for u, p in (("compras", "COMPRAS"), ("facturacion", "FACTURACION"), ("admin", "ADMIN_SISTEMA"), ("contrato", "ADMIN_CONTRATO"), ("auditor", "AUDITOR")): alta(u, p)
        h_ = date.today()
        c.execute("INSERT INTO sga.contrato (numero, partida_id, fecha_inicio, fecha_fin, monto_maximo) VALUES ('T-5', 5, %s, %s, 50000)", (h_ - timedelta(days=60), h_ + timedelta(days=300)))
        c.execute("UPDATE sga.bien SET precio_unitario = 1000")
    from app.main import app as a
    return a


@pytest.fixture(scope="session")
def cliente(app):
    from fastapi.testclient import TestClient
    with TestClient(app) as raiz:
        abiertos = {}
        def de(usuario):
            if usuario not in abiertos:
                c = TestClient(app, headers={"x-sga": "1"}); r = c.post("/api/entrar", json={"usuario": usuario, "clave": CLAVE}); assert r.status_code == 200, r.text; abiertos[usuario] = c
            return abiertos[usuario]
        yield de


@pytest.fixture(scope="session")
def ids(app):
    with psycopg.connect(BASE) as c:
        v = lambda s, *p: c.execute(s, p).fetchone()[0]
        return {"u1": v("SELECT id FROM sga.unidad WHERE clues = 'SPIMB002574'"), "u2": v("SELECT id FROM sga.unidad WHERE clues = 'SPIMB000240'"), "broca": v("SELECT id FROM sga.bien WHERE clave = 'SLP-I012'"), "fresa": v("SELECT id FROM sga.bien WHERE clave = 'SLP-I018'"),
                "set": v("SELECT id FROM sga.bien WHERE clave = 'SLP-S035'"), "nav": v("SELECT id FROM sga.bien WHERE clave = 'SLP-E036'"), "de_otra": v("SELECT id FROM sga.bien WHERE clave = 'VER-I001'"), "proc": v("SELECT id FROM sga.procedimiento WHERE clave = 'SLP-P11'")}


@pytest.fixture
def sql(app):
    def q(s, *p):
        with psycopg.connect(BASE) as c:
            r = c.execute(s, p); return r.fetchall() if r.description else None
    return q


def manana(dias=1): return (datetime.now().astimezone() + timedelta(days=dias)).isoformat()
