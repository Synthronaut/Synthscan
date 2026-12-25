#!/usr/bin/env bash
set -euo pipefail

source_path=/tmp/synthscan-rsi-lookup.py
unit_path=/tmp/synthscan-rsi-lookup.service
app_config=/etc/nginx/sites-available/synthscan-app

sudo install -o ubuntu -g ubuntu -m 0644 "$source_path" /home/ubuntu/synthscan/rsi_lookup.py
sudo install -o root -g root -m 0644 "$unit_path" /etc/systemd/system/synthscan-rsi-lookup.service

sudo python3 - "$app_config" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text()
location = '''    location = /api/rsi/citizen-lookup {
        client_max_body_size 256;
        proxy_read_timeout 7s;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_pass http://127.0.0.1:8792/api/rsi/citizen-lookup;
        access_log off;
    }

'''
marker = '    location /data/ {'
if 'location = /api/rsi/citizen-lookup {' not in text:
    if text.count(marker) != 1:
        raise SystemExit('Expected one /data/ location in the SynthScan site config; no Nginx change made.')
    text = text.replace(marker, location + marker, 1)
    temp = path.with_suffix('.new')
    temp.write_text(text)
    temp.replace(path)
PY

sudo nginx -t
sudo systemctl daemon-reload
sudo systemctl enable --now synthscan-rsi-lookup.service
sudo systemctl reload nginx
for attempt in 1 2 3 4 5; do
    if curl --fail --silent --show-error http://127.0.0.1:8792/health; then
        exit 0
    fi
    sleep 1
done
exit 1
