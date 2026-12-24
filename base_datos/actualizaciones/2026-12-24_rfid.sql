-- Agrega la función RFID a una base ya instalada. Se corre una sola vez:
--   docker compose exec -T bd psql -U sga -d sga -v ON_ERROR_STOP=1 < base_datos/actualizaciones/2026-12-24_rfid.sql
-- lectura_rfid solo guarda lecturas temporales de los últimos 7 días; se vuelve a crear con su nueva forma.
BEGIN;
SET search_path = sga;
DROP TABLE lectura_rfid;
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

COMMIT;
