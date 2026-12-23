#!/usr/bin/env bash
# Baza va dalil fayllari zaxirasi. Cron: 30 2 * * * /opt/aqillik-hr/deploy/zaxira.sh
set -euo pipefail
umask 077
: "${PGDATABASE:=aqillik}" "${STORAGE_DIR:=/var/lib/aqillik/storage}" "${BACKUP_DIR:=/var/backups/aqillik}" "${KUN:=14}"
export PGDATABASE
mkdir -p "$BACKUP_DIR"
t=$(date +%Y%m%d-%H%M%S)
pg_dump -Fc -f "$BACKUP_DIR/baza-$t.dump.tmp"
pg_restore -l "$BACKUP_DIR/baza-$t.dump.tmp" >/dev/null   # arxiv o'qiladimi
mv "$BACKUP_DIR/baza-$t.dump.tmp" "$BACKUP_DIR/baza-$t.dump"
if [ -d "$STORAGE_DIR" ]; then tar -C "$STORAGE_DIR" -czf "$BACKUP_DIR/fayllar-$t.tar.gz" .; fi
find "$BACKUP_DIR" -maxdepth 1 -type f \( -name 'baza-*.dump' -o -name 'fayllar-*.tar.gz' \) -mtime +"$KUN" -delete
echo "Zaxira tayyor: $BACKUP_DIR/baza-$t.dump"
