# TSD · SGA Neurocirugía

**Especificación técnica**
Versión del sistema: 1.0 · Fecha: 24/12/2026 · Requisitos de producto: [PRD.md](PRD.md)
Estado del documento: describe el código tal como está en esta carpeta

---

## 1. Propósito

Este documento describe cómo está construido el SGA: arquitectura, tecnologías, modelo de datos, seguridad, API, integración RFID, configuración, despliegue, pruebas y operación. Está dirigido a quien vaya a mantener, desplegar o auditar el sistema.

## 2. Arquitectura

```
 Navegador (React SPA)                PC del almacén
        │ HTTPS                        puente_rfid.py ◄── antena LLRP / TCP / teclado
        ▼                                     │ HTTPS + X-Llave
 ┌──────────────── nginx (web) ───────────────┴───┐      impresora RFID ◄── ZPL por TCP 9100
 │ TLS, cabeceras de seguridad, límite /api/entrar │
 │ sirve /  (estáticos)    proxy /api → api:8000   │
 └──────────────────────┬─────────────────────────┘
                        ▼
 ┌──────────── api (FastAPI + uvicorn, 2 workers) ─┐
 │ rutas/api.py  → valida entrada (Pydantic)        │
 │ servicios/*   → reglas de negocio, una transacción│
 │ seguridad.py  → sesión, permisos, alcance, TOTP  │
 │ documentos    → PDF (ReportLab), Excel, ZPL, QR  │
 └───────┬──────────────────────────────┬──────────┘
         ▼                              ▼
  PostgreSQL 16 (bd)              volumen «archivos»
  esquema sga, volumen «datos»    (documentos subidos)
```

Tres contenedores (`bd`, `api`, `web`) orquestados con Docker Compose en un solo servidor. No hay colas, caché externa ni servicios de terceros en tiempo de ejecución.

**Decisiones de diseño**

| Decisión | Motivo |
|---|---|
| Monolito con servicios por dominio | Equipo pequeño, un solo cliente; las reglas cruzan dominios (cirugía ↔ almacén ↔ presupuesto) dentro de una transacción |
| SQL directo con psycopg, sin ORM | Consultas de reporte complejas, bloqueos explícitos (`FOR UPDATE`) y vistas; el esquema es la fuente de verdad |
| Flujos de estado en tabla (`flujo`) | Numeral 4.5: transiciones y permisos configurables sin cambiar código |
| Una fila por pieza física | Trazabilidad unitaria hasta el paciente, PEPS por caducidad y RFID por EPC |
| Bitácora y kardex inmutables por trigger | Auditoría que ni el código ni un administrador de la aplicación pueden alterar |
| Sesión por cookie opaca en base de datos | Revocación inmediata, cierre por inactividad en el servidor, sin JWT |

## 3. Stack tecnológico

| Capa | Tecnología | Versión |
|---|---|---|
| Frontend | React, TypeScript, Vite | React ^19.3, TypeScript ^7.1, Vite ^8.4 |
| Lectura de QR en cámara | jsQR | ^1.4 |
| Tipografía | Albert Sans, Michroma (fontsource, servidas localmente) | — |
| Servidor web | nginx | 1.27-alpine |
| Backend | Python, FastAPI, uvicorn | Python 3.13, FastAPI ≥ 0.121, uvicorn ≥ 0.32 |
| Acceso a datos | psycopg 3 + psycopg_pool | ≥ 3.2 |
| Documentos | ReportLab (PDF), openpyxl (Excel), segno (QR) | ≥ 4.2, ≥ 3.1, ≥ 1.6 |
| Criptografía | cryptography (Fernet), hashlib (scrypt), hmac (TOTP) | ≥ 44 |
| Base de datos | PostgreSQL | 16-alpine |
| Contenedores | Docker, Docker Compose | Compose ≥ 2.24 (usa `!override`) |
| Puente RFID | Python 3.10+, biblioteca estándar; `sllurp` solo para LLRP | — |
| Pruebas | pytest, httpx | ≥ 8, ≥ 0.27 |

## 4. Estructura del repositorio

| Ruta | Contenido |
|---|---|
| [backend/app/main.py](../backend/app/main.py) | Aplicación FastAPI, middleware anti-CSRF, manejadores de error, `/api/salud` |
| [backend/app/config.py](../backend/app/config.py) | Configuración por variables de entorno |
| [backend/app/bd.py](../backend/app/bd.py) | Pool de conexiones, envoltorio `BD`, `ErrorNegocio` |
| [backend/app/seguridad.py](../backend/app/seguridad.py) | Contraseñas, sesiones, TOTP, `Actor` (permisos y alcance), bitácora |
| [backend/app/rutas/](../backend/app/rutas/) | `api.py` (96 rutas) y `modelos.py` (esquemas de entrada) |
| [backend/app/servicios/](../backend/app/servicios/) | `base`, `almacen`, `cirugia`, `equipos`, `rfid`, `consultas`, `documentos` |
| `backend/app/demo.py`, `crear_admin.py`, `simular_antena.py` | Utilidades de línea de comandos |
| [backend/tests/](../backend/tests/) | Pruebas de integración contra PostgreSQL real |
| [base_datos/](../base_datos/) | `01_esquema.sql`, `02_seguridad.sql` (generado), `03_catalogos.sql` (generado), `actualizaciones/` |
| [base_datos/roles_permisos.json](../base_datos/roles_permisos.json) | Fuente única de permisos, perfiles y flujos; `generar_semillas.py` produce `02_seguridad.sql` |
| [fuente/catalogos_licitacion.json](../fuente/catalogos_licitacion.json) | Catálogos de los anexos: 21 unidades, 274 bienes, 79 procedimientos, 261 equipos |
| [frontend/src/](../frontend/src/) | `main.tsx` (rutas y marco), `api.ts` (cliente), `paginas/`, `piezas.tsx` (componentes) |
| [lector/puente_rfid.py](../lector/puente_rfid.py) | Puente entre antena/impresora y la API |
| `diagramas/` | Diagrama drawio y PDF, con su generador |
| `iniciar.sh`, `respaldo.sh`, `docker-compose*.yml` | Arranque de la demostración, respaldo y orquestación |

## 5. Backend

### 5.1 Capas

1. **Ruta** (`rutas/api.py`): recibe la petición, valida el cuerpo con un modelo Pydantic (`extra="forbid"`: cualquier campo desconocido se rechaza) y llama a un servicio. La dependencia `Ctx` entrega la conexión, el `Actor` y los servicios.
2. **Servicio** (`servicios/*`): aplica reglas, permisos (`actor.exigir`) y alcance (`actor.exigir_unidad`), bloquea filas con `FOR UPDATE`, escribe y audita. Los servicios se heredan en cadena: `Servicio → ServicioAlmacen → ServicioCirugia → ServicioEquipos / ServicioDocumentos`.
3. **Base**: restricciones `CHECK`, `UNIQUE`, claves foráneas y triggers garantizan los invariantes aunque falle el código.

### 5.2 Transacciones y concurrencia

- Cada petición usa una conexión del pool (mín. 1, máx. 12 por worker; 2 workers) y **una sola transacción**: se confirma al terminar sin error y se revierte si hay excepción.
- Excepción deliberada: los intentos de acceso fallidos se confirman (`commit`) antes de responder 401, para que el conteo de intentos sobreviva al error.
- Las entidades con estado se leen con `SELECT … FOR UPDATE` antes de cambiarlas. La reserva de piezas bloquea las piezas candidatas en orden PEPS.
- El consecutivo de pieza se obtiene con `UPDATE bien SET consecutivo = consecutivo + n … RETURNING`, que bloquea el renglón: no hay números repetidos.
- Los folios (`SERIE-AAAA-00001`) los genera la función `nuevo_folio()` con `INSERT … ON CONFLICT DO UPDATE`, atómica por serie y año.

### 5.3 Flujos configurables

`Servicio.transicion(entidad, fila, hasta)` busca en la tabla `flujo` la terna `(entidad, desde, hasta)`. Si no existe, el paso no está permitido; si existe, exige el permiso asociado, cambia el estado y registra la acción en la bitácora con `desde` y `hasta`. Entidades con flujo: `solicitud`, `requisicion`, `cedula`, `ticket`. Los flujos se definen en `roles_permisos.json`.

### 5.4 Errores

| Origen | Respuesta |
|---|---|
| `ErrorNegocio` | Código indicado (409 por omisión; 401, 403, 404, 422, 423, 429, 503) con `{"error": "...", "extra": ...}` |
| Validación Pydantic | 422, «Revisa estos datos: campo, campo» |
| `IntegrityError` de PostgreSQL | 409, mensaje genérico; detalle al log |
| Cualquier otra excepción | 500, mensaje genérico; traza completa al log |

`extra` lleva señales para el cliente, p. ej. `{"cambiar_clave": true}` o `{"activar_2fa": true}`.

### 5.5 Reglas de negocio implementadas en código

| Regla | Dónde |
|---|---|
| PEPS/PCPS: `caducidad ASC NULLS LAST, entrada_en, id` | `almacen.ORDEN_PEPS`, `reservar`, `surtir` |
| Programada todo o nada; urgencia parcial + incidencia automática | `cirugia._apartar` |
| Reserva de urgencia intocable para programadas | `almacen.reservar` |
| No surtir una pieza si hay otra apartada que caduca antes | `cirugia.surtir` |
| Máximo del contrato por renglón | `almacen.crear_requisicion`, `entrada_directa` |
| Caducidad mínima de 12 meses salvo justificación | `almacen.recibir_compra`, `entrada_directa` |
| Cédula: precio congelado, contrato vigente con disponible suficiente | `cirugia.generar_cedula` |
| Correctivo en 12 h; sustitución con 3 fallas en 30 días | `equipos.HORAS_CORRECTIVO`, `FALLAS_PARA_SUSTITUIR` |
| Equipo operativo con datos completos y ≤ 5 años | `equipos.actualizar` |
| Segregación de funciones | Servicios y `CHECK` en `requisicion`, `compra`, `cedula`, `revision_inventario` |

## 6. Modelo de datos

Esquema `sga` en PostgreSQL 16. Claves `GENERATED ALWAYS AS IDENTITY`, importes `numeric`, fechas `timestamptz` con la sesión en `America/Mexico_City`.

| Dominio | Tablas |
|---|---|
| Contrato y organización | `partida`, `contrato` (con `contrato_origen_id` para extensiones), `unidad` |
| Seguridad | `permiso`, `perfil`, `perfil_permiso`, `usuario`, `usuario_alcance`, `sesion`, `acceso_fallido` |
| Catálogos | `area_servicio`, `procedimiento`, `procedimiento_unidad`, `bien` (INSUMO/SET/EQUIPO), `paquete_bien`, `stock_parametro`, `catalogo`, `catalogo_valor` |
| Flujos y folios | `flujo`, `folio`, función `nuevo_folio()` |
| Abasto | `requisicion`, `requisicion_detalle`, `compra`, `lote`, `pieza`, `movimiento`, `traslado`, `traslado_pieza` |
| RFID | `lector`, `lectura_rfid`, `conteo_rfid`, `conteo_rfid_pieza` |
| Cirugías | `paciente`, `solicitud`, `solicitud_bien`, `solicitud_equipo`, `cedula`, `cedula_detalle`, `corte`, `solicitud_tecnico` |
| Equipo y soporte | `equipo`, `mantenimiento`, `ticket`, `incidencia`, `revision_inventario`, `revision_detalle` |
| Expediente y auditoría | `documento`, `bitacora` |
| Vistas | `v_existencia` (disponible, reservada, en sala, mínimos por unidad e insumo), `v_presupuesto` (ejercido y disponible por contrato, excluye cédulas rechazadas) |

**Invariantes en la base**

- `pieza.codigo` y `pieza.epc` únicos; EPC de 24 hexadecimales (96 bits).
- `pieza.estado` restringido a 8 valores; índice parcial `pieza_peps` sobre las disponibles.
- `bitacora` y `movimiento`: trigger `solo_agregar()` rechaza `UPDATE`, `DELETE` y `TRUNCATE`.
- Segregación: `autorizo <> solicito`, `recibio <> compro`, `valido <> genero`, `valido <> reviso`.
- `compra_origen`: una entrada directa exige unidad y receptor; una compra por requisición exige comprador.
- Un solo conteo RFID abierto por unidad (índice único parcial).
- `usuario_alcance`: exactamente una de unidad o partida por fila.

## 7. Seguridad

| Control | Implementación |
|---|---|
| Contraseñas | scrypt (N=2¹⁴, r=8, p=1, sal de 16 bytes); mínimo 10 caracteres con letras y números; hash señuelo para igualar tiempos si el usuario no existe |
| Sesión | Token aleatorio de 32 bytes en cookie `sga_sesion` (HttpOnly, SameSite=Strict, Secure en producción); en la base solo su SHA-256 |
| Vigencia | 10 h absolutas (`SGA_HORAS_SESION`) y 15 min de inactividad (`SGA_MINUTOS_INACTIVIDAD`). Solo renuevan la actividad las peticiones con `x-activa: 1`, que el cliente envía si hubo teclado, ratón o toque en el último minuto; el sondeo automático no mantiene viva la sesión |
| TOTP | RFC 6238, SHA-1, 6 dígitos, paso de 30 s, tolerancia ±1 paso, sin reutilizar un código ya aceptado (`totp_paso`); secreto cifrado con Fernet derivado de `SGA_SECRETO`; 8 códigos de respaldo de un solo uso guardados como SHA-256 |
| Fuerza bruta | 5 fallos bloquean la cuenta; 30 fallos por IP en 15 min devuelven 429; en producción nginx limita `/api/entrar` a 60/min por IP con ráfaga de 20 |
| CSRF | Cookie SameSite=Strict más cabecera propia obligatoria `x-sga: 1` en todo método distinto de GET/HEAD (salvo `/api/rfid/*`, que no usa cookie) |
| Autorización | Permiso por acción (`actor.exigir`) y alcance por unidad (`actor.exigir_unidad`) en cada servicio; el alcance se calcula en cada petición desde `usuario_alcance` o es global |
| Lectores RFID | Llave aleatoria mostrada una vez; se guarda su SHA-256; viaja en la cabecera `X-Llave`; el puente se niega a usar HTTP salvo localhost |
| Archivos | Máximo 20 MiB; se guarda SHA-256, tipo MIME y tamaño; se sirven con `Content-Disposition` y `no-store` |
| Excel | Neutraliza textos que Excel interpretaría como fórmula |
| Cabeceras (nginx) | HSTS 1 año, CSP `default-src 'self'`, `X-Frame-Options DENY`, `nosniff`, `Referrer-Policy same-origin`, `Permissions-Policy` (cámara solo propia para escanear QR) |
| TLS | Solo producción: TLS 1.2/1.3, HTTP/2, redirección 80 → 443, certificado EV RSA 2048 |
| Superficie | OpenAPI, Swagger y ReDoc desactivados; `server_tokens off`; contenedor de la API corre como usuario sin privilegios |
| Respaldos | `pg_dump -Fc` y tar de archivos, cifrados con AES-256-CBC + PBKDF2 (600 000 iteraciones) si hay `RESPALDO_CLAVE` |

## 8. API

### 8.1 Convenciones

- Base: `/api`. JSON en entrada y salida; `multipart/form-data` para subir documentos.
- Autenticación por cookie de sesión. Toda escritura requiere la cabecera `x-sga: 1`.
- Respuestas de error: `{"error": "mensaje en español", "extra": {...}}`.
- Todas las respuestas `/api` llevan `Cache-Control: no-store`.
- Fechas con zona (`AwareDatetime`); el cliente envía la hora del centro de México (`-06:00`).
- No se publica OpenAPI. Este apartado es el contrato.

### 8.2 Catálogo de rutas

| Grupo | Rutas |
|---|---|
| Acceso | `POST /entrar` (devuelve `falta_codigo` si pide TOTP), `POST /salir`, `POST /clave`, `POST /actividad`, `POST /2fa/iniciar`, `POST /2fa/activar`, `POST /2fa/quitar`, `GET /yo` |
| Inicio y reportes | `GET /alertas`, `GET /tablero`, `GET /reporte.{pdf\|xlsx}` |
| Catálogos | `GET /catalogos` (bienes, procedimientos, áreas, partidas, contratos, listas, valores) |
| Abasto | `GET/POST /requisiciones`, `GET /requisiciones/{id}`, `POST /requisiciones/{id}/resolver`, `POST /compras`, `POST /compras/{id}/recibir`, `GET /compras/{id}/etiquetas.pdf`, `GET /compras/{id}/etiquetas.zpl?ppp=203\|300` |
| Entrada directa | `GET/POST /entradas`, `GET /bienes/{id}/lotes` |
| Almacén | `GET /existencias`, `GET /piezas`, `GET /trazabilidad/{codigo}`, `POST /devoluciones`, `GET/POST /traslados`, `POST /traslados/{id}/recibir`, `POST /bajas`, `PUT /parametros` |
| RFID | `POST /rfid/lecturas` (dispositivo), `GET /rfid/vivo`, `GET/POST /rfid/conteos`, `GET /rfid/conteos/{id}`, `POST /rfid/conteos/{id}/piezas`, `POST /rfid/conteos/{id}/cerrar`, `POST /rfid/conteos/{id}/cancelar` |
| Pacientes y cirugías | `GET/POST /pacientes`, `GET/POST /cirugias`, `GET /cirugias/{id}`, `POST /cirugias/{id}/{reintentar\|cancelar\|acusar\|surtir\|iniciar\|terminar\|conciliar\|cedula}`, `POST /cirugias/{id}/autorizar/{bien_id}`, `GET /cirugias/{id}/solicitud.pdf` |
| Cédulas y cortes | `GET /cedulas`, `GET /cedulas/{id}/cedula.pdf`, `POST /cedulas/{id}/firmada`, `POST /cedulas/{id}/validar`, `GET/POST /cortes` |
| Documentos | `GET/POST /documentos/{entidad}/{id}`, `GET /documento/{id}` |
| Equipo médico | `GET /equipos`, `PUT /equipos/{id}`, `GET/POST /equipos/{id}/mantenimientos`, `POST /mantenimientos/{id}/cerrar`, `GET /equipos/{id}/etiqueta.pdf` |
| Mesa de ayuda | `GET/POST /tickets`, `POST /tickets/{id}/avanzar` |
| Personal técnico | `GET/POST /tecnicos`, `POST /tecnicos/{id}/asignar` |
| Supervisión semanal | `GET/POST /semanal`, `GET /semanal/{id}`, `POST /semanal/{id}/validar`, `POST /incidencias` |
| Administración | `GET/POST /usuarios`, `PATCH /usuarios/{id}`, `PUT /perfiles/{clave}/permisos`, `PUT /bienes/{id}`, `PUT /procedimientos/{id}`, `PUT /procedimientos/{id}/paquete`, `POST /listas`, `PUT /listas/{clave}`, `GET/POST /contratos`, `GET/POST /lectores`, `PATCH /lectores/{id}`, `GET /bitacora` |
| Salud | `GET /salud` (consulta `SELECT 1`) |

Los modelos de entrada de cada ruta están en [modelos.py](../backend/app/rutas/modelos.py).

### 8.3 API de dispositivos RFID

```
POST /api/rfid/lecturas
X-Llave: <llave del lector>
Content-Type: application/json

{"epcs": ["2FC1B1D6DFFC2DD67B21C454", "..."]}     // hasta 2000 EPC de 24 hex
```

- No usa sesión ni `x-sga`. 401 si la llave no corresponde a un lector activo.
- Agrega por `(lector, epc)`: `primera`, `ultima`, `veces`. Actualiza `lector.ultima_lectura`.
- Purga en cada llamada las lecturas de ese lector con más de 7 días.
- Un envío con lista vacía sirve de latido (el puente lo manda cada 30 s si no hay etiquetas).

## 9. Integración RFID

| Aspecto | Especificación |
|---|---|
| Estándar | UHF EPC Class 1 Gen 2, 902–928 MHz |
| EPC | 96 bits aleatorios por pieza (`secrets.token_hex(12)`); no sigue codificación GS1 SGTIN |
| Código legible | `<clave del bien>-<consecutivo de 6 dígitos>`, también codificado en el QR |
| Etiquetas | ZPL II que imprime la etiqueta y graba el EPC; 203 ppp por omisión, `?ppp=300` |
| Puente | `puente_rfid.py leer --fuente llrp\|tcp\|teclado`; agrupa EPC, los envía cada pocos segundos, conserva 5 min si no hay red; `imprimir` manda el ZPL al puerto 9100 de la impresora |
| Uso en la aplicación | Surtido, devoluciones y traslados por lote; vista en vivo (`/rfid/vivo`, ventana 5–600 s); conteo de inventario con comparación contra lo esperado |
| Principio | La lectura nunca cambia estados por sí sola; una persona confirma |
| Simulación | `python -m app.simular_antena`: 5 min de lecturas en una unidad de San Luis Potosí, omitiendo 1 de cada 40 piezas |

## 10. Documentos generados

| Documento | Formato | Generador |
|---|---|---|
| Solicitud de cirugía | PDF carta | `pdf_solicitud` |
| Cédula de validación (16 datos del numeral 4.10) | PDF | `pdf_cedula` |
| Etiquetas de piezas con QR | PDF | `etiquetas_piezas` |
| Etiquetas RFID | ZPL II | `etiquetas_rfid` |
| Etiqueta QR de equipo | PDF | `etiqueta_equipo` |
| Reporte del tablero | PDF | `pdf_reporte` |
| Reporte completo | Excel, 11 hojas: Procedimientos 4.10, Consumo por unidad, Por área, Tipo de procedimiento, Insumos más usados, Médico tratante, Tendencia mensual, Presupuesto, Mensual por unidad, Existencias, Equipo médico | `hoja_excel` |

Los PDF llevan logotipo, folio, pie con licitación y teléfono de la mesa de ayuda (`SGA_TELEFONO_CAT`).

## 11. Configuración

| Variable | Uso | Valor por omisión |
|---|---|---|
| `BD_CLAVE` | Contraseña de PostgreSQL (Compose) | Obligatoria |
| `SGA_BD` | Cadena de conexión | `postgresql://sga@localhost:5432/sga` |
| `SGA_SECRETO` | Cifra los secretos TOTP; ≥ 24 caracteres | Obligatoria en Compose |
| `SGA_ARCHIVOS` | Carpeta de documentos subidos | `./archivos` (`/archivos` en contenedor) |
| `SGA_COOKIE_SEGURA` | Cookie `Secure` | `1` (la demostración usa `0`) |
| `SGA_HORAS_SESION` | Vigencia absoluta | `10` |
| `SGA_MINUTOS_INACTIVIDAD` | Cierre por inactividad | `15` |
| `SGA_TELEFONO_CAT` | Teléfono de la mesa de ayuda en documentos | `Por definir` |
| `SGA_LICITACION`, `SGA_PROVEEDOR` | Textos de documentos | Número de licitación, `Zagapharm` |
| `SGA_DEMO_CLAVE` | Contraseña de las cuentas de demostración | Vacía en producción |
| `RESPALDO_CLAVE` | Cifrado de respaldos | Sin cifrar si falta (con aviso) |
| `PUERTO` | Publicación del contenedor web | `127.0.0.1:8080` |
| `SGA_URL`, `SGA_LLAVE` | Puente RFID | — |

## 12. Despliegue

### 12.1 Demostración local

`./iniciar.sh` crea `.env` con claves aleatorias si no existe, levanta los tres contenedores, espera `/api/salud` y carga datos ficticios (`app.demo`, que se niega a correr si ya hay usuarios). Queda en `http://localhost:8080`.

### 12.2 Producción

1. Servidor Linux con Docker y Compose ≥ 2.24; dominio con puertos 80 y 443.
2. `certificados/cadena.pem` y `certificados/llave.pem` (EV, RSA 2048), `chmod 600`.
3. `.env` con `BD_CLAVE`, `SGA_SECRETO`, `RESPALDO_CLAVE`, `SGA_TELEFONO_CAT`.
4. `docker compose -f docker-compose.yml -f docker-compose.produccion.yml up -d --build`. La capa de producción fuerza cookie segura, vacía `SGA_DEMO_CLAVE`, publica 80/443 y monta `nginx.produccion.conf`.
5. Primera cuenta: `docker compose exec api python -m app.crear_admin usuario "Nombre"`.
6. Carga de contratos, precios, paquetes, mínimos y usuarios desde la aplicación.
7. `respaldo.sh` diario por cron y copia fuera del servidor.

Detrás de un balanceador hay que configurar `real_ip` en nginx; si no, el límite por IP verá a todos como una sola dirección.

### 12.3 Base de datos

- Instalación nueva: PostgreSQL ejecuta `base_datos/0*.sql` al crear el volumen (`docker-entrypoint-initdb.d`). `01_esquema.sql` ya incluye todos los cambios.
- Instalación existente: aplicar una sola vez, en orden, los scripts de `base_datos/actualizaciones/` con `psql -v ON_ERROR_STOP=1`. Cada script es transaccional salvo `reporte_insumo` (una sola sentencia).
- Cambios de perfiles o permisos: editar `roles_permisos.json` y regenerar con `generar_semillas.py`.

### 12.4 Restauración

Descifrar con `openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass env:RESPALDO_CLAVE`, restaurar la base con `pg_restore` y los archivos con `tar -xz` en el volumen `archivos`.

## 13. Pruebas

- 22 pruebas de integración en `backend/tests/` contra una base PostgreSQL real que se crea y se borra en cada corrida (`sga_pruebas`).
- Ejecución: `cd backend && SGA_PRUEBAS_ADMIN=postgresql:///postgres python -m pytest`.
- Cobertura funcional: flujo completo de cirugía a corte, programada sin existencias, urgencia con incidencia, reserva de urgencia, tope de presupuesto, catálogo y máximos, alcance y perfiles, equipos y mesa de ayuda, revisión semanal, traslados, RFID, entrada directa, insumos por pedir, reporte de insumo, QR, vector oficial RFC 6238, TOTP, bloqueo por códigos, perfil que exige TOTP, inactividad y límite por dirección.
- Frontend: `npm run build` ejecuta `tsc --noEmit` (verificación de tipos). No hay pruebas automatizadas de interfaz.

## 14. Operación

| Tema | Estado actual |
|---|---|
| Salud | `GET /api/salud`; healthcheck de PostgreSQL en Compose; `restart: unless-stopped` en los tres servicios |
| Logs | Salida estándar de los contenedores (`docker compose logs`); errores inesperados con traza completa |
| Auditoría | Tabla `bitacora`, consultable en la aplicación por administrador del sistema, administrador del contrato y auditor |
| Capacidad | 2 workers × hasta 12 conexiones = 24 conexiones a PostgreSQL; un solo servidor |
| Limpieza automática | Sesiones vencidas al iniciar sesión; intentos fallidos de más de 1 día; lecturas RFID de más de 7 días |

## 15. Limitaciones conocidas y mejoras recomendadas

| # | Limitación | Recomendación |
|---|---|---|
| L1 | Migraciones manuales sin registro de cuáles se aplicaron | Tabla de versión de esquema o una herramienta de migraciones |
| L2 | Carpeta sin control de versiones ni integración continua | Repositorio git y pipeline que corra pytest y el build del frontend |
| L3 | Sin pruebas automatizadas de interfaz | Recorridos clave con Playwright (solicitud, surtido, conciliación, cédula) |
| L4 | Un solo servidor; sin réplica de base | Respaldos fuera del servidor verificados con restauraciones periódicas; evaluar réplica si el SLA lo exige |
| L5 | Logs solo en contenedor, sin métricas ni alertas | Rotación de logs y monitoreo externo de `/api/salud` |
| L6 | `POST /api/rfid/lecturas` sin límite de frecuencia propio | `limit_req` en nginx para esa ruta |
| L7 | EPC aleatorio, no GS1 SGTIN | Suficiente para lectura cerrada; cambiar si el organismo exige interoperabilidad GS1 |
| L8 | RFID y arranque con Docker sin prueba en hardware real | Ver riesgos R1 y R2 del PRD |
| L9 | Sin OpenAPI publicado | Generar el esquema en desarrollo para documentación, manteniéndolo cerrado en producción |
