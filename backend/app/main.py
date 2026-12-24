"""SGA Neurocirugía · punto de entrada."""
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg import errors
from .bd import ErrorNegocio, pool
from .rutas.api import api

log = logging.getLogger("sga")


@asynccontextmanager
async def vida(_: FastAPI):
    pool.open(wait=True, timeout=30)
    yield
    pool.close()


app = FastAPI(title="SGA Neurocirugía", version="1.0", lifespan=vida, docs_url=None, redoc_url=None, openapi_url=None)


@app.middleware("http")
async def proteger(req: Request, seguir):
    # La cookie es SameSite=Strict; este encabezado propio cierra el paso a formularios de otros sitios.
    if req.method not in ("GET", "HEAD") and not req.url.path.startswith("/api/rfid/") and req.headers.get("x-sga") != "1":
        return JSONResponse({"error": "Petición no permitida"}, 403)
    r = await seguir(req)
    r.headers["X-Content-Type-Options"] = "nosniff"
    if req.url.path.startswith("/api"): r.headers.setdefault("Cache-Control", "no-store")
    return r


@app.exception_handler(ErrorNegocio)
async def negocio(_: Request, e: ErrorNegocio): return JSONResponse({"error": e.mensaje, "extra": e.extra}, e.codigo)

@app.exception_handler(RequestValidationError)
async def validacion(_: Request, e: RequestValidationError):
    campos = ", ".join(dict.fromkeys(str(x["loc"][-1]).replace("_", " ") for x in e.errors()))
    return JSONResponse({"error": f"Revisa estos datos: {campos}"}, 422)

@app.exception_handler(errors.IntegrityError)
async def integridad(_: Request, e: errors.IntegrityError):
    log.warning("Integridad: %s", e); return JSONResponse({"error": "El dato ya existe o no cumple una regla de la base"}, 409)

@app.exception_handler(Exception)
async def inesperado(_: Request, e: Exception):
    log.exception("Error inesperado", exc_info=e); return JSONResponse({"error": "Algo falló de nuestro lado. Intenta de nuevo o levanta un reporte en Mesa de ayuda"}, 500)


@app.get("/api/salud")
def salud():
    with pool.connection() as c: c.execute("SELECT 1")
    return {"ok": True}

app.include_router(api)
