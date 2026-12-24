# SDD · SGA Neurocirugía

**Documento de diseño de software**
Versión del sistema: 1.0 · Fecha: 24/12/2026
Documentos relacionados: [PRD](PRD.md) · [FRD](FRD.md) (comportamiento) · [TSD](TSD.md) (stack, API, despliegue)
Estado del documento: describe el diseño del código tal como está en esta carpeta

---

## 1. Propósito y alcance

Este documento explica **cómo está diseñado** el SGA: la arquitectura, los componentes y sus responsabilidades, el modelo de datos, las máquinas de estado, los flujos entre componentes, el diseño de seguridad y la estrategia de pruebas.

Las versiones, la lista de rutas, la configuración y el despliegue están en el [TSD](TSD.md). El comportamiento detallado de cada función está en el [FRD](FRD.md).

Los diagramas usan Mermaid; se ven en GitHub, GitLab y en la vista previa de Markdown de VS Code con la extensión de Mermaid.

## 2. Principios de diseño

| Principio | Cómo se aplica |
|---|---|
| La base de datos es la última línea de defensa | Los invariantes críticos (unicidad de piezas, segregación de funciones, inmutabilidad de bitácora y kardex) son restricciones y triggers, no solo código |
| Una petición, una transacción | Ninguna operación queda a medias; las reglas se validan dentro de la misma transacción que escribe |
| El estado se cambia en un solo lugar | Las transiciones pasan por `Servicio.transicion`, que valida contra la tabla `flujo`, exige el permiso y audita |
| Unidad de inventario = pieza física | Toda la trazabilidad, el PEPS y el RFID trabajan sobre filas de `pieza`; los paquetes son solo sugerencias |
| Las máquinas informan, las personas deciden | Una lectura RFID nunca cambia un estado; una persona revisa y confirma |
| Permiso + alcance en cada servicio | La interfaz oculta lo que no se puede usar, pero la autorización real está en el servidor |
| Poco código, sin capas innecesarias | Sin ORM, sin repositorios ni DTO intermedios: SQL explícito en el servicio que lo usa |
| Mensajes para personas | `ErrorNegocio` lleva el texto final en español que ve el usuario |

## 3. Arquitectura

### 3.1 Vista de contexto

```mermaid
flowchart LR
  subgraph Hospital
    P[Personal del proveedor<br/>y del organismo] -->|navegador| W
    A[Antena RFID UHF] --> B[puente_rfid.py<br/>PC del almacén]
    B -->|ZPL :9100| I[Impresora RFID]
  end
  B -->|HTTPS + X-Llave| W
  subgraph Nube["Servidor en la nube (Docker Compose)"]
    W[web · nginx] -->|/api| API[api · FastAPI]
    API --> DB[(bd · PostgreSQL 16)]
    API --> F[(volumen archivos)]
  end
  API -.->|PDF, Excel, ZPL| P
```

### 3.2 Vista de componentes del backend

```mermaid
flowchart TB
  main[main.py<br/>middleware anti-CSRF, errores, salud] --> rutas[rutas/api.py<br/>96 rutas]
  rutas --> modelos[rutas/modelos.py<br/>Pydantic, extra=forbid]
  rutas --> seg[seguridad.py<br/>sesión, Actor, TOTP]
  rutas --> Ctx[Ctx<br/>BD + Actor + servicios]
  Ctx --> S[servicios]
  subgraph S[servicios]
    base[Servicio<br/>transicion, auditar]
    alm[ServicioAlmacen]
    cir[ServicioCirugia]
    eq[ServicioEquipos]
    rf[ServicioRfid]
    doc[ServicioDocumentos]
    con[ServicioConsultas]
    base --> alm --> cir --> eq --> rf
    cir --> doc
    base --> con
  end
  S --> bd[bd.py<br/>pool, BD, ErrorNegocio]
  seg --> bd
```

Los servicios se heredan en cadena porque las operaciones cruzan dominios: una cirugía aparta y mueve piezas (almacén), un conteo RFID crea incidencias (cirugía), un ticket de equipo usa reglas de equipos. La herencia evita inyectar servicios entre sí y mantiene todo en la misma conexión y transacción.

### 3.3 Responsabilidades

| Componente | Responsabilidad | No hace |
|---|---|---|
| `main.py` | Arranque, pool, middleware (`x-sga`, cabeceras), traducción de excepciones a JSON | Reglas de negocio |
| `rutas/api.py` | Validar la forma de la entrada, resolver dependencias, llamar al servicio, armar descargas | Reglas complejas (algunas consultas simples y la administración viven aquí) |
| `rutas/modelos.py` | Tipos, longitudes, patrones (CURP, EPC, usuario), rechazo de campos extra | Reglas que dependen de la base |
| `seguridad.py` | Hash de contraseñas, sesión, TOTP, construir el `Actor` con permisos y unidades, auditar | Decidir qué permiso pide cada acción |
| `servicios/base.py` | Transiciones de estado guiadas por `flujo` | — |
| `servicios/almacen.py` | Requisición, compra, recepción, piezas, PEPS, reservas, devoluciones, traslados, bajas | Cobro |
| `servicios/cirugia.py` | Pacientes, solicitud, apartado, acuse, surtido, conciliación, cédula, corte, incidencias | Presentación de documentos |
| `servicios/equipos.py` | Equipo, mantenimiento, mesa de ayuda, técnicos, revisión semanal | — |
| `servicios/rfid.py` | Ingesta de lecturas, vista en vivo, conteos | Cambiar estados de piezas |
| `servicios/consultas.py` | Alertas, tablero, presupuesto, detalle 4.10 | Escrituras |
| `servicios/documentos.py` | Expediente digital, PDF, etiquetas QR y ZPL, Excel | — |

### 3.4 Vista de componentes del frontend

```mermaid
flowchart TB
  Raiz -->|GET /yo| Entrar
  Raiz --> CambiarClave
  Raiz --> Activar[Activar código]
  Raiz --> App
  App --> MENU[MENU filtrado por permisos]
  App --> Contexto[Contexto: yo, catálogos, unidad, avisar, puede]
  App --> Paginas
  subgraph Paginas[paginas/]
    Tablero[Inicio · Reportes]
    Cirugias[Cirugias · NuevaCirugia · Cirugia · Cedulas]
    Abasto[Requisiciones · Almacen · Devoluciones · Traslados · Trazabilidad]
    Rfid
    Equipos[Equipos · MesaAyuda · Tecnicos · Semanal]
    Admin[Usuarios · Catálogos · Bitácora]
  end
  Paginas --> piezas[piezas.tsx: Escaner, Buscador, Documentos, Dialogo, useAccion, useSondeo]
  Paginas --> api[api.ts: api, useDatos, formatos]
```

| Decisión | Detalle |
|---|---|
| Enrutado por `location.hash` | Sin biblioteca de rutas; `#/cirugias/123` → página y argumento |
| Estado global mínimo | Un contexto con la persona, los catálogos, la unidad elegida y avisos; cada página carga sus datos con `useDatos(ruta)` |
| Cliente único `api()` | Agrega `x-sga`, `x-activa` y `Content-Type`; convierte errores en `ErrorApi`; un 401 dispara el evento `sga:salir` |
| Actividad compartida entre pestañas | La última interacción se guarda en `localStorage` |
| Sondeo | `useSondeo` recarga cada 1,5 s solo si la pestaña está visible (vista en vivo y conteos RFID) |
| Escaneo | `Escaner` lee QR con la cámara (jsQR) o recibe la escritura de un lector tipo teclado |
| Versión navegable | `vite.navegable.config.ts` empaqueta la misma interfaz con `navegable.ts`, que simula la API con datos grabados, en un solo HTML sin servidor («Sistema navegable.html») |

## 4. Modelo de datos

### 4.1 Diagrama entidad-relación (núcleo)

```mermaid
erDiagram
  PARTIDA ||--o{ UNIDAD : tiene
  PARTIDA ||--o{ CONTRATO : tiene
  CONTRATO ||--o{ CONTRATO : "extensión de"
  PARTIDA ||--o{ BIEN : licita
  PARTIDA ||--o{ PROCEDIMIENTO : licita
  PROCEDIMIENTO ||--o{ PAQUETE_BIEN : sugiere
  BIEN ||--o{ PAQUETE_BIEN : ""
  UNIDAD ||--o{ STOCK_PARAMETRO : ""
  UNIDAD ||--o{ REQUISICION : pide
  REQUISICION ||--o{ REQUISICION_DETALLE : ""
  REQUISICION ||--o| COMPRA : "se compra en"
  COMPRA ||--o{ LOTE : contiene
  LOTE ||--o{ PIEZA : "se etiqueta en"
  BIEN ||--o{ PIEZA : ""
  UNIDAD ||--o{ PIEZA : "está en"
  PIEZA ||--o{ MOVIMIENTO : kardex
  UNIDAD ||--o{ PACIENTE : ""
  PACIENTE ||--o{ SOLICITUD : ""
  PROCEDIMIENTO ||--o{ SOLICITUD : ""
  SOLICITUD ||--o{ SOLICITUD_BIEN : pide
  SOLICITUD ||--o{ PIEZA : "aparta/consume"
  SOLICITUD ||--o| CEDULA : cobra
  CEDULA ||--o{ CEDULA_DETALLE : ""
  CONTRATO ||--o{ CEDULA : "se carga a"
  CORTE ||--o{ CEDULA : agrupa
  UNIDAD ||--o{ EQUIPO : ""
  EQUIPO ||--o{ MANTENIMIENTO : ""
  EQUIPO ||--o{ TICKET : ""
  UNIDAD ||--o{ LECTOR : ""
  LECTOR ||--o{ LECTURA_RFID : ""
  UNIDAD ||--o{ CONTEO_RFID : ""
```

Tablas de soporte no dibujadas: `usuario`, `perfil`, `permiso`, `perfil_permiso`, `usuario_alcance`, `sesion`, `acceso_fallido`, `flujo`, `folio`, `catalogo`, `catalogo_valor`, `traslado`, `traslado_pieza`, `solicitud_equipo`, `solicitud_tecnico`, `incidencia`, `revision_inventario`, `revision_detalle`, `conteo_rfid_pieza`, `documento`, `bitacora`.

### 4.2 Decisiones del modelo

| Decisión | Motivo |
|---|---|
| `bien` agrupa insumos, sets y equipos a llamado | Son los renglones cobrables del formato económico; el tipo decide si se cuenta por pieza o por uso |
| `pieza` con `codigo` y `epc` únicos | Un mismo registro se encuentra por QR o por RFID |
| `bien.consecutivo` | Contador por insumo; el `UPDATE … RETURNING` bloquea el renglón y garantiza que no haya números repetidos |
| Entrada directa como `compra` sin requisición | Reutiliza `lote` y `pieza`; la restricción `compra_origen` distingue los dos casos |
| `cedula_detalle` con precio copiado | El precio del catálogo puede cambiar; la cédula conserva el del momento en que se generó |
| `v_presupuesto` como vista | El disponible siempre es la suma actual de cédulas no rechazadas; no hay saldo que desincronizar |
| `lectura_rfid` agregada por `(lector, epc)` | La antena lee la misma etiqueta muchas veces por segundo; una fila por par evita millones de registros |
| `conteo_rfid_pieza` guarda el estado al cerrar | El resultado histórico de un conteo no cambia aunque la pieza se mueva después |
| `documento` genérico por `(entidad, entidad_id)` | Un solo expediente digital para cirugías, cédulas, equipos y mantenimientos |
| Alcance por fila (`usuario_alcance`) | Una persona puede tener varias unidades o una partida completa; los perfiles globales no necesitan filas |

### 4.3 Índices pensados para las consultas

| Índice | Consulta que atiende |
|---|---|
| `pieza_peps (unidad_id, bien_id, caducidad, entrada_en) WHERE estado='DISPONIBLE'` | Apartado PEPS y existencias |
| `pieza_solicitud (solicitud_id)` | Piezas de una cirugía |
| `movimiento_pieza (pieza_id, id)` | Kardex |
| `solicitud_agenda (unidad_id, fecha_cirugia)` | Lista de cirugías y tablero |
| `lectura_reciente (lector_id, ultima DESC)` | Vista en vivo |
| `bitacora_fecha (creado_en DESC)` | Consulta de bitácora |
| `documento_entidad (entidad, entidad_id)` | Expediente |
| `conteo_rfid_abierto (unidad_id) WHERE estado='ABIERTO'` | Un conteo abierto por unidad (unicidad) |

## 5. Máquinas de estado

Las transiciones de solicitud, requisición, cédula y ticket están en la tabla `flujo` (fuente: `roles_permisos.json`). Las de pieza, equipo, compra y traslado están en el código de los servicios.

### 5.1 Solicitud de cirugía

```mermaid
stateDiagram-v2
  [*] --> SIN_STOCK : solicitar
  SIN_STOCK --> POR_ACUSAR : apartar (cirugia.solicitar)
  SIN_STOCK --> CANCELADA
  POR_ACUSAR --> PROGRAMADA : acuse (cirugia.acusar)
  POR_ACUSAR --> CANCELADA
  PROGRAMADA --> EN_CIRUGIA : iniciar (cirugia.surtir)
  PROGRAMADA --> CANCELADA
  EN_CIRUGIA --> POR_CONCILIAR : terminar
  POR_CONCILIAR --> POR_DEVOLVER : conciliar con devoluciones
  POR_CONCILIAR --> CONCILIADA : conciliar sin devoluciones
  POR_DEVOLVER --> CONCILIADA : confirmar devoluciones (almacen.devolucion)
  CONCILIADA --> CON_CEDULA : generar cédula (cedula.generar)
  CANCELADA --> [*]
  CON_CEDULA --> [*]
```

### 5.2 Pieza

```mermaid
stateDiagram-v2
  [*] --> DISPONIBLE : ENTRADA
  DISPONIBLE --> RESERVADA : RESERVA
  RESERVADA --> DISPONIBLE : LIBERACION
  RESERVADA --> EN_SALA : SALIDA_A_SALA
  DISPONIBLE --> EN_SALA : SALIDA_A_SALA (sustitución / extra)
  EN_SALA --> CONSUMIDA : CONSUMO
  EN_SALA --> CONTAMINADA : MERMA_EN_SALA
  EN_SALA --> EN_DEVOLUCION : DEVOLUCION_DECLARADA
  EN_DEVOLUCION --> DISPONIBLE : DEVOLUCION_CONFIRMADA
  DISPONIBLE --> EN_TRASLADO : SALIDA_TRASLADO
  EN_TRASLADO --> DISPONIBLE : ENTRADA_TRASLADO
  DISPONIBLE --> BAJA : BAJA
  CONSUMIDA --> [*]
  CONTAMINADA --> [*]
  BAJA --> [*]
```

Cada flecha agrega un registro a `movimiento` con el tipo indicado, la persona, la unidad y la referencia (folio).

### 5.3 Requisición, cédula, ticket y equipo

```mermaid
stateDiagram-v2
  state Requisicion {
    [*] --> ENVIADA
    ENVIADA --> AUTORIZADA
    ENVIADA --> RECHAZADA
    AUTORIZADA --> COMPRADA
    COMPRADA --> RECIBIDA
  }
  state Cedula {
    [*] --> GENERADA
    GENERADA --> FIRMADA : sube escaneo
    FIRMADA --> VALIDADA
    FIRMADA --> GENERADA : devolver para corregir
    VALIDADA --> EN_CORTE
  }
  state Ticket {
    [*] --> ABIERTO
    ABIERTO --> EN_ATENCION
    EN_ATENCION --> CERRADO
  }
  state Equipo {
    [*] --> POR_INSTALAR
    POR_INSTALAR --> OPERATIVO : datos completos, ≤ 5 años
    OPERATIVO --> FUERA_DE_SERVICIO : ticket abierto
    FUERA_DE_SERVICIO --> EN_MANTENIMIENTO : ticket en atención
    EN_MANTENIMIENTO --> OPERATIVO : ticket cerrado
    OPERATIVO --> RETIRADO
  }
```

## 6. Flujos entre componentes

### 6.1 Solicitud y apartado

```mermaid
sequenceDiagram
  actor M as Médico
  participant UI as Navegador
  participant R as rutas/api.py
  participant C as ServicioCirugia
  participant DB as PostgreSQL
  M->>UI: elige paciente, procedimiento, insumos
  UI->>R: POST /cirugias (x-sga, cookie)
  R->>R: valida modelo Solicitud
  R->>C: crear(d, bienes)
  C->>DB: valida paciente, procedimiento, partida
  C->>DB: INSERT solicitud (SIN_STOCK), folio CIR
  loop por insumo
    C->>DB: SELECT piezas DISPONIBLE ORDER BY PEPS FOR UPDATE
    C->>DB: UPDATE pieza → RESERVADA + INSERT movimiento
  end
  alt programada con faltante
    C->>DB: libera piezas (LIBERACION)
  else completo o urgencia
    C->>DB: incidencia automática si urgencia con faltante
    C->>DB: transicion → POR_ACUSAR (+ bitácora)
  end
  C-->>R: folio, estado, faltantes
  R-->>UI: 200 JSON (COMMIT)
```

### 6.2 Generación de cédula con tope de presupuesto

```mermaid
sequenceDiagram
  actor T as Técnico
  participant C as ServicioCirugia
  participant DB as PostgreSQL
  T->>C: POST /cirugias/{id}/cedula
  C->>DB: SELECT solicitud FOR UPDATE
  C->>DB: transicion CONCILIADA → CON_CEDULA
  C->>DB: renglones cobrables (consumidas + sets/equipos usados y autorizados)
  C->>DB: contratos vigentes de la partida FOR UPDATE (original primero)
  loop contratos
    C->>DB: SELECT disponible FROM v_presupuesto
  end
  alt ninguno alcanza
    C-->>T: 409 rebasa el presupuesto (ROLLBACK)
  else
    C->>DB: INSERT cedula + cedula_detalle (precio congelado)
    C-->>T: folio CED (COMMIT)
  end
```

Bloquear los contratos con `FOR UPDATE` evita que dos cédulas simultáneas consuman el mismo disponible.

### 6.3 Lectura RFID hasta la confirmación

```mermaid
sequenceDiagram
  participant A as Antena
  participant P as puente_rfid.py
  participant API as /api/rfid/lecturas
  participant DB as PostgreSQL
  participant UI as Navegador (técnico)
  A->>P: EPC (LLRP / TCP / teclado)
  P->>P: agrupa EPC únicos, conserva 5 min sin red
  loop cada 2 s
    P->>API: POST {epcs} X-Llave
    API->>DB: UPSERT lectura_rfid (lector, epc)
  end
  loop cada 1,5 s con la pestaña visible
    UI->>DB: GET /rfid/vivo (vía API)
  end
  UI->>UI: la persona revisa la lista
  UI->>API: POST /cirugias/{id}/surtir {códigos} (confirmación humana)
```

## 7. Diseño de seguridad

### 7.1 Modelo de autorización

```
Petición → cookie → sesión vigente → Actor
Actor = { permisos del perfil, unidades del alcance, organización }
Servicio: actor.exigir(permiso) + actor.exigir_unidad(unidad del registro)
```

- **Permisos:** 34, agrupados por módulo y asignados a 12 perfiles en `roles_permisos.json`. El administrador los puede cambiar desde la aplicación.
- **Alcance:**
  - `UNIDAD`: unidades asignadas.
  - `PARTIDA`: todas las unidades de las partidas asignadas.
  - `GLOBAL`: todas las unidades activas.
- **Se recalcula en cada petición:** un cambio de perfil o de alcance aplica de inmediato, sin cerrar la sesión.
- **Datos sensibles:** importes y precios solo con `presupuesto.ver`; paciente en la trazabilidad solo con `cirugia.ver`; la cirugía de una pieza de otra unidad no se muestra en la vista RFID.

### 7.2 Segregación de funciones

| Par | Dónde se impide |
|---|---|
| Solicita / autoriza requisición | Servicio + `CHECK (autorizo <> solicito)` |
| Compra / recibe | Servicio + `CHECK (recibio <> compro)` |
| Declara / confirma devolución | Servicio (consulta el movimiento `DEVOLUCION_DECLARADA`) |
| Envía / recibe traslado | Servicio |
| Genera / valida cédula | Servicio + `CHECK (valido <> genero)` |
| Captura / valida revisión semanal | `CHECK (valido <> reviso)` |
| Administrador del sistema / operación | El perfil no tiene permisos de cirugía ni de inventario |

### 7.3 Amenazas consideradas

| Amenaza | Control de diseño |
|---|---|
| Robo de sesión desde otro sitio (CSRF) | Cookie SameSite=Strict + cabecera `x-sga` obligatoria en escrituras |
| Robo de cookie | HttpOnly, Secure, ruta `/api`; en la base solo el hash del token |
| Fuerza bruta | Bloqueo por cuenta, freno por IP, límite en nginx, hash señuelo |
| Reutilización de un código TOTP | Se guarda el último paso aceptado |
| Escalada horizontal (ver otra unidad) | `exigir_unidad` en cada servicio que toca un registro con unidad |
| Manipulación de evidencia | Bitácora y kardex inmutables por trigger; documentos con SHA-256 verificado al descargar |
| Subida de archivos maliciosos | Lista blanca de tipos comprobada por contenido; nombre aleatorio en disco; límite de 20 MB |
| Inyección SQL | Parámetros en todas las consultas; los nombres de columna dinámicos vienen de listas fijas del código |
| Inyección de fórmulas en Excel | Neutralización de textos que empiezan como fórmula |
| Lector RFID falso | Llave por lector, revocable; la lectura no cambia estados |

## 8. Manejo de errores y concurrencia

- **Errores de negocio:** `ErrorNegocio(mensaje, código)` se lanza desde cualquier capa; el manejador global lo convierte a JSON y la transacción se revierte.
- **Integridad:** si una restricción de la base falla (por ejemplo, una condición de carrera que el código no previó), PostgreSQL rechaza la escritura y se responde 409 genérico.
- **Bloqueos:** las filas con estado se leen con `FOR UPDATE`. La reserva bloquea las piezas candidatas en orden PEPS; dos cirugías simultáneas no pueden apartar la misma pieza.
- **Folios y consecutivos:** se obtienen con operaciones atómicas en la base (`INSERT … ON CONFLICT … RETURNING`, `UPDATE … RETURNING`).
- **Excepción a «todo o nada»:** los intentos de acceso fallidos se confirman antes de responder error, para que el bloqueo funcione.

## 9. Estrategia de pruebas

### 9.1 Estado actual

| Nivel | Qué hay | Cómo corre |
|---|---|---|
| Integración del backend | 22 pruebas que recorren la API completa con `httpx` contra una base PostgreSQL real, creada y borrada en cada corrida | `pytest` con `SGA_PRUEBAS_ADMIN` |
| Vector de referencia | Vector oficial del RFC 6238 para el TOTP | `test_seguridad.py` |
| Tipos del frontend | `tsc --noEmit` en cada build | `npm run build` |
| Recorrido manual | Guion de 5 minutos del README y manual por rol | Demostración |

Las pruebas de integración se prefirieron a las unitarias porque la mayoría de las reglas viven en la combinación de código, SQL y restricciones. Probar contra PostgreSQL real verifica también bloqueos, triggers y `CHECK`.

### 9.2 Cobertura por área

| Área | Pruebas |
|---|---|
| Cirugía de punta a punta (solicitud → corte) | `test_flujo_completo` |
| Apartado | `test_programada_sin_stock_no_aparta`, `test_urgencia_sigue_y_deja_incidencia`, `test_reserva_de_urgencia` |
| Cobro | `test_presupuesto_no_se_rebasa` |
| Catálogo y máximos | `test_catalogo_y_maximos`, `test_por_pedir` |
| Autorización | `test_alcance_y_perfiles` |
| Almacén | `test_traslado`, `test_entrada_directa` |
| Equipo y soporte | `test_equipos_y_mesa_de_ayuda`, `test_reporte_insumo` |
| Supervisión | `test_revision_semanal` |
| RFID y QR | `test_rfid`, `test_qr_estandar` |
| Seguridad | `test_seguridad`, `test_vector_rfc6238`, `test_codigo_de_verificacion`, `test_codigos_malos_bloquean`, `test_perfil_que_lo_exige`, `test_inactividad`, `test_limite_por_direccion` |

### 9.3 Estrategia propuesta

| Prioridad | Acción | Motivo |
|---|---|---|
| Alta | Correr pytest y el build del frontend en integración continua en cada cambio | Hoy dependen de que alguien los ejecute |
| Alta | Prueba de humo del arranque con Docker (`iniciar.sh` + `/api/salud` + `app.demo`) | No se ha ensayado en una computadora real |
| Alta | Prueba de aceptación RFID en sitio: conteo de 200 piezas, lectura en surtido y devoluciones | Solo hay lecturas simuladas |
| Media | Recorridos de interfaz con Playwright: entrar, solicitar, surtir, conciliar, generar y validar la cédula | No hay pruebas de interfaz |
| Media | Pruebas de concurrencia: dos cirugías que apartan el mismo insumo; dos cédulas contra el mismo disponible | Verificar los bloqueos bajo carga |
| Media | Prueba de restauración de respaldo programada | Un respaldo no probado no es un respaldo |
| Baja | Prueba de carga con el volumen anual estimado (≈ 4 700 cirugías, decenas de miles de piezas) en tablero y Excel | Detectar consultas lentas antes de que crezcan los datos |
| Baja | Medir la cobertura de pytest | Encontrar ramas de error sin probar |

### 9.4 Criterios de salida para una versión

1. pytest en verde contra una base limpia.
2. Build del frontend sin errores de tipos.
3. Scripts de `base_datos/actualizaciones/` probados sobre una copia de producción.
4. Recorrido de 5 minutos del README completado en el entorno de destino.

## 10. Extensibilidad

| Cambio | Dónde se hace |
|---|---|
| Nuevo permiso o perfil | `roles_permisos.json` → `generar_semillas.py` → actualización SQL |
| Nueva transición de estado | Fila en `flujo`; si requiere lógica, un método de servicio que llame a `transicion` |
| Nuevo catálogo simple | Desde la aplicación (Listas), sin código |
| Nuevo tipo de documento | Valor del catálogo `DOCUMENTO` |
| Nueva partida o unidad | Catálogos; el alcance y los reportes la incluyen solos |
| Nueva especialidad (otra licitación) | Nuevas partidas, bienes, procedimientos y paquetes; los flujos son independientes de la especialidad |
| Nuevo reporte | Consulta en `ServicioConsultas` y hoja en `hoja_excel` |
