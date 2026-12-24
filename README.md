# SGA Neurocirugía · Zagapharm

Software de gestión administrativa para el Servicio Médico Integral de Neurocirugía (LA-56-AYO-056AYO954-N-258-2026).
Frontend TypeScript + HTML5 (React), backend Python (FastAPI), base PostgreSQL 16.

## Verlo funcionando

1. Instala y abre Docker Desktop.
2. En esta carpeta ejecuta `./iniciar.sh`. Al terminar muestra la dirección, http://localhost:8080, y la contraseña de demostración.

Cuentas de demostración: `medico`, `tecnico`, `almacen`, `compras`, `coordinador`, `biomedico`, `supervisor`, `direccion`, `contrato`, `facturacion`, `administrador`, `auditor`.
Pacientes, precios, contratos, marcas y existencias son **ficticios**. Unidades, procedimientos, insumos y equipos vienen de los anexos.

### Recorrido de 5 minutos

1. `medico`: Solicitar cirugía. Elige un procedimiento, mira las existencias y envía.
2. `tecnico`: abre la cirugía, firma el acuse, surte la sala, inicia, termina y concilia (devuelve una pieza).
3. `almacen`: Devoluciones de sala. Confirma la pieza devuelta.
4. `tecnico`: genera la cédula y ábrela en PDF.
5. `contrato`: Tablero y reportes. Revisa el presupuesto descontado.

## Carpetas

| Carpeta | Contenido |
|---|---|
| `diagramas/` | `SGA Neurocirugia.drawio` (editable en app.diagrams.net), PDF y el generador |
| `base_datos/` | Esquema, permisos y catálogos en SQL. `roles_permisos.json` es la fuente única de perfiles |
| `backend/` | API, reglas de negocio, PDF, Excel y pruebas |
| `frontend/` | Aplicación web responsiva |
| `lector/` | Programa que conecta la antena y la impresora RFID con el sistema |
| `docs/` | Matriz de cumplimiento del Anexo 1.3 |

## Desarrollo sin Docker

```bash
createdb sga && for f in base_datos/0*.sql; do psql -d sga -v ON_ERROR_STOP=1 -f "$f"; done
cd backend && pip install -r requirements-dev.txt
export SGA_BD=postgresql:///sga SGA_COOKIE_SEGURA=0 SGA_DEMO_CLAVE=UnaClave2027
python -m app.demo && uvicorn app.main:app --reload        # puerto 8000
cd ../frontend && npm ci && npm run dev                      # http://localhost:5173
```

Pruebas: `cd backend && SGA_PRUEBAS_ADMIN=postgresql:///postgres python -m pytest`. Crean y borran la base `sga_pruebas`.

## Producción

1. Servidor Linux con Docker, dominio y certificado de validación extendida RSA 2048 en `certificados/cadena.pem` y `certificados/llave.pem`.
2. `.env` con `BD_CLAVE`, `SGA_SECRETO`, `RESPALDO_CLAVE` y `SGA_TELEFONO_CAT`. No copies el `.env` de la demostración.
3. `docker compose -f docker-compose.yml -f docker-compose.produccion.yml up -d --build`
4. Primera cuenta: `docker compose exec api python -m app.crear_admin usuario "Nombre completo"`
5. Como administrador captura contratos, precios ofertados, paquetes, mínimos y usuarios.
6. Programa `respaldo.sh` a diario y copia el resultado fuera del servidor.

No cargues la demostración en la base de producción: la bitácora no se puede borrar.

## Entrada de inventario

- **Con requisición:** Almacén abre la requisición por recibir, cuenta y confirma.
- **Directa:** Almacén > Registrar entrada. Sirve para mercancía sin requisición y para el inventario inicial. Se elige el insumo del catálogo y se capturan cantidad, lote y caducidad.

En los dos casos cada pieza recibe un consecutivo por insumo (`SLP-I005-000046`), su QR y su EPC. El número nunca se repite.

## Seguridad

- **Código de verificación (TOTP).** Obligatorio para el administrador del sistema, opcional para los demás. Se cambia por perfil en Usuarios y perfiles. Los secretos se guardan cifrados con `SGA_SECRETO`; si cambia, hay que restablecer los códigos.
- **Inactividad.** La sesión se cierra a los 15 minutos sin uso (`SGA_MINUTOS_INACTIVIDAD`) y siempre a las 10 horas (`SGA_HORAS_SESION`).
- **Intentos.** 5 fallos bloquean la cuenta; 30 fallos en 15 minutos frenan a toda la red de donde vienen. Si pones un balanceador delante, configura `real_ip` en nginx para que no todos parezcan la misma dirección.
- **Respaldos cifrados** con AES-256 si `.env` tiene `RESPALDO_CLAVE`.

## RFID

La función usa etiquetas y lectores UHF EPC Gen 2 (902 a 928 MHz). La antena solo informa: las piezas cambian de estado cuando una persona revisa la lectura y la confirma.

1. **Alta del lector.** Usuarios y perfiles > Lectores RFID. Copia la llave; se muestra una sola vez.
2. **Etiquetas.** En una requisición recibida, «Archivo para impresora RFID» descarga un archivo ZPL II que imprime la etiqueta y graba el EPC de 96 bits. Sirve para impresoras Zebra RFID y compatibles. Para 300 ppp agrega `?ppp=300` a la dirección.
3. **Conexión de la antena.** En la PC del almacén, con Python 3.10 o posterior:

```bash
pip install sllurp                                # solo para lectores LLRP
export SGA_URL=https://tu-dominio SGA_LLAVE=la-llave   # en Windows (cmd): set SGA_URL=... y set SGA_LLAVE=...
python lector/puente_rfid.py leer --fuente llrp --lector 192.168.1.20 --antenas 1,2
python lector/puente_rfid.py imprimir "Etiquetas RFID 20.zpl" --impresora 192.168.1.50
```

`--fuente tcp` atiende lectores que mandan un EPC por línea y `--fuente teclado` los que escriben como teclado. Si se cae el internet, guarda las lecturas 5 minutos y las reenvía.
Un lector que sepa hacer peticiones web puede enviar directo: `POST /api/rfid/lecturas`, encabezado `X-Llave` y cuerpo `{"epcs": ["2FC1B1D6DFFC2DD67B21C454"]}`.

**Probar sin equipo**, con la demostración encendida: `docker compose exec api python -m app.simular_antena`. Durante 5 minutos simula una antena en el Hospital Dr. Ignacio Morones Prieto y deja sin leer una de cada 40 piezas. Entra como `tecnico` a Lectura RFID.

**Si ya habías instalado el sistema**, actualiza la base una sola vez y vuelve a correr `./iniciar.sh`:

```bash
docker compose exec -T bd psql -U sga -d sga -v ON_ERROR_STOP=1 < base_datos/actualizaciones/2026-12-24_rfid.sql
docker compose exec -T bd psql -U sga -d sga -v ON_ERROR_STOP=1 < base_datos/actualizaciones/2026-12-24_reporte_insumo.sql
docker compose exec -T bd psql -U sga -d sga -v ON_ERROR_STOP=1 < base_datos/actualizaciones/2026-12-24_entrada_directa.sql
docker compose exec -T bd psql -U sga -d sga -v ON_ERROR_STOP=1 < base_datos/actualizaciones/2026-12-24_seguridad.sql
```
