#!/usr/bin/env bash
# Zaxiradan BO'SH bazaga tiklash: tiklash.sh baza-....dump [fayllar-....tar.gz]
set -euo pipefail
[ -n "${PGDATABASE:-}" ] && [ -n "${1:-}" ] || { echo "Ishlatish: PGDATABASE=yangi_baza tiklash.sh baza-....dump [fayllar-....tar.gz]"; exit 1; }
: "${STORAGE_DIR:=/var/lib/aqillik/storage}"
export PGDATABASE
n=$(psql -Atc "select count(*) from information_schema.tables where table_schema='public'")
[ "$n" = 0 ] || { echo "'$PGDATABASE' bo'sh emas ($n jadval). Yangi baza yarating."; exit 1; }
pg_restore --no-owner --exit-on-error -d "$PGDATABASE" "$1"
if [ -n "${2:-}" ]; then
  [ -z "$(ls -A "$STORAGE_DIR" 2>/dev/null)" ] || { echo "$STORAGE_DIR bo'sh emas."; exit 1; }
  mkdir -p "$STORAGE_DIR" && tar -C "$STORAGE_DIR" -xzf "$2"
fi
psql -Atc "select 'Tashkilot: '||(select count(*) from organizations)||', hodisa: '||(select count(*) from events)||', davomat: '||(select count(*) from attendance_records)"
