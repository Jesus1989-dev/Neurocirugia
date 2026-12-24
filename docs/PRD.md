# PRD · SGA Neurocirugía

**Documento de requisitos de producto**
Producto: Software de gestión administrativa (SGA) del Servicio Médico Integral de Neurocirugía
Licitación: LA-56-AYO-056AYO954-N-258-2026 · Anexo 1.3
Proveedor: Zagapharm · Versión del producto: 1.0 · Fecha: 24/12/2026
Estado del documento: borrador para revisión

---

## 1. Resumen

Zagapharm presta el servicio integral de neurocirugía a 21 hospitales públicos en cinco partidas estatales (Estado de México, Ciudad de México, Veracruz, Oaxaca y San Luis Potosí). El servicio incluye insumos, sets de instrumental, equipo médico en comodato y personal técnico. El organismo paga por procedimiento realizado, con cargo a un contrato con monto máximo.

El SGA es el portal web con el que ambas partes operan y comprueban ese servicio: quién pidió cada cirugía, qué piezas entraron a sala, cuáles se usaron en qué paciente, cuánto cuesta y cuánto presupuesto queda. Sustituye el control en papel y en hojas sueltas por un registro único, trazable pieza por pieza y auditable.

El Anexo 1.3 de la licitación es la ficha que este producto debe cumplir. La matriz de cumplimiento numeral por numeral está en [Cumplimiento.md](Cumplimiento.md).

## 2. Problema

| Quién | Problema actual | Consecuencia |
|---|---|---|
| Organismo (supervisor, dirección, administrador del contrato) | No puede comprobar por sí mismo qué se usó en cada cirugía ni a qué precio | Pagos difíciles de validar; observaciones de auditoría |
| Zagapharm (técnicos, almacén, coordinación) | El material se controla por caja o por lote, no por pieza | Faltantes en sala, caducidades no detectadas, mermas sin explicación |
| Facturación | La cédula de cada cirugía se arma a mano y se firma en papel | Cortes mensuales lentos y con errores; cobro tardío |
| Ingeniería biomédica | Las fallas de equipo se reportan por teléfono, sin plazo visible | Riesgo de incumplir el correctivo en 12 horas y la sustitución por fallas repetidas |
| Ambos | Presupuesto del contrato sin vista en tiempo real | Riesgo de rebasar el monto máximo |

## 3. Objetivos

| # | Objetivo | Cómo se comprueba |
|---|---|---|
| O1 | Trazar cada pieza desde la entrada al almacén hasta el paciente | Cualquier código QR o EPC devuelve su historial completo (kardex) y la cirugía donde se consumió |
| O2 | Cobrar solo lo usado, con precio del contrato y sin rebasar el presupuesto | Toda cédula sale de la conciliación, congela el precio y se rechaza si no hay presupuesto disponible |
| O3 | Cumplir los numerales del Anexo 1.3 | Matriz de cumplimiento sin numerales «Listo» abiertos |
| O4 | Dar al organismo acceso propio de consulta y validación | Perfiles del organismo con acceso de solo lectura o de validación, según el rol |
| O5 | Hacer visibles los plazos del Anexo Técnico | Alertas de mínimos, caducidades, fallas de equipo, mantenimientos y presupuesto en el inicio de cada persona |

### Métricas de éxito propuestas

Las metas son una propuesta para acordar con el organismo; aún no hay línea base medida.

| Métrica | Meta propuesta |
|---|---|
| Cirugías con cédula generada dentro de las 48 h siguientes al término | ≥ 95 % |
| Cédulas validadas en el primer intento (sin devolución para corregir) | ≥ 90 % |
| Reportes de falla de equipo cerrados dentro de 12 h | 100 % |
| Diferencias en el conteo semanal de inventario sin explicación | 0 |
| Piezas consumidas sin paciente asociado | 0 |
| Disponibilidad mensual del portal | ≥ 99,5 % |

## 4. Usuarios

Doce perfiles, siete del proveedor y cinco del organismo. Cada perfil define qué puede hacer (34 permisos) y sobre qué hospitales (alcance). La fuente única de perfiles es [roles_permisos.json](../base_datos/roles_permisos.json).

| Perfil | Organización | Alcance | Trabajo principal |
|---|---|---|---|
| Técnico auxiliar | Proveedor | Su unidad | Firma el acuse, surte la sala, concilia lo usado, genera la cédula, pide insumos |
| Almacén | Proveedor | Su partida | Recibe y etiqueta piezas, traslada, confirma devoluciones, define mínimos |
| Compras | Proveedor | Global | Compra lo autorizado y captura lote, marca, registro sanitario y caducidad |
| Coordinador estatal | Proveedor | Su partida | Autoriza requisiciones, asigna técnicos, vigila la operación |
| Ingeniero biomédico | Proveedor | Su partida | Instala equipos, da mantenimiento, atiende la mesa de ayuda 24/7 |
| Facturación | Proveedor | Global | Arma el corte mensual por unidad con cédulas validadas |
| Administrador del sistema | Proveedor | Global | Usuarios, catálogos, precios y contratos. No opera cirugías ni inventario |
| Médico tratante | Organismo | Su unidad | Registra al paciente y solicita la cirugía según existencias |
| Supervisor del contrato | Organismo | Su unidad | Autoriza equipos a llamado, valida inventario semanal y cédulas |
| Dirección de la unidad | Organismo | Su unidad | Consulta la operación y firma la cédula impresa |
| Administrador del contrato | Organismo | Global | Vigila presupuesto y cumplimiento a nivel central |
| Auditor | Organismo | Global | Solo lectura: bitácora, trazabilidad, cédulas y reportes |

**Principio de segregación:** quien pide no autoriza, quien compra no recibe, quien declara una devolución no la confirma, quien envía un traslado no lo recibe y quien genera una cédula no la valida. El sistema lo impide, no solo lo recomienda.

## 5. Alcance funcional

Prioridad: **P0** imprescindible para operar y cumplir la ficha; **P1** necesario en la primera versión; **P2** deseable. Estado: **Hecho** (construido y con prueba automatizada o recorrido), **Parcial** (construido, falta validar con hardware o en campo).

### 5.1 Acceso y seguridad

| ID | Requisito | Prioridad | Numeral | Estado |
|---|---|---|---|---|
| ACC-01 | Cada persona entra con cuenta propia; contraseña temporal que debe cambiar al primer acceso (mínimo 10 caracteres, letras y números) | P0 | 2.3, 3.1 | Hecho |
| ACC-02 | Menú, pantallas y acciones según los permisos del perfil; datos limitados a las unidades del alcance | P0 | 2.3, 3.3 | Hecho |
| ACC-03 | Código de verificación de 6 cifras (TOTP) y 8 códigos de respaldo; obligatorio para el administrador del sistema y configurable por perfil | P0 | 2.3 | Hecho |
| ACC-04 | Cierre de sesión a los 15 min sin uso (aviso al minuto 14) y siempre a las 10 h | P0 | 2.3 | Hecho |
| ACC-05 | Bloqueo de la cuenta a los 5 intentos fallidos; freno a la red tras 30 fallos en 15 min | P0 | 2.3 | Hecho |
| ACC-06 | Bitácora inalterable de cada acción, con persona, folio, unidad e IP | P0 | 2.3, 4.7 | Hecho |
| ACC-07 | Sin límite de cuentas (la ficha pide al menos 10 del organismo) | P0 | 3.2 | Hecho |

### 5.2 Cirugías

| ID | Requisito | Prioridad | Numeral | Estado |
|---|---|---|---|---|
| CIR-01 | Registrar paciente por unidad (expediente único, CURP opcional validada) | P0 | 4.1 | Hecho |
| CIR-02 | Solicitar cirugía programada o de urgencia; varios procedimientos por paciente | P0 | 4.1, 4.2 | Hecho |
| CIR-03 | Proponer los insumos del paquete del procedimiento y permitir agregar o quitar renglones del catálogo licitado | P0 | 4.3 | Hecho |
| CIR-04 | Programada: apartar todo el material o nada (queda «sin existencias» y se puede reintentar). Urgencia: apartar lo que haya, seguir y generar una incidencia automática | P0 | 4.5 | Hecho |
| CIR-05 | Las programadas no consumen la reserva de urgencia de la unidad | P1 | 4.5 | Hecho |
| CIR-06 | Neuronavegador y aspirador ultrasónico requieren autorización del supervisor o del administrador del contrato antes del acuse | P0 | 4.5 | Hecho |
| CIR-07 | Surtido a sala por escaneo de QR o lectura RFID, respetando PEPS/PCPS: no se acepta una pieza si hay otra apartada que caduca antes | P0 | 4.8 | Hecho |
| CIR-08 | Conciliación obligatoria al terminar: cada pieza que entró a sala queda como usada, devuelta o contaminada (esta última con explicación); los sets y equipos a llamado se marcan como usados o no; se registran las series de equipo | P0 | 4.3, 4.8 | Hecho |
| CIR-09 | Solicitud de personal técnico fuera de horario y asignación por el coordinador | P1 | 4.13 | Hecho |
| CIR-10 | Expediente digital por cirugía: solicitud en PDF, documentos adjuntos, cédula | P0 | 4.7 | Hecho |

### 5.3 Cédula de validación y facturación

| ID | Requisito | Prioridad | Numeral | Estado |
|---|---|---|---|---|
| CED-01 | Generar la cédula desde la conciliación con los 16 datos mínimos; precio unitario congelado al generarla | P0 | 4.10 | Hecho |
| CED-02 | Asignar la cédula al contrato vigente de la partida con presupuesto suficiente; rechazarla si no lo hay | P0 | 4.4, 4.11 | Hecho |
| CED-03 | Ciclo: generada → firmada (sube el escaneo con firmas y sello) → validada o devuelta para corregir | P0 | 4.5 | Hecho |
| CED-04 | Corte mensual por unidad con las cédulas validadas y el UUID del CFDI | P0 | Anexo Técnico | Hecho |

### 5.4 Abasto y almacén

| ID | Requisito | Prioridad | Numeral | Estado |
|---|---|---|---|---|
| ALM-01 | Requisición de insumos del catálogo licitado, sin rebasar el máximo del contrato por renglón | P0 | 4.8 | Hecho |
| ALM-02 | Autorización total o parcial (con motivo si se rechaza) | P0 | 4.5 | Hecho |
| ALM-03 | Compra con lote, marca, modelo, registro sanitario, caducidad y costo | P0 | 4.8 | Hecho |
| ALM-04 | Recepción con cotejo por lote; diferencias explicadas; caducidad menor a 12 meses solo con justificación | P0 | Anexo Técnico | Hecho |
| ALM-05 | Entrada directa sin requisición (inventario inicial o mercancía con factura/remisión) | P0 | 4.8 | Hecho |
| ALM-06 | Cada pieza recibe un código consecutivo por insumo que nunca se repite (`SLP-I005-000046`), su QR y un EPC de 96 bits | P0 | 4.8, 4.9 | Hecho |
| ALM-07 | Etiquetas QR en PDF (formato del Anexo 1.8) y archivo ZPL para impresoras RFID (203 o 300 ppp) | P0 | 4.8, 4.9 | Hecho |
| ALM-08 | Existencias por unidad con mínimo, máximo y reserva de urgencia; alerta bajo mínimo y por caducar en 30 días | P0 | 4.8 | Hecho |
| ALM-09 | Confirmación por escaneo de las devoluciones de sala | P0 | 4.8 | Hecho |
| ALM-10 | Traslados entre unidades de la misma partida y bajas con motivo | P0 | 4.8 | Hecho |
| ALM-11 | Trazabilidad: historial de una pieza por QR o EPC hasta el paciente | P0 | 4.8 | Hecho |

### 5.5 RFID

| ID | Requisito | Prioridad | Numeral | Estado |
|---|---|---|---|---|
| RFID-01 | Alta de lectores por unidad con llave propia que se muestra una sola vez | P0 | 4.9 | Hecho |
| RFID-02 | Recepción de lecturas UHF EPC Gen 2 (902–928 MHz) por LLRP, TCP o lector tipo teclado mediante el puente local, con reenvío si se cae el internet (5 min) | P0 | 4.9 | Parcial: probado con lecturas simuladas |
| RFID-03 | Vista en vivo de lo que lee cada antena | P1 | 4.9 | Hecho |
| RFID-04 | La antena solo informa: las piezas cambian de estado cuando una persona revisa la lectura y la confirma | P0 | 4.9 | Hecho |
| RFID-05 | Conteo de inventario por RFID: encontradas, faltantes, fuera de lugar y desconocidas; con faltantes genera incidencia automática | P1 | 4.9 | Hecho |
| RFID-06 | Validación con la antena y la impresora que se compren | P0 | 4.9, 10 | Pendiente: depende de la compra |

### 5.6 Equipo médico y mesa de ayuda

| ID | Requisito | Prioridad | Numeral | Estado |
|---|---|---|---|---|
| EQ-01 | Inventario de equipo en comodato por unidad: marca, modelo, serie, año, registro sanitario, accesorios, ubicación | P0 | 4.12 | Hecho |
| EQ-02 | No dejar operativo un equipo sin datos completos ni con más de 5 años de antigüedad | P0 | Anexo Técnico | Hecho |
| EQ-03 | Mantenimiento preventivo programado; cierre solo con la orden de servicio firmada | P0 | 4.12 | Hecho |
| EQ-04 | Reporte de falla con plazo de 12 h; el equipo pasa a fuera de servicio y al cerrarse queda un correctivo en su bitácora | P0 | Anexo Técnico | Hecho |
| EQ-05 | Alerta de sustitución con 3 fallas en 30 días | P0 | Anexo Técnico | Hecho |
| EQ-06 | Reportes de sistema y de insumo (qué insumo del catálogo falta o falló) | P1 | 4.5 | Hecho |
| EQ-07 | Etiqueta QR de equipo y acta de entrega | P1 | 4.12 | Hecho |

### 5.7 Supervisión semanal

| ID | Requisito | Prioridad | Numeral | Estado |
|---|---|---|---|---|
| SEM-01 | Revisión de inventario semanal (jueves o viernes): conteo de todos los insumos de la unidad contra el sistema y los mínimos | P0 | Anexo Técnico | Hecho |
| SEM-02 | Validación de la revisión por el supervisor (persona distinta de quien la capturó) | P0 | Anexo Técnico | Hecho |
| SEM-03 | Registro de incidencias semanales, manuales y automáticas | P0 | Anexo Técnico | Hecho |

### 5.8 Tablero y reportes

| ID | Requisito | Prioridad | Numeral | Estado |
|---|---|---|---|---|
| REP-01 | Inicio con alertas según el perfil: mínimos, caducidades, cirugías sin existencias, devoluciones pendientes, fallas, mantenimientos, plazos de la mesa de ayuda y presupuesto ≥ 80 % | P0 | 8.3 | Hecho |
| REP-02 | Tablero por periodo, unidad, contrato y área: realizadas, pendientes, urgencias, por procedimiento, unidad, área, médico, insumos más usados y tendencia mensual | P0 | 4.4, 4.11, 8.1 | Hecho |
| REP-03 | Presupuesto por contrato y extensiones: ejercido y disponible | P0 | 4.11 | Hecho |
| REP-04 | Exportar a PDF y a Excel (11 hojas, incluida «Procedimientos 4.10») | P0 | 8.2, 8.4 | Hecho |
| REP-05 | Ocultar importes y precios a quien no tiene el permiso de presupuesto | P0 | 3.3 | Hecho |

### 5.9 Administración

| ID | Requisito | Prioridad | Numeral | Estado |
|---|---|---|---|---|
| ADM-01 | Usuarios: alta, perfil, alcance, activar o desactivar, desbloquear, restablecer contraseña y código | P0 | 3.1 | Hecho |
| ADM-02 | Editar permisos de cada perfil y si exige código de verificación | P1 | 3.3 | Hecho |
| ADM-03 | Catálogos editables: bienes (nombre, precio, máximo), procedimientos, paquetes, listas nuevas | P0 | 7.1–7.3 | Hecho |
| ADM-04 | Contratos, convenios modificatorios y extensiones con montos mínimo y máximo | P0 | 4.11 | Hecho |
| ADM-05 | Consulta de bitácora | P0 | 2.3 | Hecho |

## 6. Flujos principales

### 6.1 Cirugía

```
Médico          Supervisor        Técnico                                 Almacén        Técnico        Supervisor   Facturación
Solicita ──► (autoriza equipo) ──► Acuse ─► Surte ─► Inicia ─► Termina ─► Concilia ──┬──► Confirma ──► Genera ──► Firma ──► Valida ──► Corte
                                                                         sin devol. └──────────────► cédula     (escaneo)            mensual
```

Estados de la solicitud: `SIN_STOCK → POR_ACUSAR → PROGRAMADA → EN_CIRUGIA → POR_CONCILIAR → (POR_DEVOLVER) → CONCILIADA → CON_CEDULA`; se puede cancelar antes de iniciar.

### 6.2 Abasto

`Requisición (técnico) → autorización (coordinador) → compra (compras) → recepción y etiquetado (almacén) → existencias de la unidad`. La entrada directa salta los tres primeros pasos.

### 6.3 Pieza

`DISPONIBLE → RESERVADA → EN_SALA → CONSUMIDA | EN_DEVOLUCION → DISPONIBLE | CONTAMINADA`; además `EN_TRASLADO` y `BAJA`. Cada cambio deja un movimiento en el kardex, que no se puede modificar ni borrar.

### 6.4 Falla de equipo

`Reporte (cualquiera) → equipo fuera de servicio → biomédico toma el reporte → en mantenimiento → cierre con solución → operativo + correctivo registrado`.

## 7. Requisitos no funcionales

| ID | Requisito | Referencia |
|---|---|---|
| RNF-01 | Portal web en la nube, HTTPS forzado con certificado EV RSA 2048, TLS 1.2 o 1.3 | 2.1, 2.2 |
| RNF-02 | HTML5, TypeScript y Python; desarrollo propio, no ERP | 5.1 |
| RNF-03 | Responsivo: escritorio, tableta y teléfono (Chrome, Edge, Safari) | 5.1 |
| RNF-04 | Base de datos relacional (PostgreSQL 16) | 6.1 |
| RNF-05 | Integridad: cada petición en una sola transacción; reglas críticas también como restricciones en la base | 4.8 |
| RNF-06 | Bitácora y kardex de solo agregar | 2.3 |
| RNF-07 | Respaldo diario cifrado (AES-256) fuera del servidor | Buenas prácticas |
| RNF-08 | Zona horaria única: centro de México | Operación |
| RNF-09 | Mensajes de error en español claro, sin detalles técnicos | Usabilidad |
| RNF-10 | Datos personales de pacientes visibles solo dentro del alcance de cada perfil | 3.3 |

## 8. Fuera de alcance de esta fase

Acordado en reunión con el organismo:

- Control de esterilización (CEYE) y dictámenes técnicos.
- Formatos de capacitación (Anexo 1.6), canjes y desvíos de calidad (Anexo 1.9).
- Certificación NOM-024-SSA3 (expediente clínico electrónico).
- Integración con sistemas del hospital (expediente clínico, HIS) o con el SAT para timbrar: el corte guarda el UUID del CFDI, pero la factura se emite fuera del SGA.

## 9. Dependencias por contratar

| Dependencia | Para qué | Numeral |
|---|---|---|
| Servidor en la nube y dominio | Publicar el portal | 2.1 |
| Certificado SSL EV RSA 2048 | HTTPS de validación extendida | 2.2 |
| Antena, lectores e impresora RFID UHF; etiquetas | Lectura por lote y grabado de EPC | 4.9, 10 |
| 31 estaciones: PC, no break, escritorio, router | Operación en cada unidad | 10 |
| Licencias de sistema operativo, Office y antivirus (31) | Estaciones | 9.1 |
| Número de la mesa de ayuda (CAT) | Aparece en documentos y etiquetas | Anexo Técnico |

## 10. Riesgos y preguntas abiertas

| # | Riesgo o pregunta | Impacto | Acción propuesta |
|---|---|---|---|
| R1 | El RFID solo se ha probado con lecturas simuladas | Alto: numeral 4.9 | Prueba en sitio en cuanto llegue el hardware; criterio: 100 % de piezas leídas en un conteo de 200 |
| R2 | El arranque con Docker no se ha ejecutado aún en una computadora real (según la guía de instalación) | Medio | Ensayo completo antes de cualquier demostración |
| R3 | Precios, contratos, paquetes y mínimos reales no están capturados | Alto: sin ellos no hay cédula | Carga inicial por el administrador antes de la salida en vivo |
| R4 | Conectividad irregular en quirófanos | Medio | Validar cobertura por unidad; el puente RFID guarda 5 min, pero la web requiere conexión |
| R5 | ¿El organismo acepta la cédula firmada escaneada como evidencia, o exige firma electrónica? | Medio | Confirmar con el administrador del contrato |
| R6 | ¿Quién captura el inventario inicial de cada unidad y cuándo? | Alto | Plan de arranque por partida |

## 11. Hitos

| Hito | Estado |
|---|---|
| Sistema completo con datos de demostración | Hecho |
| Matriz de cumplimiento del Anexo 1.3 | Hecho |
| Manual de usuario por rol y guía de instalación | Hecho |
| Servidor, dominio y certificado EV | Por contratar |
| Carga de contratos, precios, paquetes, mínimos y usuarios reales | Pendiente |
| Prueba de RFID con hardware real | Pendiente |
| Salida en vivo por partida | Pendiente |
