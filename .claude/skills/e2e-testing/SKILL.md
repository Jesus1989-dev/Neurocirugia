---
name: e2e-testing
description: Use when writing, running, or troubleshooting end-to-end tests for SGA Neurocirugía — the backend flujo-completo suite under "Sistema SGA/backend/tests" (pytest + PostgreSQL real + FastAPI TestClient) and, once it exists, frontend browser e2e. Covers env setup, the ok/falla helper convention, fixture reuse, and what's still missing on the frontend side.
---

# E2E testing — SGA Neurocirugía

## Qué existe hoy

El e2e real de este proyecto vive en `Sistema SGA/backend/tests/`:

- `conftest.py` — crea una base `sga_pruebas` limpia por corrida (dropea y recrea), carga el esquema desde `base_datos/0*.sql`, da de alta un usuario por perfil (MEDICO, TECNICO, ALMACEN, SUPERVISOR, COORDINADOR, BIOMEDICO, COMPRAS, FACTURACION, ADMIN_SISTEMA, ADMIN_CONTRATO, AUDITOR) y expone fixtures: `app`, `cliente` (fábrica de `TestClient` autenticados por usuario, con sesión cacheada), `ids` (ids de catálogo fijos: unidades, bienes, procedimiento), `sql` (ejecuta SQL directo contra `sga_pruebas`).
- `test_flujo.py` — recorrido completo real contra la API y la BD: requisición → autorización → compra → recepción → cirugía → acusar/autorizar faltante → surtir (QR + RFID) → conciliar → devolución → cédula → validación → corte mensual → trazabilidad → tablero → reportes (xlsx/pdf). También cubre RFID (lectores, conteos, antenas), seguridad (bloqueo tras 5 intentos, clave temporal, bitácora append-only), alcance por perfil, traslados entre unidades, entradas directas y tickets de mesa de ayuda.
- `test_seguridad.py` — casos de seguridad más puntuales.

No es un e2e con mocks: pega a PostgreSQL real y a la app FastAPI real vía `TestClient`. Por eso requiere una base Postgres accesible (local o del `docker-compose.yml`).

## Cómo correrlo

```bash
cd "Sistema SGA/backend"
pip install -r requirements.txt -r requirements-dev.txt
export SGA_PRUEBAS_ADMIN="postgresql://postgres@localhost:5432/postgres"   # admin con permiso de crear/dropear bases
pytest tests/ -v
```

- `SGA_PRUEBAS_ADMIN` apunta a una conexión con permisos de crear bases; el propio `conftest.py` dropea y crea `sga_pruebas` en cada corrida — no uses una base con datos reales.
- Si solo levantaste Postgres por Docker (`docker-compose.yml`), ajusta host/puerto en esa URL.
- Los fixtures son `scope="session"` o `scope="module"` (p. ej. `abasto`, `paciente`) para no repetir altas pesadas entre tests — si agregas un test nuevo, reutiliza esos fixtures en vez de recrear datos desde cero.

## Convención de escritura (seguirla al agregar tests)

- Helpers ya definidos en `test_flujo.py`: `ok(r, c=200)` (afirma status y regresa el JSON) y `falla(r, codigo, texto="")` (afirma status y que `texto` esté en `r.json()["error"]`). Reusarlos en vez de repetir `assert r.status_code == ...`.
- Un test por escenario de negocio, nombrado `test_<escenario>` en español, siguiendo el flujo narrado en el docstring del módulo.
- Los datos de catálogo (ids de bienes, unidades, procedimiento) vienen de la fixture `ids` — no hardcodear ids numéricos nuevos; si falta un catálogo, agrégalo en `conftest.py`.
- Para armar una cirugía de prueba, usa el helper `cirugia(cliente, ids, paciente, bienes, tipo=..., espera=...)` ya definido en `test_flujo.py`.
- Las aserciones de bitácora/append-only y de permisos por perfil importan tanto como el camino feliz — no los quites al simplificar un test.

## Lo que falta (frontend sin e2e de navegador)

`Sistema SGA/frontend` (Vite + React + TS) no tiene ningún runner de pruebas configurado todavía (ni unit ni e2e — `package.json` solo tiene `dev`/`build`/`preview`). Cuando se agregue e2e de navegador para el frontend:

- Usar **Playwright**, ya disponible como MCP a nivel global en este entorno (no hace falta instalarlo por proyecto) — ver sesión de Claude Code, servidor `plugin:playwright:playwright`.
- Levantar backend + Postgres vía `docker-compose.yml` (o `docker-compose.produccion.yml` para un smoke test más realista) antes de correr specs de navegador, igual que el backend necesita Postgres real.
- Seguir el mismo criterio que el backend: nada de mocks del flujo de negocio real (requisición→compra→cirugía→cédula); el valor de este sistema está en que el camino completo con RFID/QR, permisos por perfil y conciliación funcione de punta a punta.
