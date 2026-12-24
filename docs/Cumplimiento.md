# Cumplimiento del Anexo 1.3, «Software de gestión administrativa»

La ficha es igual en las cinco partidas. **Listo**: construido y probado. **Contratar**: depende de una compra o servicio.

| Numeral | Requisito | Estado | Dónde |
|---|---|---|---|
| 1.1 | Control de procedimientos, insumos y presupuesto; equipos actualizados y sin virus | Listo / Contratar | Todo el sistema; antivirus y actualización de las PC |
| 2.1 | En línea, en la nube, portal web | Contratar | Empaquetado listo; faltan servidor y dominio |
| 2.2 | SSL forzado, validación extendida, RSA 2048 | Contratar | Configurado en `nginx.produccion.conf`; falta comprar el certificado EV |
| 2.3, 3.1, 3.3 | Acceso y funciones por perfil, segregación | Listo | Usuarios y perfiles: 12 perfiles, 34 permisos, código de verificación, cierre por inactividad y bloqueo por intentos |
| 3.2 | Mínimo 10 usuarios del organismo | Listo | Sin límite de cuentas |
| 4.1, 4.2 | Pacientes programados y de urgencia, varios procedimientos por paciente | Listo | Cirugías |
| 4.3, 4.4 | Control de procedimientos e insumos, estadística por área y unidad, costo | Listo | Tablero y reportes |
| 4.5 | Flujos de trabajo automatizados | Listo | Tabla `flujo`, alertas e incidencias automáticas |
| 4.6 | Perfil operativo para consultar el detalle | Listo | Perfiles del organismo |
| 4.7 | Expediente digital | Listo | Documentos por cirugía, cédula y equipo |
| 4.8 | Inventario y trazabilidad hasta el paciente, código único, PEPS y PCPS | Listo | Almacén, Trazabilidad |
| 4.9 | RFID UHF 902 a 928 MHz | Listo / Contratar | Lectura por lote en surtido, devoluciones y traslados, vista en vivo, conteo de inventario y grabado de etiquetas. Probado con lecturas simuladas; falta probar con la antena y la impresora que se compren |
| 4.10 | 16 datos mínimos por procedimiento | Listo | Cédula en PDF y hoja «Procedimientos 4.10» del Excel |
| 4.11 | Reportes por periodo, contrato y extensiones | Listo | Tablero y reportes |
| 4.12 | Bitácora del equipo médico con órdenes de servicio y acta de entrega | Listo | Equipo médico (la ficha dice Anexo 1.7; el formato es el 1.8) |
| 4.13 | Solicitud de técnicos fuera de horario | Listo | Personal técnico |
| 5.1 | HTML5, TypeScript y Python; responsivo; no ERP | Listo | Desarrollo propio, probado en Chrome a tamaño de escritorio y de teléfono |
| 6.1 | Base de datos relacional | Listo | PostgreSQL 16 |
| 7.1 a 7.3 | Catálogos editables y nuevos | Listo | Catálogos y contratos |
| 8.1 a 8.3 | Consultas, PDF, Excel y panel en tiempo real | Listo | Tablero y reportes |
| 8.4 | Pasar la información a Excel | Listo | 11 hojas |
| 9.1 | Licencias de sistema operativo, Office y antivirus | Contratar | Una por estación (31) |
| 10 | PC, lector y antena RFID, etiquetas, no break, escritorio, router | Contratar | 31 estaciones |

También cubre obligaciones del Anexo Técnico: correctivos en 12 horas, sustitución con 3 fallas en 30 días, equipo de hasta 5 años, caducidad mínima de 12 meses, inventario e incidencias semanales, etiqueta QR del Anexo 1.8 y corte mensual por unidad.

Fuera de esta fase, como se acordó en la reunión: control de esterilización (CEYE) y dictámenes técnicos. Tampoco están los formatos de capacitación (1.6), canjes y desvíos de calidad (1.9), ni la certificación NOM-024-SSA3.
