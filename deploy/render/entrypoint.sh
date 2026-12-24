#!/bin/sh
# Arranque para la prueba funcional en Render: aplica el esquema una sola vez
# (si la base está vacía) y levanta uvicorn + nginx en el mismo contenedor.
set -e

export PORT="${PORT:-10000}"
envsubst '${PORT}' < /etc/nginx/templates/default.conf.template > /etc/nginx/conf.d/default.conf

if ! psql "$SGA_BD" -tAc "SELECT to_regclass('sga.usuario')" | grep -q usuario; then
  echo "Base vacía: aplicando esquema inicial..."
  # Solo 01/02/03: ya incluyen todo lo de actualizaciones/ (esas son parches
  # para bases YA EXISTENTES creadas antes de esos cambios, no para bases nuevas).
  for f in base_datos/01_esquema.sql base_datos/02_seguridad.sql base_datos/03_catalogos.sql; do
    echo "  -> $f"
    psql "$SGA_BD" -v ON_ERROR_STOP=1 -f "$f"
  done
else
  echo "Esquema ya existe, no se vuelve a aplicar."
fi

uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2 &
exec nginx -g 'daemon off;'
