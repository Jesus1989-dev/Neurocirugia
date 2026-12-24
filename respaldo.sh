#!/usr/bin/env bash
# Respalda base y archivos en ./respaldos. Prográmalo a diario con cron y copia el resultado fuera del servidor.
# Con RESPALDO_CLAVE en .env, los archivos salen cifrados (AES-256). Guarda esa clave en otro lugar: sin ella no se pueden abrir.
set -euo pipefail; cd "$(dirname "$0")"; umask 077; mkdir -p respaldos; f=$(date +%Y%m%d-%H%M)
export RESPALDO_CLAVE="$(sed -n 's/^RESPALDO_CLAVE=//p' .env 2>/dev/null || true)"
if [ -n "$RESPALDO_CLAVE" ]; then ext=.enc; cifra() { openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -pass env:RESPALDO_CLAVE; }
else ext=; cifra() { cat; }; echo "Aviso: sin RESPALDO_CLAVE en .env el respaldo queda sin cifrar" >&2; fi
docker compose exec -T bd pg_dump -U sga -Fc sga | cifra > "respaldos/base-$f.dump$ext"
docker compose exec -T api tar -C / -cz archivos | cifra > "respaldos/archivos-$f.tar.gz$ext"
ls -lh respaldos/*"$f"*
