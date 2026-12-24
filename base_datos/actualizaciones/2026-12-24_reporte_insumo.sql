-- El reporte de mesa de ayuda guarda qué insumo del catálogo falta o falló. Se corre una sola vez:
--   docker compose exec -T bd psql -U sga -d sga -v ON_ERROR_STOP=1 < base_datos/actualizaciones/2026-12-24_reporte_insumo.sql
ALTER TABLE sga.ticket ADD COLUMN bien_id int REFERENCES sga.bien;
