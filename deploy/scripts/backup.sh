#!/usr/bin/env bash
# Back up Double: a PostgreSQL dump (custom format, restore with pg_restore) and an archive of
# the uploads directory, kept for 7 days. Runs nightly as the `double` user from
# double-backup.timer; run it by hand with: sudo systemctl start double-backup
set -euo pipefail

DEST=${BACKUP_DIR:-/var/backups/double}
DB=${DB_NAME:-double}
UPLOADS=${UPLOAD_DIR:-/var/lib/double/uploads}
KEEP_DAYS=${KEEP_DAYS:-7}

umask 077
stamp=$(date -u +%Y%m%d-%H%M%S)
mkdir -p "$DEST"

# Write to a temporary name first, so a failed dump never looks like a good backup.
partial="$DEST/.double-$stamp.dump.partial"
trap 'rm -f "$partial"' EXIT
pg_dump --format=custom --compress=6 --no-owner --no-privileges --dbname="$DB" --file="$partial"
mv "$partial" "$DEST/double-$stamp.dump"

if [ -d "$UPLOADS" ]; then
    tar -C "$(dirname "$UPLOADS")" -czf "$DEST/uploads-$stamp.tar.gz" "$(basename "$UPLOADS")"
fi

# Keep the last KEEP_DAYS days.
find "$DEST" -maxdepth 1 -type f \( -name 'double-*.dump' -o -name 'uploads-*.tar.gz' \) \
    -mtime +"$((KEEP_DAYS - 1))" -delete

echo "Backup written: $DEST/double-$stamp.dump ($(du -h "$DEST/double-$stamp.dump" | cut -f1))"
