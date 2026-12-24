-- Entrada directa al almacén y código consecutivo por insumo. Se corre una sola vez:
--   docker compose exec -T bd psql -U sga -d sga -v ON_ERROR_STOP=1 < base_datos/actualizaciones/2026-12-24_entrada_directa.sql
-- Las piezas que ya existen conservan su código.
BEGIN;
SET search_path = sga;
ALTER TABLE bien ADD COLUMN consecutivo int NOT NULL DEFAULT 0;
ALTER TABLE compra ALTER COLUMN requisicion_id DROP NOT NULL, ALTER COLUMN compro DROP NOT NULL, ADD COLUMN unidad_id int REFERENCES unidad, ADD COLUMN documento text,
  ADD CONSTRAINT compra_origen CHECK (CASE WHEN requisicion_id IS NULL THEN unidad_id IS NOT NULL AND recibio IS NOT NULL ELSE compro IS NOT NULL END);
COMMIT;
