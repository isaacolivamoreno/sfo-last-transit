"""Run with python -m dashboard.app; serves only the local dashboard and JSON APIs."""
from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .core import DashboardService

STATIC = Path(__file__).parent / "static"


def handler_for(service):
    class Handler(BaseHTTPRequestHandler):
        def send(self, status, body, content_type="application/json; charset=utf-8"):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def json(self, value, status=200):
            self.send(status, json.dumps(value, allow_nan=False).encode())

        def do_GET(self):
            url = urlparse(self.path)
            try:
                if url.path == "/api/health":
                    return self.json({"status": "ok", "model_sha256": service.model_hash})
                if url.path == "/api/meta":
                    return self.json(service.metadata())
                if url.path == "/api/flights":
                    args = parse_qs(url.query)
                    return self.json(service.list_flights(args.get("service_date", [""])[0],
                                                           args.get("origin", [""])[0]))
                files = {"/": ("index.html", "text/html; charset=utf-8"),
                         "/style.css": ("style.css", "text/css; charset=utf-8"),
                         "/app.js": ("app.js", "text/javascript; charset=utf-8"),
                         "/fonts/instrument-sans-latin.woff2": ("fonts/instrument-sans-latin.woff2", "font/woff2")}
                if url.path in files:
                    filename, mime = files[url.path]
                    return self.send(200, (STATIC / filename).read_bytes(), mime)
                return self.json({"error": "Not found."}, 404)
            except (ValueError, KeyError) as exc:
                self.json({"error": str(exc)}, 400)

        def do_POST(self):
            if urlparse(self.path).path != "/api/evaluate":
                return self.json({"error": "Not found."}, 404)
            try:
                length = int(self.headers.get("Content-Length", 0))
                if length <= 0 or length > 65536:
                    raise ValueError("Provide a JSON request smaller than 64 KiB.")
                request = json.loads(self.rfile.read(length))
                self.json(service.evaluate(request))
            except (ValueError, TypeError, KeyError) as exc:
                self.json({"error": str(exc)}, 400)
            except Exception:
                import traceback
                traceback.print_exc()
                self.json({"error": "Prediction failed. See the terminal for details."}, 500)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--host", default="127.0.0.1")
    args = parser.parse_args()
    print("Loading booking schedules, transit deadlines and frozen model…", flush=True)
    service = DashboardService()
    server = ThreadingHTTPServer((args.host, args.port), handler_for(service))
    server.daemon_threads = True
    print(f"Dashboard ready: http://{args.host}:{args.port}", flush=True)
    print("Press Ctrl+C to stop. No training or model selection runs.", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
