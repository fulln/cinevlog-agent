"""
Threaded HTTP Range-Streaming Studio Server for 4K Raw Footage Preview & Live Roadmap Sync.
"""

import http.server
import json
import os
import re
import socketserver
from typing import Optional
from urllib.parse import parse_qs, urlparse


STUDIO_HTML_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html")


class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def run_studio_server(
    workspace_dir: str,
    footage_dir: Optional[str] = None,
    host: str = "127.0.0.1",
    port: int = 8080,
) -> None:
    workspace_abs = os.path.abspath(workspace_dir)
    roadmap_file = os.path.join(workspace_abs, "roadmap.json")

    resolved_footage = footage_dir
    if not resolved_footage and os.path.isfile(roadmap_file):
        try:
            with open(roadmap_file, "r", encoding="utf-8") as f:
                resolved_footage = json.load(f).get("repoDir")
        except Exception:
            pass
    footage_abs = os.path.abspath(resolved_footage or workspace_abs)

    class StudioRequestHandler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=workspace_abs, **kwargs)

        def log_message(self, format, *args):
            pass

        def end_headers(self):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, Range")
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            super().end_headers()

        def do_OPTIONS(self):
            self.send_response(200)
            self.end_headers()

        def do_GET(self):
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                with open(STUDIO_HTML_PATH, "rb") as f:
                    self.wfile.write(f.read())
                return

            if parsed.path == "/api/roadmap":
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                if os.path.isfile(roadmap_file):
                    with open(roadmap_file, "rb") as f:
                        self.wfile.write(f.read())
                else:
                    empty = {"project": "CineVlog", "workspace": workspace_abs, "repoDir": footage_abs, "days": []}
                    self.wfile.write(json.dumps(empty).encode("utf-8"))
                return

            if parsed.path == "/api/video":
                qs = parse_qs(parsed.query)
                file_param = qs.get("file", [""])[0]
                target_path = os.path.join(footage_abs, os.path.basename(file_param))
                if not os.path.isfile(target_path):
                    self.send_error(404, "Video not found")
                    return

                file_size = os.path.getsize(target_path)
                range_header = self.headers.get("Range")
                if range_header:
                    m = re.search(r"bytes=(\d+)-(\d*)", range_header)
                    if m:
                        start = int(m.group(1))
                        end = int(m.group(2)) if m.group(2) else file_size - 1
                        end = min(end, file_size - 1)
                        length = max(0, end - start + 1)
                        self.send_response(206)
                        self.send_header("Content-Type", "video/mp4")
                        self.send_header("Accept-Ranges", "bytes")
                        self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
                        self.send_header("Content-Length", str(length))
                        self.end_headers()
                        with open(target_path, "rb") as f:
                            f.seek(start)
                            remaining = length
                            while remaining > 0:
                                chunk = f.read(min(65536, remaining))
                                if not chunk:
                                    break
                                try:
                                    self.wfile.write(chunk)
                                except (ConnectionResetError, BrokenPipeError):
                                    break
                                remaining -= len(chunk)
                        return

                self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(file_size))
                self.end_headers()
                with open(target_path, "rb") as f:
                    while True:
                        chunk = f.read(65536)
                        if not chunk:
                            break
                        try:
                            self.wfile.write(chunk)
                        except (ConnectionResetError, BrokenPipeError):
                            break
                return

            return super().do_GET()

        def do_POST(self):
            parsed = urlparse(self.path)
            if parsed.path == "/api/roadmap":
                length = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(length).decode("utf-8")
                try:
                    data = json.loads(body)
                    with open(roadmap_file, "w", encoding="utf-8") as f:
                        json.dump(data, f, ensure_ascii=False, indent=2)
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(json.dumps({"ok": True}).encode("utf-8"))
                except Exception as e:
                    self.send_response(400)
                    self.send_header("Content-Type", "application/json; charset=utf-8")
                    self.end_headers()
                    self.wfile.write(json.dumps({"ok": False, "error": str(e)}).encode("utf-8"))
                return

    server = ThreadedHTTPServer((host, port), StudioRequestHandler)
    print(f"[CineVlog Studio] Running at http://{host}:{port}")
    print(f"  Workspace : {workspace_abs}")
    print(f"  Footage   : {footage_abs}")
    server.serve_forever()
