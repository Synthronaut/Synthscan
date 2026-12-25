"""Small Oracle-hosted proxy for public RSI citizen main-org lookups."""
from html import unescape
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from urllib.parse import quote
from urllib.request import Request, urlopen

HOST = "127.0.0.1"
PORT = 8792
MAX_BODY = 256
MAX_REQUESTS_PER_MINUTE = 30
HANDLE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,31}$")
_recent_requests = {}


def parse_profile_html(page):
    opening = re.search(r'<div\b[^>]*class=["\'][^"\']*\bmain-org\b[^"\']*["\'][^>]*>', page, re.I)
    if not opening:
        return {"status": "hidden"}
    depth = 0
    end = None
    for match in re.finditer(r"<div\b[^>]*>|</div\s*>", page[opening.start():], re.I):
        if match.group(0).lower().startswith("</div"):
            depth -= 1
            if depth == 0:
                end = opening.start() + match.end()
                break
        else:
            depth += 1
    if end is None:
        return {"status": "unavailable"}
    block = page[opening.start():end]
    visibility = re.search(r"\bvisibility-([VRH])\b", opening.group(0), re.I)
    if visibility and visibility.group(1).upper() == "R":
        return {"status": "redacted"}
    if visibility and visibility.group(1).upper() == "H":
        return {"status": "hidden"}
    sid_match = re.search(r'href=["\']/orgs/([A-Za-z0-9_-]{1,20})["\']', block, re.I)
    if not sid_match:
        return {"status": "none"}
    sid = sid_match.group(1).upper()
    names = re.findall(r'<a\b[^>]*href=["\']/orgs/' + re.escape(sid) + r'["\'][^>]*>(.*?)</a>', block, re.I | re.S)
    raw_name = next((v for v in names if re.sub(r"<[^>]*>", "", v).strip()), "")
    name = unescape(re.sub(r"<[^>]*>", " ", raw_name))
    name = " ".join(name.split()) or sid
    return {"status": "found", "name": name[:120], "sid": sid}


def fetch_profile(handle, timeout=4):
    url = "https://robertsspaceindustries.com/en/citizens/" + quote(handle, safe="")
    request = Request(url, headers={"User-Agent": "SynthScan-Oracle/1.0", "Accept": "text/html"})
    try:
        with urlopen(request, timeout=timeout) as response:
            if response.status != 200:
                return {"status": "unavailable"}
            page = response.read(2 * 1024 * 1024).decode("utf-8", "replace")
    except Exception:
        return {"status": "unavailable"}
    return parse_profile_html(page)


class LookupCache:
    def __init__(self, path):
        self.path = str(path)
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db:
            db.execute("CREATE TABLE IF NOT EXISTS citizen_org (handle TEXT PRIMARY KEY, updated INTEGER NOT NULL, payload TEXT NOT NULL)")
            db.commit()

    def lookup(self, handle, now=None):
        now = int(time.time() if now is None else now)
        with closing(sqlite3.connect(self.path, timeout=5)) as db:
            row = db.execute("SELECT updated, payload FROM citizen_org WHERE handle=?", (handle.casefold(),)).fetchone()
            db.commit()
            if row:
                ttl = 45 if json.loads(row[1]).get("status") == "unavailable" else 300
                if now - row[0] < ttl:
                    return json.loads(row[1])
        result = fetch_profile(handle)
        with closing(sqlite3.connect(self.path, timeout=5)) as db:
            db.execute("INSERT OR REPLACE INTO citizen_org(handle, updated, payload) VALUES(?, ?, ?)",
                       (handle.casefold(), now, json.dumps(result, separators=(",", ":"))))
            db.commit()
        return result


class Handler(BaseHTTPRequestHandler):
    server_version = "SynthScanRSI/1.0"
    cache = None

    def log_message(self, _format, *_args):
        return

    def send_json(self, status, payload):
        body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self.send_json(200, {"ok": True})
        else:
            self.send_json(404, {"ok": False})

    def do_POST(self):
        if self.path != "/api/rsi/citizen-lookup":
            self.send_json(404, {"ok": False})
            return
        length = self.headers.get("Content-Length", "")
        if not length.isdigit() or int(length) > MAX_BODY:
            self.send_json(413, {"ok": False, "status": "invalid_request"})
            return
        try:
            payload = json.loads(self.rfile.read(int(length)))
            handle = str(payload.get("handle", "")).strip()
        except (ValueError, TypeError, AttributeError):
            self.send_json(400, {"ok": False, "status": "invalid_request"})
            return
        if not HANDLE_RE.fullmatch(handle):
            self.send_json(400, {"ok": False, "status": "invalid_handle"})
            return
        now = time.monotonic()
        peer = self.headers.get("X-Real-IP", self.client_address[0])[:64]
        calls = [stamp for stamp in _recent_requests.get(peer, []) if now - stamp < 60]
        if len(calls) >= MAX_REQUESTS_PER_MINUTE:
            self.send_json(429, {"ok": False, "status": "rate_limited"})
            return
        calls.append(now)
        _recent_requests[peer] = calls
        result = self.cache.lookup(handle)
        self.send_json(200, {"ok": True, **result})


def main():
    Handler.cache = LookupCache(os.environ.get("SYNTHSCAN_RSI_CACHE", "/var/lib/synthscan-rsi/citizens.sqlite3"))
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
