-- Código de verificación, cierre por inactividad y límite de intentos por dirección. Se corre una sola vez:
--   docker compose exec -T bd psql -U sga -d sga -v ON_ERROR_STOP=1 < base_datos/actualizaciones/2026-12-24_seguridad.sql
-- Antes agrega SGA_SECRETO al archivo .env (ver la guía de instalación).
BEGIN;
SET search_path = sga;
ALTER TABLE perfil ADD COLUMN exige_2fa boolean NOT NULL DEFAULT false;
UPDATE perfil SET exige_2fa = true WHERE clave = 'ADMIN_SISTEMA';
ALTER TABLE usuario ADD COLUMN totp_secreto text, ADD COLUMN totp_activo boolean NOT NULL DEFAULT false, ADD COLUMN totp_paso bigint NOT NULL DEFAULT 0, ADD COLUMN totp_respaldo text[] NOT NULL DEFAULT '{}';
ALTER TABLE sesion ADD COLUMN ultima_actividad timestamptz NOT NULL DEFAULT now();
CREATE TABLE acceso_fallido (ip text NOT NULL, creado_en timestamptz NOT NULL DEFAULT now());
CREATE INDEX acceso_fallido_ip ON acceso_fallido (ip, creado_en);
COMMIT;
