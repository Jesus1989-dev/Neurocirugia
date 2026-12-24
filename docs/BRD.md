# BRD · SGA Neurocirugía

**Documento de requisitos de negocio**
Licitación: LA-56-AYO-056AYO954-N-258-2026 · Proveedor: Zagapharm · Fecha: 24/12/2026
Documentos relacionados: [MRD](MRD.md) · [PRD](PRD.md) · [TSD](TSD.md)
Estado del documento: borrador para revisión de la dirección

---

## 1. Resumen ejecutivo

Zagapharm participa en una licitación de servicio integral de neurocirugía para 21 hospitales en cinco estados, con unos 4 700 procedimientos estimados al año. La licitación exige un software de gestión administrativa (Anexo 1.3) como condición para participar.

El SGA ya está construido y cubre los numerales que dependen del software. Lo que falta para operar es contratar infraestructura (servidor, dominio, certificado EV, hardware RFID y estaciones de trabajo) y cargar los datos reales del contrato.

Más allá de cumplir, el SGA protege el ingreso del contrato: cobra solo lo comprobable, reduce rechazos de cédulas, evita mermas por caducidad y penalizaciones por plazos del Anexo Técnico.

## 2. Objetivos de negocio

| # | Objetivo | Indicador | Meta propuesta |
|---|---|---|---|
| BO-1 | Cumplir la ficha técnica del Anexo 1.3 | Numerales del software en estado «Listo» | 100 % al fallo |
| BO-2 | Cobrar más rápido | Días entre cirugía y corte mensual que la incluye | Corte dentro de los primeros 5 días hábiles del mes siguiente |
| BO-3 | Reducir rechazos de cobro | Cédulas devueltas para corregir | ≤ 10 % |
| BO-4 | Reducir merma de inventario | Piezas dadas de baja por caducidad sobre piezas recibidas | Por fijar con la línea base de los primeros 3 meses |
| BO-5 | Evitar penalizaciones | Correctivos fuera de 12 h; equipos con 3 fallas en 30 días sin sustituir | 0 |
| BO-6 | No rebasar el monto máximo del contrato | Cédulas emitidas por encima del disponible | 0 (lo bloquea el sistema) |
| BO-7 | Reutilizar el SGA en otras licitaciones | Licitaciones adicionales que lo usen | Por definir por la dirección comercial |

Las metas son una propuesta para que la dirección las apruebe.

## 3. Partes interesadas

| Parte | Interés | Qué decide o aprueba |
|---|---|---|
| Dirección de Zagapharm | Ganar y rentabilizar el contrato | Presupuesto de infraestructura, salida en vivo |
| Coordinación estatal (5) | Operación sin faltantes | Plan de arranque por partida |
| Finanzas y facturación | Cobro puntual | Formato de corte, conciliación con CFDI |
| Ingeniería biomédica | Cumplir plazos de equipo | Programa de mantenimiento |
| Administrador del contrato (organismo) | Control del gasto y cumplimiento | Aceptación del sistema; validez de la cédula escaneada |
| Supervisores y direcciones de hospital | Comprobar lo que se paga | Validación de cédulas e inventario semanal |
| Auditoría (organismo) | Evidencia inalterable | Acceso de solo lectura |

## 4. Alcance de negocio

**Dentro del alcance**

- Operación completa del servicio en las 21 unidades: solicitud de cirugía, surtido, conciliación, cédula, corte mensual.
- Abasto y almacén por pieza con QR y RFID, PEPS y caducidades.
- Equipo médico en comodato, mantenimiento y mesa de ayuda.
- Supervisión semanal de inventario e incidencias.
- Tablero, reportes y presupuesto del contrato.
- Acceso del organismo con perfiles propios.

**Fuera del alcance** (acordado en reunión con el organismo)

- Control de esterilización (CEYE) y dictámenes técnicos.
- Formatos de capacitación (Anexo 1.6), canjes y desvíos de calidad (Anexo 1.9).
- Certificación NOM-024-SSA3.
- Timbrado del CFDI: la factura se emite en el sistema contable; el SGA guarda su UUID en el corte.

## 5. Requisitos de negocio

| ID | Requisito | Objetivo |
|---|---|---|
| BR-01 | Solo se cobra lo conciliado: piezas consumidas, sets usados y equipos a llamado usados y autorizados | BO-3, BO-6 |
| BR-02 | El precio de cada renglón es el del contrato y queda congelado al generar la cédula | BO-3 |
| BR-03 | Ninguna cédula puede rebasar el presupuesto disponible; se usa primero el contrato original y después la extensión | BO-6 |
| BR-04 | La cédula pasa por firma del hospital y validación del supervisor antes de entrar al corte | BO-2, BO-3 |
| BR-05 | El corte mensual agrupa por unidad las cédulas validadas del mes | BO-2 |
| BR-06 | Cada pieza tiene código único y se surte por orden de caducidad | BO-4 |
| BR-07 | No se recibe material con menos de 12 meses de caducidad sin justificación | BO-4, cumplimiento |
| BR-08 | Las requisiciones y entradas no rebasan el máximo licitado por renglón | BO-6 |
| BR-09 | Las fallas de equipo tienen plazo de 12 h visible y alerta de sustitución con 3 fallas en 30 días | BO-5 |
| BR-10 | Funciones segregadas: quien pide no autoriza, quien compra no recibe, quien genera no valida | Control interno |
| BR-11 | Toda acción queda en una bitácora que nadie puede modificar | Auditoría |
| BR-12 | El organismo accede con sus propias cuentas y solo ve sus unidades | BO-1, confianza |

## 6. Viabilidad

### 6.1 Técnica

**Viable.** El sistema está construido con tecnologías que pide la ficha (HTML5, TypeScript, Python, PostgreSQL), sin licencias de software de pago en el servidor y con 22 pruebas automatizadas. Detalle en el [TSD](TSD.md).

Riesgos técnicos abiertos: el RFID no se ha probado con hardware real y el arranque con Docker no se ha ensayado en una computadora real.

### 6.2 Operativa

**Viable con preparación.** Requiere:

- Capacitar a 12 perfiles; ya existe el manual de usuario por rol.
- Cargar contratos, precios, paquetes, mínimos y usuarios reales.
- Hacer el inventario inicial de cada unidad con entrada directa y etiquetado.
- Designar un administrador del sistema y un responsable de respaldos.

### 6.3 Económica

El desarrollo ya está hecho. Los costos que faltan son de infraestructura y operación:

| Concepto | Cantidad | Costo |
|---|---|---|
| Servidor en la nube (Linux con Docker) | 1 | Por cotizar |
| Dominio | 1 | Por cotizar |
| Certificado SSL EV RSA 2048 | 1 por año | Por cotizar |
| Estaciones: PC, no break, escritorio, router | 31 | Por cotizar |
| Licencias de sistema operativo, Office y antivirus | 31 | Por cotizar |
| Lectores y antenas RFID UHF | Por definir por unidad | Por cotizar |
| Impresoras RFID (Zebra o compatible) | Por definir | Por cotizar |
| Etiquetas RFID UHF | Una por pieza recibida | Por cotizar |
| Almacenamiento de respaldos fuera del servidor | 1 | Por cotizar |
| Mantenimiento y soporte del software | Personal interno | Por definir |

**Beneficio:** el ingreso depende del monto del contrato, que no está en esta carpeta (los montos de la demostración son ficticios). El caso de negocio debe completarse con:

- Monto máximo por partida.
- Precio promedio por procedimiento.
- Merma histórica por caducidad.
- Costo de penalizaciones del Anexo Técnico.

**Conclusión preliminar:** sin el SGA no se puede participar, así que su costo es parte del costo de entrada a la licitación. La decisión de negocio relevante es el presupuesto de infraestructura, que debe compararse con el monto del contrato cuando se conozca.

## 7. Riesgos de negocio

| # | Riesgo | Probabilidad | Impacto | Mitigación |
|---|---|---|---|---|
| RN-1 | El RFID no funciona como se espera con el hardware que se compre | Media | Alto: numeral 4.9 | Probar antes de comprar en volumen; el QR funciona como respaldo en todos los flujos |
| RN-2 | El organismo no acepta la cédula escaneada como evidencia | Baja | Alto: retrasa el cobro | Confirmar antes de la salida en vivo |
| RN-3 | Inventario inicial incompleto o mal etiquetado | Media | Alto: faltantes y diferencias | Conteo y etiquetado supervisados por partida |
| RN-4 | Pérdida de datos | Baja | Muy alto | Respaldo diario cifrado fuera del servidor y restauraciones de prueba |
| RN-5 | Baja adopción por el personal del organismo | Media | Medio | Capacitación por rol y seguimiento de uso |
| RN-6 | Dependencia de pocas personas que conocen el código | Alta | Medio | Control de versiones, documentación (este paquete) y segundo desarrollador |

## 8. Supuestos y restricciones

- La ficha del Anexo 1.3 es igual en las cinco partidas.
- El sistema corre en un solo servidor en la nube contratado por el proveedor.
- Zona horaria única: centro de México.
- Los datos personales de pacientes se limitan a lo que pide el numeral 4.10.

## 9. Criterios de aceptación de negocio

1. Matriz de cumplimiento sin pendientes de software.
2. Recorrido completo, de la solicitud al corte mensual, con datos reales en al menos una unidad por partida.
3. Prueba de RFID en sitio con el hardware comprado.
4. Restauración de un respaldo comprobada.
5. Aceptación formal del administrador del contrato.
