# MRD · SGA Neurocirugía

**Documento de requisitos de mercado**
Licitación: LA-56-AYO-056AYO954-N-258-2026 · Proveedor: Zagapharm · Fecha: 24/12/2026
Documentos relacionados: [BRD](BRD.md) · [PRD](PRD.md) · [Cumplimiento](Cumplimiento.md)
Estado del documento: borrador para revisión

---

## 1. Propósito

Este documento explica quién tiene el problema que resuelve el SGA, en qué mercado está y qué necesita ese mercado. Sirve de base para el BRD (por qué conviene al negocio) y para el PRD (qué hace el producto).

Las cifras de volumen vienen de los anexos de la licitación (catálogo en `fuente/catalogos_licitacion.json`). Lo que no tiene fuente en esta carpeta está marcado como **por confirmar**.

## 2. Contexto de mercado

### 2.1 Modelo de contratación

El sector público de salud contrata la neurocirugía como **servicio médico integral**: el proveedor pone insumos, sets de instrumental, equipo médico en comodato, personal técnico e ingeniería biomédica, y cobra **por procedimiento realizado**, con cargo a un contrato que tiene monto máximo. El hospital pone quirófano, cirujanos y pacientes.

En este modelo, el dinero se juega en la **comprobación**. El organismo solo paga lo que puede demostrar que se usó en un paciente, y el proveedor solo cobra lo que puede documentar. Por eso la licitación exige, además del servicio, un software de gestión administrativa con requisitos propios (Anexo 1.3).

### 2.2 Mercado atendido por esta licitación

| Partida | Unidades médicas | Procedimientos estimados al año | Renglones de bienes licitados |
|---|---|---|---|
| Estado de México | 8 | 819 | 45 |
| Ciudad de México | 3 | 702 | 38 |
| Veracruz | 6 | 1 545 | 119 |
| Oaxaca | 2 | 188 | 35 |
| San Luis Potosí | 2 | 1 450 | 37 |
| **Total** | **21** | **4 704** | **274** |

Fuente: anexos 1.1 y 1.2 y formato de propuesta económica, según el catálogo cargado en el sistema. Además hay 79 combinaciones procedimiento-unidad y 261 renglones de equipo médico por unidad.

**Por confirmar:** monto máximo de cada contrato, vigencia, número de cirujanos y de quirófanos por unidad.

### 2.3 Mercado potencial más amplio

El mismo modelo de servicio integral se usa en otras especialidades quirúrgicas (ortopedia, cirugía cardiovascular, columna, mínima invasión) y en otras instituciones públicas. Un SGA que ya cumple una ficha técnica de este tipo podría reutilizarse en otras licitaciones del proveedor.

**Por confirmar:** número de licitaciones similares por año, especialidades que contratan así e instituciones convocantes. No hay datos de esto en la carpeta.

## 3. Quién tiene el problema

| Segmento | Quiénes son | Su problema | Qué necesitan |
|---|---|---|---|
| Organismo, nivel central | Administrador del contrato, auditoría | No ve en tiempo real cuánto se ha gastado ni en qué; las auditorías piden evidencia pieza por pieza | Presupuesto ejercido contra máximo, reportes por periodo y contrato, bitácora inalterable |
| Organismo, hospital | Supervisor del contrato, dirección, médicos | Validar una cédula en papel sin poder comprobar lo que dice; pedir una cirugía sin saber si hay material | Validación con evidencia, existencias visibles al solicitar, acceso propio sin depender del proveedor |
| Proveedor, operación | Técnicos, almacén, coordinación estatal | Material controlado por caja; caducidades y faltantes descubiertos en el quirófano | Control por pieza, PEPS automático, alertas de mínimos y caducidad, conteo rápido |
| Proveedor, finanzas | Facturación, compras | Cédulas armadas a mano; cobro retrasado por rechazos | Cédula generada de la conciliación, precio del contrato, corte mensual por unidad |
| Proveedor, soporte | Ingeniería biomédica | Plazos del Anexo Técnico (12 h, 3 fallas en 30 días) sin control | Mesa de ayuda con plazo visible y bitácora por equipo |

## 4. Necesidades del mercado

Se derivan de la ficha del Anexo 1.3 y de las obligaciones del Anexo Técnico.

| ID | Necesidad | Origen | Importancia |
|---|---|---|---|
| MR-01 | Portal web en la nube, accesible desde cualquier hospital, con SSL de validación extendida | Anexo 1.3, 2.1–2.2 | Requisito para participar |
| MR-02 | Acceso por perfiles con funciones segregadas; al menos 10 usuarios del organismo | 2.3, 3.1–3.3 | Requisito para participar |
| MR-03 | Pacientes programados y de urgencia, varios procedimientos por paciente | 4.1–4.2 | Requisito para participar |
| MR-04 | Control de procedimientos, insumos y costo, con estadística por área y unidad | 4.3–4.4 | Requisito para participar |
| MR-05 | Flujos de trabajo automatizados | 4.5 | Requisito para participar |
| MR-06 | Expediente digital | 4.7 | Requisito para participar |
| MR-07 | Trazabilidad hasta el paciente con código único, PEPS y PCPS | 4.8 | Requisito para participar |
| MR-08 | RFID UHF 902–928 MHz | 4.9 | Requisito para participar |
| MR-09 | 16 datos mínimos por procedimiento | 4.10 | Requisito para participar |
| MR-10 | Reportes por periodo, contrato y extensiones; PDF, Excel y panel en tiempo real | 4.11, 8.1–8.4 | Requisito para participar |
| MR-11 | Bitácora de equipo médico con órdenes de servicio | 4.12 | Requisito para participar |
| MR-12 | HTML5, TypeScript y Python; responsivo; no ERP; base relacional | 5.1, 6.1 | Requisito para participar |
| MR-13 | Catálogos editables | 7.1–7.3 | Requisito para participar |
| MR-14 | Cumplir plazos del Anexo Técnico: correctivo en 12 h, sustitución con 3 fallas en 30 días, caducidad mínima de 12 meses, inventario semanal | Anexo Técnico | Evita penalizaciones |
| MR-15 | Cobro rápido y con pocos rechazos | Necesidad del proveedor | Diferenciador |
| MR-16 | Operar con conectividad irregular en quirófano y almacén | Observación de campo, por confirmar | Diferenciador |

## 5. Alternativas que tiene el mercado

| Alternativa | Por qué no basta |
|---|---|
| Papel y hojas de cálculo | No hay trazabilidad por pieza, ni bitácora inalterable, ni acceso del organismo en tiempo real. No cumple la ficha |
| ERP comercial | La ficha 5.1 lo excluye. Además, un ERP controla inventario por lote, no por pieza hasta el paciente, y no trae el flujo de cédula de validación |
| Software genérico de inventario hospitalario | No modela el servicio integral: contrato con máximo, cédula por cirugía, equipo a llamado con autorización, corte mensual |
| Sistemas del propio hospital (HIS o expediente clínico) | Pertenecen al organismo, no al proveedor; no controlan el inventario en consignación ni el cobro |

**Por confirmar:** qué sistemas ofrecen otros licitantes. No hay información de competidores en esta carpeta.

## 6. Requisitos de mercado para el producto

1. **Cumplimiento completo de la ficha.** Es la condición para participar. Ver la matriz en [Cumplimiento.md](Cumplimiento.md).
2. **Confianza del organismo.** El organismo debe poder comprobar por su cuenta, sin depender del proveedor: perfiles propios, auditor de solo lectura y bitácora que nadie puede editar.
3. **Rapidez en quirófano.** Surtir y conciliar por escaneo o RFID en segundos, desde un teléfono o una tableta.
4. **Cobro sin fricción.** La cédula sale de lo que se concilió, con el precio del contrato, y no puede rebasar el presupuesto.
5. **Arranque sin integración.** El producto funciona sin conectarse a los sistemas del hospital.

## 7. Supuestos y preguntas abiertas

| # | Supuesto o pregunta | Cómo confirmarlo |
|---|---|---|
| S1 | El volumen real se parecerá a los estimados anuales del anexo | Comparar con los primeros 3 meses de operación |
| S2 | El organismo aceptará la cédula escaneada con firmas como evidencia de pago | Confirmar con el administrador del contrato |
| S3 | Habrá internet suficiente en almacén y quirófano | Visita técnica por unidad |
| S4 | El SGA puede reutilizarse en otras licitaciones de servicio integral | Revisión comercial del proveedor |
| S5 | Los usuarios del organismo usarán el sistema y no solo el papel | Capacitación y seguimiento del uso de los perfiles del organismo |
