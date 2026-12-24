-- SGA Neurocirugía · Esquema PostgreSQL 16
-- Cobertura: Anexo 1.3, ficha "Software de gestión administrativa", LA-56-AYO-056AYO954-N-258-2026
CREATE SCHEMA IF NOT EXISTS sga;
SET search_path = sga;

-- ───────────── Contrato, partidas y unidades ─────────────
CREATE TABLE partida (
  id smallint PRIMARY KEY, nombre text NOT NULL UNIQUE
);
CREATE TABLE contrato (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  numero text NOT NULL UNIQUE,
  partida_id smallint NOT NULL REFERENCES partida,
  contrato_origen_id bigint REFERENCES contrato,          -- convenio modificatorio / extensión
  fecha_inicio date NOT NULL, fecha_fin date NOT NULL,
  monto_minimo numeric(16,2), monto_maximo numeric(16,2) NOT NULL CHECK (monto_maximo > 0),
  activo boolean NOT NULL DEFAULT true,
  CHECK (fecha_fin >= fecha_inicio)
);
CREATE TABLE unidad (
  id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  partida_id smallint NOT NULL REFERENCES partida,
  clues text NOT NULL UNIQUE, nombre text NOT NULL, direccion text,
  telefono_reportes text, activo boolean NOT NULL DEFAULT true
);

-- ───────────── Seguridad: usuarios, perfiles y permisos ─────────────
CREATE TABLE permiso (clave text PRIMARY KEY, modulo text NOT NULL, descripcion text NOT NULL);
CREATE TABLE perfil (
  clave text PRIMARY KEY, nombre text NOT NULL, organizacion text NOT NULL CHECK (organizacion IN ('PROVEEDOR','ORGANISMO')),
  descripcion text NOT NULL, alcance text NOT NULL CHECK (alcance IN ('UNIDAD','PARTIDA','GLOBAL')), activo boolean NOT NULL DEFAULT true,
  exige_2fa boolean NOT NULL DEFAULT false                -- pide código de verificación además de la contraseña
);
CREATE TABLE perfil_permiso (perfil text REFERENCES perfil ON DELETE CASCADE, permiso text REFERENCES permiso, PRIMARY KEY (perfil, permiso));
CREATE TABLE usuario (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  usuario text NOT NULL UNIQUE CHECK (usuario = lower(usuario)),
  nombre text NOT NULL, correo text, cedula_profesional text,
  perfil text NOT NULL REFERENCES perfil,
  clave_hash text NOT NULL, debe_cambiar_clave boolean NOT NULL DEFAULT true,
  intentos smallint NOT NULL DEFAULT 0, bloqueado boolean NOT NULL DEFAULT false,
  activo boolean NOT NULL DEFAULT true, creado_en timestamptz NOT NULL DEFAULT now(),
  totp_secreto text, totp_activo boolean NOT NULL DEFAULT false, totp_paso bigint NOT NULL DEFAULT 0,   -- secreto cifrado con SGA_SECRETO
  totp_respaldo text[] NOT NULL DEFAULT '{}'              -- huellas de los códigos de un solo uso
);
-- Alcance: una fila por unidad o por partida. Los perfiles GLOBAL no necesitan filas.
CREATE TABLE usuario_alcance (
  usuario_id bigint NOT NULL REFERENCES usuario ON DELETE CASCADE,
  unidad_id int REFERENCES unidad, partida_id smallint REFERENCES partida,
  CHECK (num_nonnulls(unidad_id, partida_id) = 1), UNIQUE NULLS NOT DISTINCT (usuario_id, unidad_id, partida_id)
);
CREATE TABLE sesion (
  token_hash text PRIMARY KEY, usuario_id bigint NOT NULL REFERENCES usuario ON DELETE CASCADE,
  expira_en timestamptz NOT NULL, ip text, creado_en timestamptz NOT NULL DEFAULT now(),
  ultima_actividad timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE acceso_fallido (ip text NOT NULL, creado_en timestamptz NOT NULL DEFAULT now());
CREATE INDEX acceso_fallido_ip ON acceso_fallido (ip, creado_en);

-- ───────────── Catálogos ─────────────
CREATE TABLE area_servicio (clave text PRIMARY KEY, nombre text NOT NULL);
CREATE TABLE procedimiento (
  id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  partida_id smallint NOT NULL REFERENCES partida, clave text NOT NULL UNIQUE,
  nombre text NOT NULL, area text NOT NULL DEFAULT 'NEURO' REFERENCES area_servicio,
  activo boolean NOT NULL DEFAULT true, UNIQUE (partida_id, nombre)
);
CREATE TABLE procedimiento_unidad (
  procedimiento_id int REFERENCES procedimiento ON DELETE CASCADE, unidad_id int REFERENCES unidad,
  estimado_anual int NOT NULL DEFAULT 0, PRIMARY KEY (procedimiento_id, unidad_id)
);
-- Un "bien" es un renglón cobrable del formato económico: insumo, set de instrumental o equipo a llamado.
CREATE TABLE bien (
  id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  partida_id smallint NOT NULL REFERENCES partida, renglon int NOT NULL,
  clave text NOT NULL UNIQUE, nombre text NOT NULL, descripcion text NOT NULL, unidad_medida text NOT NULL,
  tipo text NOT NULL CHECK (tipo IN ('INSUMO','SET','EQUIPO')),
  requiere_autorizacion boolean NOT NULL DEFAULT false,    -- neuronavegador y aspirador ultrasónico
  precio_unitario numeric(14,2) CHECK (precio_unitario >= 0),
  maximo_contrato int CHECK (maximo_contrato > 0),         -- NULL = "las necesarias"
  activo boolean NOT NULL DEFAULT true, consecutivo int NOT NULL DEFAULT 0,   -- último número de pieza usado
  UNIQUE (partida_id, renglon)
);
-- Paquete virtual: insumos sugeridos por procedimiento. El inventario siempre se descuenta por pieza.
CREATE TABLE paquete_bien (
  procedimiento_id int REFERENCES procedimiento ON DELETE CASCADE, bien_id int REFERENCES bien,
  cantidad int NOT NULL CHECK (cantidad > 0), PRIMARY KEY (procedimiento_id, bien_id)
);
CREATE TABLE stock_parametro (
  unidad_id int REFERENCES unidad, bien_id int REFERENCES bien,
  minimo int NOT NULL DEFAULT 0 CHECK (minimo >= 0), maximo int CHECK (maximo >= minimo),
  reserva_urgencia int NOT NULL DEFAULT 0 CHECK (reserva_urgencia >= 0), PRIMARY KEY (unidad_id, bien_id)
);
CREATE TABLE catalogo (clave text PRIMARY KEY, nombre text NOT NULL);
CREATE TABLE catalogo_valor (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, catalogo text NOT NULL REFERENCES catalogo ON DELETE CASCADE,
  clave text NOT NULL, nombre text NOT NULL, activo boolean NOT NULL DEFAULT true, UNIQUE (catalogo, clave)
);

-- ───────────── Flujos de trabajo (4.5): transiciones configurables ─────────────
CREATE TABLE flujo (
  entidad text, desde text, hasta text, accion text NOT NULL, permiso text NOT NULL REFERENCES permiso,
  PRIMARY KEY (entidad, desde, hasta)
);
CREATE TABLE folio (serie text, anio int, ultimo int NOT NULL DEFAULT 0, PRIMARY KEY (serie, anio));
CREATE FUNCTION nuevo_folio(p_serie text) RETURNS text LANGUAGE plpgsql AS $$
DECLARE n int; a int := extract(year FROM now() AT TIME ZONE 'America/Mexico_City');
BEGIN
  INSERT INTO sga.folio VALUES (p_serie, a, 1) ON CONFLICT (serie, anio) DO UPDATE SET ultimo = sga.folio.ultimo + 1 RETURNING ultimo INTO n;
  RETURN p_serie || '-' || a || '-' || lpad(n::text, 5, '0');
END $$;

-- ───────────── Abasto: requisición → compra → recepción ─────────────
CREATE TABLE requisicion (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, folio text NOT NULL UNIQUE,
  unidad_id int NOT NULL REFERENCES unidad, estado text NOT NULL DEFAULT 'ENVIADA',
  urgente boolean NOT NULL DEFAULT false, notas text,
  solicito bigint NOT NULL REFERENCES usuario, autorizo bigint REFERENCES usuario, motivo_rechazo text,
  creado_en timestamptz NOT NULL DEFAULT now(), autorizado_en timestamptz,
  CHECK (autorizo IS NULL OR autorizo <> solicito)          -- segregación de funciones
);
CREATE TABLE requisicion_detalle (
  requisicion_id bigint REFERENCES requisicion ON DELETE CASCADE, bien_id int REFERENCES bien,
  cantidad int NOT NULL CHECK (cantidad > 0), autorizada int CHECK (autorizada >= 0), PRIMARY KEY (requisicion_id, bien_id)
);
CREATE TABLE compra (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, folio text NOT NULL UNIQUE,
  requisicion_id bigint REFERENCES requisicion, proveedor text NOT NULL,   -- sin requisición = entrada directa al almacén
  estado text NOT NULL DEFAULT 'POR_RECIBIR', compro bigint REFERENCES usuario,
  recibio bigint REFERENCES usuario, creado_en timestamptz NOT NULL DEFAULT now(), recibido_en timestamptz,
  unidad_id int REFERENCES unidad, documento text,         -- solo entrada directa: hospital y factura o remisión
  CHECK (recibio IS NULL OR recibio <> compro),
  CONSTRAINT compra_origen CHECK (CASE WHEN requisicion_id IS NULL THEN unidad_id IS NOT NULL AND recibio IS NOT NULL ELSE compro IS NOT NULL END)
);
CREATE TABLE lote (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, compra_id bigint NOT NULL REFERENCES compra,
  bien_id int NOT NULL REFERENCES bien, lote text NOT NULL, marca text NOT NULL, modelo text,
  registro_sanitario text NOT NULL, caducidad date, costo_unitario numeric(14,2),
  cantidad int NOT NULL CHECK (cantidad > 0), recibida int CHECK (recibida >= 0 AND recibida <= cantidad), diferencia_motivo text
);
-- Una fila por pieza física, con código QR único y EPC de 96 bits para la etiqueta RFID UHF Gen2.
CREATE TABLE pieza (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  codigo text NOT NULL UNIQUE, epc text NOT NULL UNIQUE CHECK (epc ~ '^[0-9A-F]{24}$'),
  bien_id int NOT NULL REFERENCES bien, lote_id bigint NOT NULL REFERENCES lote, unidad_id int NOT NULL REFERENCES unidad,
  caducidad date, entrada_en timestamptz NOT NULL DEFAULT now(),
  estado text NOT NULL DEFAULT 'DISPONIBLE' CHECK (estado IN
    ('DISPONIBLE','RESERVADA','EN_SALA','CONSUMIDA','CONTAMINADA','EN_DEVOLUCION','EN_TRASLADO','BAJA')),
  solicitud_id bigint
);
CREATE INDEX pieza_peps ON pieza (unidad_id, bien_id, caducidad, entrada_en) WHERE estado = 'DISPONIBLE';
CREATE INDEX pieza_solicitud ON pieza (solicitud_id);
CREATE TABLE movimiento (                                   -- kardex: solo se agrega
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, pieza_id bigint NOT NULL REFERENCES pieza,
  tipo text NOT NULL, unidad_id int NOT NULL REFERENCES unidad, referencia text, nota text,
  usuario_id bigint NOT NULL REFERENCES usuario, creado_en timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX movimiento_pieza ON movimiento (pieza_id, id);
CREATE TABLE traslado (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, folio text NOT NULL UNIQUE,
  origen_id int NOT NULL REFERENCES unidad, destino_id int NOT NULL REFERENCES unidad, estado text NOT NULL DEFAULT 'EN_TRASLADO',
  envio bigint NOT NULL REFERENCES usuario, recibio bigint REFERENCES usuario,
  creado_en timestamptz NOT NULL DEFAULT now(), recibido_en timestamptz, CHECK (origen_id <> destino_id)
);
CREATE TABLE traslado_pieza (traslado_id bigint REFERENCES traslado, pieza_id bigint REFERENCES pieza, PRIMARY KEY (traslado_id, pieza_id));

-- ───────────── Lectores RFID ─────────────
CREATE TABLE lector (
  id int GENERATED ALWAYS AS IDENTITY PRIMARY KEY, unidad_id int NOT NULL REFERENCES unidad, nombre text NOT NULL,
  llave_hash text NOT NULL UNIQUE, activo boolean NOT NULL DEFAULT true, ultima_lectura timestamptz
);
-- Una fila por etiqueta y lector: la antena lee la misma etiqueta muchas veces por segundo.
CREATE TABLE lectura_rfid (
  lector_id int NOT NULL REFERENCES lector, epc text NOT NULL, primera timestamptz NOT NULL DEFAULT now(),
  ultima timestamptz NOT NULL DEFAULT now(), veces int NOT NULL DEFAULT 1, PRIMARY KEY (lector_id, epc)
);
CREATE INDEX lectura_reciente ON lectura_rfid (lector_id, ultima DESC);
CREATE TABLE conteo_rfid (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, folio text NOT NULL UNIQUE, unidad_id int NOT NULL REFERENCES unidad,
  lector_id int REFERENCES lector,                          -- NULL = todas las antenas de la unidad
  estado text NOT NULL DEFAULT 'ABIERTO' CHECK (estado IN ('ABIERTO','CERRADO','CANCELADO')),
  esperadas int, encontradas int, nota text, abrio bigint NOT NULL REFERENCES usuario, cerro bigint REFERENCES usuario,
  iniciado_en timestamptz NOT NULL DEFAULT now(), cerrado_en timestamptz
);
CREATE UNIQUE INDEX conteo_rfid_abierto ON conteo_rfid (unidad_id) WHERE estado = 'ABIERTO';
-- Abierto: piezas marcadas a mano con el QR (resultado NULL). Cerrado: el resultado completo.
CREATE TABLE conteo_rfid_pieza (
  conteo_id bigint NOT NULL REFERENCES conteo_rfid ON DELETE CASCADE, epc text NOT NULL, pieza_id bigint REFERENCES pieza,
  resultado text CHECK (resultado IN ('ENCONTRADA','FALTANTE','FUERA_DE_LUGAR','DESCONOCIDA')), estado_pieza text,
  PRIMARY KEY (conteo_id, epc)
);

-- ───────────── Pacientes y cirugías ─────────────
CREATE TABLE paciente (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, unidad_id int NOT NULL REFERENCES unidad,
  expediente text NOT NULL, curp text CHECK (curp ~ '^[A-Z]{4}[0-9]{6}[A-Z0-9]{8}$'),
  nombre text NOT NULL, apellido_paterno text NOT NULL, apellido_materno text,
  fecha_nacimiento date NOT NULL, sexo text NOT NULL CHECK (sexo IN ('F','M','X')),
  creado_en timestamptz NOT NULL DEFAULT now(), UNIQUE (unidad_id, expediente)
);
CREATE TABLE solicitud (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, folio text NOT NULL UNIQUE,
  tipo text NOT NULL CHECK (tipo IN ('PROGRAMADA','URGENCIA')), estado text NOT NULL,
  unidad_id int NOT NULL REFERENCES unidad, paciente_id bigint NOT NULL REFERENCES paciente,
  procedimiento_id int NOT NULL REFERENCES procedimiento, medico_id bigint NOT NULL REFERENCES usuario,
  diagnostico_clave text, diagnostico text NOT NULL, primera_vez boolean NOT NULL,
  fecha_cirugia timestamptz NOT NULL, sala text, notas text,
  tecnico_id bigint REFERENCES usuario, acuse_en timestamptz, inicio_en timestamptz, fin_en timestamptz,
  motivo_cancelacion text, creado_por bigint NOT NULL REFERENCES usuario, creado_en timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX solicitud_agenda ON solicitud (unidad_id, fecha_cirugia);
ALTER TABLE pieza ADD FOREIGN KEY (solicitud_id) REFERENCES solicitud;
CREATE TABLE solicitud_bien (
  solicitud_id bigint REFERENCES solicitud ON DELETE CASCADE, bien_id int REFERENCES bien,
  origen text NOT NULL CHECK (origen IN ('PAQUETE','ADICIONAL','TRANSOPERATORIO')),
  cantidad int NOT NULL CHECK (cantidad > 0),
  autorizado_por bigint REFERENCES usuario, autorizado_en timestamptz, usado boolean,  -- sets y equipos a llamado
  PRIMARY KEY (solicitud_id, bien_id)
);
CREATE TABLE cedula (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, folio text NOT NULL UNIQUE,
  solicitud_id bigint NOT NULL UNIQUE REFERENCES solicitud, contrato_id bigint NOT NULL REFERENCES contrato,
  estado text NOT NULL DEFAULT 'GENERADA', subtotal numeric(14,2) NOT NULL,
  genero bigint NOT NULL REFERENCES usuario, generada_en timestamptz NOT NULL DEFAULT now(),
  valido bigint REFERENCES usuario, validada_en timestamptz, motivo_rechazo text, corte_id bigint,
  CHECK (valido IS NULL OR valido <> genero)
);
CREATE TABLE cedula_detalle (                                -- precio congelado al generar
  cedula_id bigint REFERENCES cedula ON DELETE CASCADE, bien_id int REFERENCES bien,
  cantidad int NOT NULL, precio_unitario numeric(14,2) NOT NULL, importe numeric(14,2) NOT NULL, PRIMARY KEY (cedula_id, bien_id)
);
CREATE TABLE corte (                                         -- respaldo de la factura mensual por unidad
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, folio text NOT NULL UNIQUE, unidad_id int NOT NULL REFERENCES unidad,
  anio int NOT NULL, mes int NOT NULL CHECK (mes BETWEEN 1 AND 12), subtotal numeric(16,2) NOT NULL,
  cfdi_uuid text, creado_por bigint NOT NULL REFERENCES usuario, creado_en timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE cedula ADD FOREIGN KEY (corte_id) REFERENCES corte;
CREATE TABLE solicitud_tecnico (                             -- 4.13 personal técnico fuera de horario
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, folio text NOT NULL UNIQUE, unidad_id int NOT NULL REFERENCES unidad,
  requerido_en timestamptz NOT NULL, motivo text NOT NULL, estado text NOT NULL DEFAULT 'SOLICITADA',
  solicito bigint NOT NULL REFERENCES usuario, tecnico_id bigint REFERENCES usuario, creado_en timestamptz NOT NULL DEFAULT now()
);

-- ───────────── Equipo médico, mantenimiento y mesa de ayuda ─────────────
CREATE TABLE equipo (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, codigo text NOT NULL UNIQUE, unidad_id int NOT NULL REFERENCES unidad,
  bien_id int REFERENCES bien, nombre text NOT NULL, tipo text NOT NULL CHECK (tipo IN ('FIJO','LLAMADO','SET')),
  marca text, modelo text, serie text, anio_fabricacion int, registro_sanitario text, accesorios text, ubicacion text,
  fecha_instalacion date, estado text NOT NULL DEFAULT 'POR_INSTALAR'
    CHECK (estado IN ('POR_INSTALAR','OPERATIVO','EN_MANTENIMIENTO','FUERA_DE_SERVICIO','RETIRADO'))
);
CREATE UNIQUE INDEX equipo_serie ON equipo (marca, modelo, serie) WHERE serie IS NOT NULL;
CREATE TABLE solicitud_equipo (                              -- series usadas en cada cirugía
  solicitud_id bigint REFERENCES solicitud ON DELETE CASCADE, equipo_id bigint REFERENCES equipo, PRIMARY KEY (solicitud_id, equipo_id)
);
CREATE TABLE ticket (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, folio text NOT NULL UNIQUE, unidad_id int NOT NULL REFERENCES unidad,
  equipo_id bigint REFERENCES equipo, tipo text NOT NULL CHECK (tipo IN ('EQUIPO','SISTEMA','INSUMO')),
  descripcion text NOT NULL, estado text NOT NULL DEFAULT 'ABIERTO',
  reporto bigint NOT NULL REFERENCES usuario, atiende bigint REFERENCES usuario,
  creado_en timestamptz NOT NULL DEFAULT now(), limite_en timestamptz NOT NULL, cerrado_en timestamptz, solucion text,
  bien_id int REFERENCES bien                               -- insumo reportado
);
CREATE TABLE mantenimiento (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, equipo_id bigint NOT NULL REFERENCES equipo,
  tipo text NOT NULL CHECK (tipo IN ('PREVENTIVO','CORRECTIVO')), programado date NOT NULL, realizado date,
  estado text NOT NULL DEFAULT 'PROGRAMADO', ticket_id bigint REFERENCES ticket, notas text, realizo bigint REFERENCES usuario
);
CREATE TABLE incidencia (                                    -- reporte semanal, jueves o viernes
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, folio text NOT NULL UNIQUE, unidad_id int NOT NULL REFERENCES unidad,
  semana date NOT NULL, tipo text NOT NULL, descripcion text NOT NULL, automatica boolean NOT NULL DEFAULT false,
  solicitud_id bigint REFERENCES solicitud, reporto bigint NOT NULL REFERENCES usuario, creado_en timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE revision_inventario (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, folio text NOT NULL UNIQUE, unidad_id int NOT NULL REFERENCES unidad,
  semana date NOT NULL, estado text NOT NULL DEFAULT 'POR_VALIDAR', suficiente boolean NOT NULL, observaciones text,
  reviso bigint NOT NULL REFERENCES usuario, valido bigint REFERENCES usuario,
  creado_en timestamptz NOT NULL DEFAULT now(), validado_en timestamptz, CHECK (valido IS NULL OR valido <> reviso)
);
CREATE TABLE revision_detalle (
  revision_id bigint REFERENCES revision_inventario ON DELETE CASCADE, bien_id int REFERENCES bien,
  sistema int NOT NULL, contado int NOT NULL CHECK (contado >= 0), minimo int NOT NULL, PRIMARY KEY (revision_id, bien_id)
);

-- ───────────── Expediente digital y bitácora ─────────────
CREATE TABLE documento (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, entidad text NOT NULL, entidad_id bigint NOT NULL, tipo text NOT NULL,
  nombre text NOT NULL, mime text NOT NULL, bytes int NOT NULL, sha256 text NOT NULL, ruta text NOT NULL,
  subio bigint NOT NULL REFERENCES usuario, creado_en timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX documento_entidad ON documento (entidad, entidad_id);
CREATE TABLE bitacora (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, creado_en timestamptz NOT NULL DEFAULT now(),
  usuario_id bigint REFERENCES usuario, accion text NOT NULL, entidad text, entidad_id bigint, folio text,
  unidad_id int REFERENCES unidad, detalle jsonb, ip text
);
CREATE INDEX bitacora_fecha ON bitacora (creado_en DESC);
CREATE FUNCTION solo_agregar() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'La tabla % es de solo agregar', TG_TABLE_NAME; END $$;
CREATE TRIGGER bitacora_inmutable BEFORE UPDATE OR DELETE OR TRUNCATE ON bitacora FOR EACH STATEMENT EXECUTE FUNCTION solo_agregar();
CREATE TRIGGER movimiento_inmutable BEFORE UPDATE OR DELETE OR TRUNCATE ON movimiento FOR EACH STATEMENT EXECUTE FUNCTION solo_agregar();

-- ───────────── Vistas de consulta ─────────────
CREATE VIEW v_existencia AS
SELECT u.id unidad_id, b.id bien_id, b.clave, b.nombre, b.unidad_medida, b.renglon,
  count(p.id) FILTER (WHERE p.estado = 'DISPONIBLE' AND (p.caducidad IS NULL OR p.caducidad > current_date))::int disponible,
  count(p.id) FILTER (WHERE p.estado = 'RESERVADA')::int reservada,
  count(p.id) FILTER (WHERE p.estado = 'EN_SALA')::int en_sala,
  count(p.id) FILTER (WHERE p.estado = 'EN_DEVOLUCION')::int en_devolucion,
  count(p.id) FILTER (WHERE p.estado = 'CONSUMIDA')::int consumida,
  min(p.caducidad) FILTER (WHERE p.estado = 'DISPONIBLE') proxima_caducidad,
  coalesce(s.minimo, 0) minimo, s.maximo, coalesce(s.reserva_urgencia, 0) reserva_urgencia
FROM unidad u JOIN bien b ON b.partida_id = u.partida_id AND b.tipo = 'INSUMO' AND b.activo
LEFT JOIN pieza p ON p.unidad_id = u.id AND p.bien_id = b.id
LEFT JOIN stock_parametro s ON s.unidad_id = u.id AND s.bien_id = b.id
GROUP BY u.id, b.id, s.minimo, s.maximo, s.reserva_urgencia;

CREATE VIEW v_presupuesto AS
SELECT c.id contrato_id, c.numero, c.partida_id, p.nombre partida, c.contrato_origen_id, c.fecha_inicio, c.fecha_fin,
  c.monto_minimo, c.monto_maximo, coalesce(sum(ce.subtotal), 0)::numeric(16,2) ejercido,
  (c.monto_maximo - coalesce(sum(ce.subtotal), 0))::numeric(16,2) disponible
FROM contrato c JOIN partida p ON p.id = c.partida_id LEFT JOIN cedula ce ON ce.contrato_id = c.id AND ce.estado <> 'RECHAZADA'
WHERE c.activo GROUP BY c.id, p.nombre;
