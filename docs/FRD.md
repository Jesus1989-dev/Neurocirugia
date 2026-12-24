# FRD · SGA Neurocirugía

**Documento de requisitos funcionales**
Versión del sistema: 1.0 · Fecha: 24/12/2026
Documentos relacionados: [PRD](PRD.md) (qué y por qué) · [SDD](SDD.md) (diseño) · [TSD](TSD.md) (tecnología)
Estado del documento: describe el comportamiento del código tal como está en esta carpeta

---

## 1. Convenciones

Cada función se describe con:

- **Permiso:** clave del permiso que exige. Si aparecen varias separadas por «o», basta una.
- **Alcance:** la unidad del registro debe estar entre las unidades de la persona; si no, responde 403 «Esta unidad médica está fuera de tu alcance».
- **Entrada:** campos principales. Cualquier campo no definido se rechaza con 422.
- **Proceso:** pasos que ejecuta el sistema, en orden.
- **Validaciones:** reglas que, si fallan, cancelan toda la operación (no queda nada a medias) y devuelven el mensaje indicado.
- **Resultado:** cambios de estado, registros creados y respuesta.
- **Bitácora:** acción registrada.

Reglas comunes a todas las funciones:

| ID | Regla |
|---|---|
| FR-G01 | Cada petición se ejecuta en una sola transacción: o se aplica todo o nada |
| FR-G02 | Un registro con estado se bloquea al leerlo para cambiarlo; dos personas no pueden moverlo a la vez |
| FR-G03 | Los cambios de estado de solicitud, requisición, cédula y reporte se validan contra la tabla `flujo`. Si la transición no existe: «La solicitud está en «estado» y no admite este paso» |
| FR-G04 | Los folios tienen la forma `SERIE-AAAA-00001` y son consecutivos por serie y año: CIR, REQ, OC, ENT, TRA, CED, COR, INC, CAT, TEC, INV, CON |
| FR-G05 | Toda escritura del navegador exige la cabecera `x-sga: 1`; sin ella responde 403 «Petición no permitida» |
| FR-G06 | Los mensajes de error están en español, sin detalles técnicos. Un error inesperado responde 500 con «Algo falló de nuestro lado…» |
| FR-G07 | Las fechas y horas se interpretan en la zona del centro de México |

## 2. Acceso y cuenta

### FR-ACC-01 Iniciar sesión

- **Entrada:** usuario, contraseña, código (opcional).
- **Proceso:**
  1. Si la IP acumula 30 fallos en 15 min → 429 «Demasiados intentos desde esta red. Espera 15 minutos».
  2. Busca el usuario (sin distinguir mayúsculas) y verifica la contraseña. Si el usuario no existe, verifica contra un hash señuelo para tardar lo mismo.
  3. Usuario inexistente o inactivo → 401 «Usuario o contraseña incorrectos».
  4. Cuenta bloqueada → 423 «Cuenta bloqueada. Pide al administrador del sistema que la desbloquee».
  5. Contraseña incorrecta → suma un intento; al 5.º bloquea la cuenta; 401.
  6. Si la persona tiene código de verificación y no lo envió → responde `falta_codigo` sin crear sesión.
  7. Código incorrecto o ya usado → cuenta como intento fallido; 401.
  8. Si todo es correcto: reinicia intentos, borra sesiones vencidas, crea sesión (10 h) y pone la cookie.
- **Resultado:** cookie `sga_sesion`. Los fallos se guardan aunque la respuesta sea error.
- **Bitácora:** «Inició sesión», «Intento de acceso fallido», «Código de verificación incorrecto».

### FR-ACC-02 Sesión vigente

- En cada petición la sesión debe existir, no haber pasado 10 h y tener actividad en los últimos 15 min. Si no → 401 «Tu sesión terminó. Vuelve a entrar»; el navegador vuelve a la pantalla de entrada.
- La actividad se renueva solo con peticiones marcadas `x-activa: 1` (hubo teclado, ratón o toque en el último minuto), como máximo cada 30 s.
- El navegador muestra «¿Sigues ahí?» al minuto 14 sin uso; si nadie responde en un minuto, cierra la sesión.
- Con contraseña temporal: todo responde 403 «Cambia tu contraseña temporal para continuar» hasta cambiarla.
- Si el perfil exige código y la persona no lo tiene activo: 403 «Activa tu código de verificación para continuar».

### FR-ACC-03 Cambiar contraseña

- **Entrada:** contraseña actual, nueva.
- **Validaciones:** la actual es correcta; la nueva tiene ≥ 10 caracteres, no solo letras ni solo números.
- **Resultado:** guarda el nuevo hash y quita la marca de contraseña temporal.

### FR-ACC-04 Activar el código de verificación

1. **Iniciar:** exige haber cambiado la contraseña temporal y no tener código activo. Genera un secreto, lo guarda cifrado y devuelve el QR para la app del teléfono.
2. **Activar:** la persona escribe el código que ve. Si coincide (±30 s) → activa el código, genera 8 códigos de respaldo y los muestra una sola vez. Si no → 422 «El código no coincide. Revisa que la hora de tu teléfono sea automática».
3. **Quitar:** exige contraseña y código vigentes.

Un código aceptado no se acepta otra vez. Un código de respaldo se gasta al usarse.

### FR-ACC-05 Datos de la persona en sesión (`/yo`)

Devuelve nombre, perfil, organización, alcance, permisos, unidades a su alcance, minutos de inactividad y el estado del código de verificación. El navegador arma el menú con esos permisos.

## 3. Cirugías

### FR-CIR-01 Registrar paciente

- **Permiso:** `cirugia.solicitar` · **Alcance:** unidad del paciente.
- **Entrada:** unidad, expediente, CURP (opcional, formato oficial), nombre, apellidos, fecha de nacimiento, sexo (F, M, X).
- **Validaciones:** fecha de nacimiento no futura; expediente no repetido en la unidad («El expediente … ya existe en esta unidad. Búscalo en la lista»).
- **Bitácora:** «Registró paciente».

### FR-CIR-02 Solicitar cirugía

- **Permiso:** `cirugia.solicitar` · **Alcance:** unidad.
- **Entrada:** tipo (PROGRAMADA o URGENCIA), unidad, paciente, procedimiento, diagnóstico (clave opcional y texto), primera vez, fecha y hora, sala, notas, renglones (bien y cantidad).
- **Validaciones:**
  - El paciente es de la misma unidad.
  - El procedimiento está licitado y activo para la unidad.
  - Si es programada, la fecha es futura.
  - Hay al menos un renglón y todos pertenecen a la partida de la unidad.
- **Proceso:**
  1. Crea la solicitud en `SIN_STOCK` con folio CIR.
  2. Marca cada renglón como `PAQUETE` si está en el paquete del procedimiento, o como `ADICIONAL`.
  3. Ejecuta FR-CIR-03 (apartar).
- **Resultado:** folio, estado y lista de faltantes (insumo, solicitado, disponible, falta).
- **Bitácora:** «Solicitó cirugía».

### FR-CIR-03 Apartar material

Solo para renglones de tipo INSUMO.

1. Por cada insumo, busca piezas `DISPONIBLE` de la unidad, no caducadas a la fecha de la cirugía, en orden PEPS: caducidad más próxima primero (sin caducidad al final), luego fecha de entrada.
2. **Programada:** no puede tomar las piezas de la reserva de urgencia de la unidad.
3. Pasa las piezas a `RESERVADA`, ligadas a la solicitud, y registra el movimiento `RESERVA`.
4. Si falta algo:
   - **Programada:** libera todo lo apartado y la solicitud queda en `SIN_STOCK` (todo o nada).
   - **Urgencia:** conserva lo apartado, crea una incidencia automática «Urgencia con faltante: …» y sigue.
5. Si no hay faltantes (o es urgencia): pasa a `POR_ACUSAR`.

### FR-CIR-04 Reintentar apartado

- **Permiso:** `cirugia.solicitar`. Solo en `SIN_STOCK`; si no: «Esta solicitud ya tiene su material apartado». Vuelve a ejecutar FR-CIR-03.

### FR-CIR-05 Cancelar

- **Permiso:** `cirugia.solicitar` (vía flujo). Desde `SIN_STOCK`, `POR_ACUSAR` o `PROGRAMADA`.
- **Entrada:** motivo (obligatorio).
- **Validaciones:** ninguna pieza en sala («Ya hay material en sala. Regrésalo al almacén antes de cancelar»).
- **Resultado:** `CANCELADA`; libera las piezas apartadas (movimiento `LIBERACION`).

### FR-CIR-06 Autorizar equipo a llamado

- **Permiso:** `equipo_llamado.autorizar` (supervisor del contrato o administrador del contrato).
- Aplica a bienes que requieren autorización (neuronavegador y aspirador ultrasónico).
- **Validaciones:** la solicitud no está cerrada (`CON_CEDULA` o `CANCELADA`); el bien requiere autorización y aún no la tiene.
- **Bitácora:** «Autorizó equipo a llamado».

### FR-CIR-07 Firmar acuse

- **Permiso:** `cirugia.acusar` · De `POR_ACUSAR` a `PROGRAMADA`.
- **Validaciones:** en programadas, todos los equipos que lo requieren están autorizados («Falta que el supervisor autorice: …»). En urgencias no se exige.
- **Resultado:** registra al técnico y la hora del acuse.

### FR-CIR-08 Surtir a sala

- **Permiso:** `cirugia.surtir` · Solo en `PROGRAMADA` o `EN_CIRUGIA`.
- **Entrada:** lista de códigos QR o EPC (se ignoran repetidos).
- **Proceso por código:**

| Situación de la pieza | Resultado |
|---|---|
| `RESERVADA` para esta solicitud | Pasa a sala |
| `DISPONIBLE` y hay una apartada del mismo insumo | Se acepta solo si no caduca después que la apartada (si no: «usa primero una pieza apartada, caduca antes que …»); la apartada se libera. Nota «Sustituye pieza apartada» |
| `DISPONIBLE`, sin apartada, y aún falta para completar lo solicitado | Pasa a sala. Nota «Completa faltante» |
| `DISPONIBLE`, sin apartada, renglón completo, cirugía `EN_CIRUGIA` | Suma 1 al renglón como `TRANSOPERATORIO`. Nota «Agregada durante la cirugía» |
| `DISPONIBLE` y caducada | Error «La pieza … está caducada» |
| De otra unidad | Error «La pieza … pertenece a otra unidad médica» |
| Cualquier otro estado | Error «La pieza … no se puede surtir: está …» |
| Código inexistente | 404 «El código … no existe en el inventario» |

- **Resultado:** piezas en `EN_SALA`, movimiento `SALIDA_A_SALA`.

### FR-CIR-09 Iniciar y terminar cirugía

- **Iniciar** (`cirugia.surtir`): de `PROGRAMADA` a `EN_CIRUGIA`. En programadas exige que no queden piezas apartadas sin surtir («Faltan N piezas por surtir a la sala»). Registra la hora de inicio.
- **Terminar** (`cirugia.surtir`): de `EN_CIRUGIA` a `POR_CONCILIAR`. Registra la hora de fin y libera las piezas que quedaron apartadas sin entrar a sala.

### FR-CIR-10 Conciliar

- **Permiso:** `cirugia.surtir` · Solo en `POR_CONCILIAR`.
- **Entrada:** destino de cada pieza en sala (USADA, DEVUELTA o CONTAMINADA, con nota), uso de cada set o equipo (sí/no), series de equipo utilizadas.
- **Validaciones:**
  - Se indica el destino de **todas** las piezas en sala, ni una más ni una menos.
  - Una pieza contaminada lleva explicación.
  - Se indica el uso de todos los renglones que no son insumo.
  - Las series corresponden a equipos instalados en la unidad.
- **Proceso:**

| Destino | Nuevo estado de la pieza | Movimiento |
|---|---|---|
| USADA | `CONSUMIDA` | `CONSUMO` |
| CONTAMINADA | `CONTAMINADA` | `MERMA_EN_SALA` |
| DEVUELTA | `EN_DEVOLUCION` | `DEVOLUCION_DECLARADA` |

- **Resultado:** `POR_DEVOLVER` si hay devueltas; `CONCILIADA` si no.

### FR-CIR-11 Personal técnico fuera de horario

- **Solicitar** (`tecnico.solicitar`): unidad, fecha y hora con zona, motivo. Folio TEC, estado `SOLICITADA`.
- **Asignar** (`tecnico.asignar`): exige un usuario activo con perfil TECNICO. Estado `ASIGNADA`.

## 4. Cédula y facturación

### FR-CED-01 Generar cédula

- **Permiso:** `cedula.generar` · De `CONCILIADA` a `CON_CEDULA`.
- **Proceso:**
  1. Calcula los renglones cobrables:
     - Piezas `CONSUMIDA` de la solicitud, agrupadas por bien.
     - Sets y equipos marcados como usados; los que requieren autorización, solo si la tienen.
  2. Valida que haya al menos un renglón y que todos tengan precio unitario («Falta capturar el precio unitario de: …»).
  3. Busca los contratos activos de la partida vigentes en la fecha de la cirugía, primero el original y luego las extensiones.
  4. Asigna el primero cuyo disponible alcance el total. Si ninguno: «El importe de la cédula ($…) rebasa el presupuesto disponible del contrato».
  5. Crea la cédula (folio CED, estado `GENERADA`) y su detalle con el precio congelado.
- **Errores:** sin contrato vigente: «No hay contrato vigente para la partida en la fecha de la cirugía».

### FR-CED-02 Cargar cédula firmada

- **Permiso:** `cedula.generar` · De `GENERADA` a `FIRMADA`.
- **Validación:** existe un documento `CEDULA_FIRMADA` subido después de la última validación o devolución («Sube primero la cédula escaneada con firmas y sello»).

### FR-CED-03 Validar o devolver

- **Permiso:** `cedula.validar` · Desde `FIRMADA`.
- **Validaciones:** quien valida no es quien generó (403); si se devuelve, el motivo es obligatorio.
- **Resultado:** `VALIDADA` (registra quién y cuándo) o `GENERADA` con el motivo del rechazo.

### FR-CED-04 Corte mensual

- **Permiso:** `factura.gestionar` · **Alcance:** unidad.
- **Entrada:** unidad, año (≥ 2026), mes, UUID del CFDI (opcional).
- **Proceso:** toma las cédulas `VALIDADA` de la unidad cuya cirugía cae en ese mes; crea el corte (folio COR) con la suma; pasa cada cédula a `EN_CORTE`.
- **Error:** «No hay cédulas validadas en ese mes para esta unidad».
- **Consulta de cortes:** exige `cedula.ver` y `presupuesto.ver`.

### FR-CED-05 Presupuesto

Por contrato: monto máximo, ejercido (suma de cédulas no rechazadas) y disponible. Solo lo ve quien tiene `presupuesto.ver`, y solo para las partidas de sus unidades.

## 5. Abasto y almacén

### FR-ALM-01 Crear requisición

- **Permiso:** `requisicion.crear` · **Alcance:** unidad.
- **Validaciones:**
  - Al menos un renglón.
  - Cada renglón es un insumo activo de la partida.
  - Lo pedido más lo acumulado no rebasa el máximo del contrato del renglón («quedan N de M autorizados en el contrato»).
- **Acumulado del contrato:** cantidades autorizadas (o solicitadas si aún no se resuelven) de requisiciones no rechazadas, más lo recibido por entrada directa.
- **Resultado:** folio REQ, estado `ENVIADA`.

### FR-ALM-02 Autorizar o rechazar requisición

- **Permiso:** `requisicion.autorizar`.
- **Validaciones:** quien resuelve no es quien pidió (403); motivo obligatorio para rechazar; la cantidad autorizada por renglón va de 0 a lo solicitado.
- **Resultado:** `AUTORIZADA` con cantidades (por omisión, lo solicitado) o `RECHAZADA`.

### FR-ALM-03 Registrar compra

- **Permiso:** `compra.gestionar` · De `AUTORIZADA` a `COMPRADA`.
- **Entrada:** proveedor, lotes (bien, cantidad, lote, marca, modelo, registro sanitario, caducidad, costo unitario).
- **Validación:** solo bienes autorizados y, sumando lotes, sin rebasar lo autorizado.
- **Resultado:** compra con folio OC en `POR_RECIBIR`.

### FR-ALM-04 Recibir compra

- **Permiso:** `almacen.recibir`.
- **Validaciones:**
  - La compra está `POR_RECIBIR`.
  - Quien recibe no es quien compró (403).
  - Se cuentan todos los lotes; lo recibido va de 0 a lo comprado.
  - Si hay diferencia, se explica.
  - Si la caducidad es menor a 365 días, se justifica.
- **Proceso:** por cada lote crea una pieza por unidad recibida (FR-ALM-06) con movimiento `ENTRADA`.
- **Resultado:** compra `RECIBIDA`, requisición `RECIBIDA`, número de piezas.

### FR-ALM-05 Entrada directa

- **Permiso:** `almacen.recibir` · **Alcance:** unidad.
- **Entrada:** unidad, insumo, cantidad (1–1000), lote, caducidad, marca, modelo, registro sanitario, proveedor, documento (factura o remisión), motivo.
- **Validaciones:**
  - Insumo activo de la partida.
  - No rebasa el máximo del contrato.
  - No está caducado.
  - Caducidad menor a 12 meses solo con motivo.
  - Si el lote ya existe para ese insumo, debe tener la misma caducidad («El lote … ya está registrado con caducidad …. Revisa el empaque»).
- **Resultado:** registro de entrada (folio ENT), lote y piezas. Devuelve el primer y el último código.

### FR-ALM-06 Crear piezas

- Código `<clave del bien>-<consecutivo de 6 dígitos>`. El consecutivo es por bien, nunca se repite ni se reutiliza.
- EPC de 96 bits (24 hexadecimales) aleatorio y único.
- Estado inicial `DISPONIBLE`, con la caducidad del lote.

### FR-ALM-07 Etiquetas

- **PDF con QR** de las piezas de una compra o entrada (formato del Anexo 1.8).
- **ZPL II** para impresora RFID: imprime la etiqueta y graba el EPC; resolución de 203 ppp, o 300 ppp con `?ppp=300`.

### FR-ALM-08 Existencias y parámetros

- **Existencias** (`almacen.ver` o `cirugia.solicitar`): por insumo y unidad, cuenta disponibles no caducadas, reservadas, en sala, en devolución y consumidas, con la caducidad más próxima, el mínimo, el máximo y la reserva de urgencia.
- **Parámetros** (`almacen.parametros`): mínimo, máximo (≥ mínimo) y reserva de urgencia por unidad e insumo.

### FR-ALM-09 Confirmar devoluciones de sala

- **Permiso:** `almacen.devolucion` · **Alcance:** unidad.
- **Entrada:** códigos escaneados.
- **Validaciones:** cada pieza está `EN_DEVOLUCION`; quien confirma no es quien declaró la devolución (403).
- **Resultado:** pieza `DISPONIBLE` (movimiento `DEVOLUCION_CONFIRMADA`). Cuando una solicitud ya no tiene piezas por devolver, pasa automáticamente a `CONCILIADA`.

### FR-ALM-10 Traslados

- **Enviar** (`almacen.trasladar`): origen y destino distintos, ambos en el alcance y de la misma partida; al menos una pieza; todas `DISPONIBLE` en el origen. Piezas a `EN_TRASLADO`; folio TRA.
- **Recibir** (`almacen.recibir` o `cirugia.surtir`, alcance del destino): el traslado está `EN_TRASLADO`; quien recibe no es quien envió. Las piezas cambian de unidad y quedan `DISPONIBLE` (movimiento `ENTRADA_TRASLADO`).

### FR-ALM-11 Baja

- **Permiso:** `almacen.trasladar`. Solo piezas `DISPONIBLE`; motivo obligatorio. Estado `BAJA`.

### FR-ALM-12 Trazabilidad

- **Permiso:** `almacen.ver` · **Alcance:** unidad de la pieza.
- Por código QR o EPC, devuelve la pieza (bien, lote, marca, modelo, registro sanitario, caducidad, unidad, estado), su origen (compra o entrada, proveedor, documento, requisición) y su kardex completo.
- Si la persona tiene `cirugia.ver`, agrega la cirugía ligada (folio), el nombre del paciente y su expediente.
- **Bitácora:** «Consultó trazabilidad».

## 6. RFID

### FR-RFID-01 Alta de lector

- **Permiso:** `usuario.gestionar`. Unidad y nombre. Genera una llave aleatoria que se muestra una sola vez; se guarda su huella. Se puede activar o desactivar.
- **Bitácora:** «Registró lector RFID».

### FR-RFID-02 Recibir lecturas

- **Autenticación:** cabecera `X-Llave` de un lector activo; si no, 401 «Lector no autorizado». No usa sesión de persona.
- **Entrada:** hasta 2000 EPC de 24 hexadecimales. Lista vacía = latido.
- **Proceso:** actualiza la última lectura del lector; por cada EPC único guarda o actualiza `(lector, epc)` con primera y última hora y número de veces; borra lecturas de ese lector con más de 7 días.
- **Regla:** una lectura nunca cambia el estado de una pieza.

### FR-RFID-03 Vista en vivo

- **Permiso:** `almacen.ver` · **Alcance:** unidad.
- **Entrada:** unidad, ventana de 5 a 600 s (60 por omisión), antena opcional.
- **Resultado:** antenas de la unidad con su estado (en línea si leyó en los últimos 2 min), piezas leídas en la ventana (con antena y hora) y número de EPC desconocidos. De una pieza de otra unidad fuera del alcance no se muestra la cirugía.

### FR-RFID-04 Conteo de inventario

- **Permiso para abrir, marcar, cerrar o cancelar:** `inventario.revisar` o `almacen.devolucion` · **Consulta:** `almacen.ver`.
- **Abrir:** unidad y antena opcional (debe ser de la unidad y estar activa). Solo un conteo abierto por unidad. Folio CON.
- **Marcar con QR:** agrega piezas que la antena no alcanza a leer.
- **Comparar:** lo leído desde que empezó el conteo, más lo marcado, contra las piezas `DISPONIBLE` y `RESERVADA` de la unidad:

| Resultado | Significado |
|---|---|
| ENCONTRADA | Debía estar y se leyó |
| FALTANTE | Debía estar y no se leyó |
| FUERA_DE_LUGAR | Se leyó, pero pertenece a otra unidad o está en otro estado |
| DESCONOCIDA | EPC que no existe en el sistema |

- **Cerrar:**
  - Si no se encontró ninguna pieza y hay faltantes: «No se ha leído ninguna pieza del almacén. Revisa la antena o cancela el conteo».
  - Si hay faltantes o piezas fuera de lugar, la nota es obligatoria.
  - Guarda el resultado y el estado de cada pieza al momento del cierre.
  - Con faltantes, crea una incidencia automática.
- **Consulta de un conteo cerrado:** muestra el estado que tenía cada pieza al cerrar, no el actual. Resumen por insumo: esperadas, encontradas y vigentes.

## 7. Equipo médico y mesa de ayuda

### FR-EQ-01 Actualizar equipo

- **Permiso:** `equipo.gestionar` · **Alcance:** unidad del equipo.
- **Validación para pasar a `OPERATIVO`:** tiene marca, modelo, serie, año de fabricación y fecha de instalación; el año no es anterior a hace 5 años («El Anexo Técnico no admite equipos con más de 5 años de antigüedad»).
- **Bitácora:** «Actualizó equipo», con la lista de campos cambiados.

### FR-EQ-02 Mantenimiento preventivo

- **Programar** (`equipo.gestionar`): de 1 a 24 fechas.
- **Cerrar:** exige un documento `ORDEN_SERVICIO` subido al mantenimiento («Sube la orden de servicio firmada antes de cerrarlo»); no se cierra dos veces.

### FR-EQ-03 Levantar reporte

- **Permiso:** `ticket.crear` · **Alcance:** unidad.
- **Entrada:** tipo (EQUIPO, SISTEMA o INSUMO), equipo o insumo según el tipo, descripción.
- **Proceso:**
  - **EQUIPO:** exige un equipo de la misma unidad; lo pasa a `FUERA_DE_SERVICIO`; cuenta los reportes del equipo en los últimos 30 días.
  - **INSUMO:** exige un insumo activo de la partida.
  - Folio CAT; límite de atención = ahora + 12 h.
- **Resultado:** folio, límite, fallas en 30 días y `debe_sustituirse` si son 3 o más.

### FR-EQ-04 Atender y cerrar reporte

- **Permiso:** `ticket.atender`.
- **Tomar:** de `ABIERTO` a `EN_ATENCION`; registra quién atiende; el equipo pasa a `EN_MANTENIMIENTO`.
- **Cerrar:** solución obligatoria; `CERRADO`; el equipo vuelve a `OPERATIVO` y queda un mantenimiento `CORRECTIVO` realizado, ligado al reporte.

## 8. Supervisión semanal

### FR-SEM-01 Capturar revisión

- **Permiso:** `inventario.revisar` · **Alcance:** unidad.
- **Validación:** se cuentan todos los insumos del catálogo de la unidad, ni más ni menos.
- **Proceso:** compara lo contado con lo que dice el sistema (disponibles + reservadas) y con el mínimo; la revisión es suficiente si todo conteo ≥ mínimo. Semana = lunes de la semana actual. Folio INV, estado `POR_VALIDAR`.

### FR-SEM-02 Validar revisión

- **Permiso:** `inventario.validar`. Solo desde `POR_VALIDAR`; la base impide que valide quien capturó.

### FR-SEM-03 Registrar incidencia

- **Permiso:** `incidencia.registrar`. Unidad, tipo y descripción; folio INC; semana actual. El sistema también las crea solo (urgencia con faltante, conteo RFID con faltantes).

## 9. Tablero, alertas y reportes

### FR-REP-01 Alertas de inicio

Se calculan según los permisos de la persona y sus unidades; las críticas van primero.

| Permiso | Alerta | Nivel |
|---|---|---|
| `almacen.ver` | Insumo bajo mínimo (hasta 12) | Crítico si disponible ≤ mitad del mínimo; si no, aviso |
| `almacen.ver` | Piezas que caducan en ≤ 30 días (hasta 8) | Aviso |
| `cirugia.ver` | Solicitudes sin existencias (hasta 8) | Crítico |
| `almacen.devolucion` | Piezas por confirmar en almacén | Aviso |
| `equipo.ver` | Equipo con ≥ 3 fallas en 30 días | Crítico |
| `equipo.ver` | Mantenimiento programado en ≤ 7 días | Aviso |
| `ticket.atender` | Reportes abiertos (hasta 6) | Crítico si venció el plazo |
| `presupuesto.ver` | Contrato con ≥ 80 % ejercido | Crítico desde 95 % |

### FR-REP-02 Tablero

- **Permiso:** `tablero.ver`.
- **Filtros:** desde, hasta, unidad, contrato, área.
- **Resultado:**
  - Totales: realizadas, pendientes, sin existencias y urgencias.
  - Top 10 por procedimiento y por médico.
  - Por unidad y por área.
  - Top 10 de insumos consumidos.
  - Tendencia mensual: procedimientos, piezas e importe.
- Se cuentan como realizadas las solicitudes en `POR_CONCILIAR`, `POR_DEVOLVER`, `CONCILIADA` o `CON_CEDULA`.
- Sin `presupuesto.ver` se quitan los importes. Con él se agregan el presupuesto y el desglose mensual por unidad y área.

### FR-REP-03 Exportar

- **Permiso:** `reporte.exportar`.
- **PDF:** el tablero filtrado.
- **Excel:** 11 hojas. «Procedimientos 4.10» tiene un renglón por bien cobrado, con los 16 datos mínimos más etiquetas RFID, marca, modelo, lote, precio, importe, cédula y contrato.
- Los textos que Excel tomaría como fórmula se neutralizan.

## 10. Expediente digital

### FR-DOC-01 Subir documento

- **Permiso:** el de edición de la entidad · **Alcance:** unidad de la entidad.
- **Validaciones:**
  - El tipo existe y está activo en el catálogo DOCUMENTO.
  - El archivo no está vacío y pesa ≤ 20 MB.
  - Es PDF, PNG, JPG o XML, comprobado por el contenido y no solo por la extensión.
- **Proceso:** guarda el archivo con nombre aleatorio y su huella SHA-256; limpia el nombre original.
- **Bitácora:** «Subió documento», con la huella.

### FR-DOC-02 Descargar documento

- Verifica que la huella del archivo coincida con la guardada; si no: 500 «El archivo no coincide con su huella original. Avisa al administrador».
- **Bitácora:** «Descargó documento».

## 11. Administración

### FR-ADM-01 Usuarios

- **Permiso:** `usuario.gestionar`.
- **Alta:** usuario (3–40 caracteres: letras, números, punto, guion o guion bajo; se guarda en minúsculas), nombre, correo, cédula profesional, perfil, alcance y contraseña temporal.
- **Alcance:** perfiles UNIDAD o PARTIDA exigen al menos una unidad o partida («Asigna al menos una unidad o partida a este perfil»).
- **Cambios:** nombre, perfil, alcance, activo, desbloquear, quitar el código de verificación, nueva contraseña temporal.

### FR-ADM-02 Permisos de perfil

- **Permiso:** `usuario.gestionar`. Reemplaza los permisos de un perfil y si exige código de verificación.
- **Validación:** el perfil propio no puede perder `usuario.gestionar` («Tu propio perfil debe conservar la gestión de usuarios»).

### FR-ADM-03 Catálogos

- **Permiso:** `catalogo.editar`.
  - **Bienes:** nombre, precio unitario, máximo del contrato, activo.
  - **Procedimientos:** partida, clave, nombre, área, activo, estimado anual por unidad.
  - **Paquete del procedimiento:** lista de bienes y cantidades.
  - **Listas:** catálogos nuevos y sus valores.

### FR-ADM-04 Contratos

- **Permiso:** `contrato.editar`. Número único, partida, contrato de origen (para extensiones y convenios), fechas (fin ≥ inicio), monto mínimo y máximo (> 0), activo.

### FR-ADM-05 Bitácora

- **Permiso:** `bitacora.ver`. Consulta de acciones con fecha, persona, acción, entidad, folio, unidad, detalle e IP. Nadie puede modificar ni borrar registros.

## 12. Matriz de trazabilidad PRD → FRD

| PRD | FRD |
|---|---|
| ACC-01 a ACC-07 | FR-ACC-01 a FR-ACC-05, FR-ADM-01, FR-ADM-05 |
| CIR-01 a CIR-10 | FR-CIR-01 a FR-CIR-11, FR-DOC-01 |
| CED-01 a CED-04 | FR-CED-01 a FR-CED-05 |
| ALM-01 a ALM-11 | FR-ALM-01 a FR-ALM-12 |
| RFID-01 a RFID-05 | FR-RFID-01 a FR-RFID-04 |
| EQ-01 a EQ-07 | FR-EQ-01 a FR-EQ-04, FR-ALM-07 |
| SEM-01 a SEM-03 | FR-SEM-01 a FR-SEM-03 |
| REP-01 a REP-05 | FR-REP-01 a FR-REP-03, FR-CED-05 |
| ADM-01 a ADM-05 | FR-ADM-01 a FR-ADM-05 |
