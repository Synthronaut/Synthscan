# For the stack's daily backup script (it sets BACKUP_DIR, DATE and ERRORS):
# a consistent copy through SQLite's online backup, while the service runs.

# ── SQLite: SynthScan refinery observations ─────────────────
echo "Backing up SynthScan refinery observations..."
if docker exec synthscan-api python app.py --backup /data/backup.db >/dev/null 2>&1 \
    && docker cp synthscan-api:/data/backup.db "$BACKUP_DIR/synthscan-refinery_$DATE.db" 2>/dev/null; then
    SIZE=$(du -h "$BACKUP_DIR/synthscan-refinery_$DATE.db" | cut -f1)
    echo "✓ SynthScan refinery observations backed up ($SIZE)"
else
    ERRORS+=("SynthScan refinery backup FAILED")
    echo "✗ SynthScan refinery backup FAILED"
    rm -f "$BACKUP_DIR/synthscan-refinery_$DATE.db"
fi
