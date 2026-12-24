#!/usr/bin/env bash
# Levanta la demostración en http://localhost:8080
set -euo pipefail; cd "$(dirname "$0")"
chmod -R a+rX base_datos backend frontend 2>/dev/null || true
command -v docker >/dev/null || { echo "Falta Docker Desktop: https://www.docker.com/products/docker-desktop"; exit 1; }
al() { LC_ALL=C tr -dc 'A-Za-z0-9' < /dev/urandom | head -c "$1" || true; }
if [ ! -f .env ]; then
  printf 'BD_CLAVE=%s\nSGA_SECRETO=%s\nSGA_DEMO_CLAVE=Demo%s7\nSGA_COOKIE_SEGURA=0\nSGA_TELEFONO_CAT=Por definir\nPUERTO=127.0.0.1:8080\n' "$(al 28)" "$(al 48)" "$(al 8)" > .env; chmod 600 .env
fi
grep -q '^SGA_SECRETO=' .env || printf 'SGA_SECRETO=%s\n' "$(al 48)" >> .env
docker compose up -d --build
echo "Cargando datos ficticios…"
for _ in $(seq 40); do docker compose exec -T api python -c "import urllib.request as u; u.urlopen('http://localhost:8000/api/salud')" 2>/dev/null && break; sleep 2; done
docker compose exec -T api python -m app.demo
echo; echo "Listo: http://localhost:8080"; echo "Contraseña de todas las cuentas de demostración: $(grep SGA_DEMO_CLAVE .env | cut -d= -f2)"
