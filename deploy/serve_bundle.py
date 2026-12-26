"""Offer only the backend bundle to the Linux server for 20 minutes."""
import hashlib
import io
import tarfile
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

root = Path(__file__).resolve().parents[1]
archive = root / "calendar.tar.gz"
files = """app.py board.py ecowitt.py flights.py requirements.txt
templates/home.html static/dashboard.js static/style.css deploy/gunicorn.conf.py
Dockerfile compose.yaml .dockerignore setup.sh""".split()
with tarfile.open(archive, "w:gz") as bundle:
    for name in files:
        data = (root / name).read_bytes().replace(b"\r\n", b"\n")
        info = tarfile.TarInfo(name)
        info.size = len(data)
        bundle.addfile(info, io.BytesIO(data))
payload = archive.read_bytes()
print(hashlib.sha256(payload).hexdigest(), flush=True)


class Transfer(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.client_address[0] != "192.168.0.3" or self.path != "/calendar.tar.gz":
            self.send_error(403)
            return
        self.send_response(200)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


with HTTPServer(("192.168.0.57", 18744), Transfer) as server:
    server.timeout = 3
    deadline = time.monotonic() + 1200
    print("Ready on 192.168.0.57:18744", flush=True)
    while time.monotonic() < deadline:
        server.handle_request()
