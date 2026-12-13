"""无需启动实验的独立只读看板与离线导出。"""
import argparse
from base64 import b64encode
import gzip
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re

from public import records

ROOT = Path(__file__).resolve().parent
TEMPLATE = (ROOT / "dashboard.html").read_text(encoding="utf-8").replace(
    "__VIEWER__", (ROOT / "viewer.js").read_text(encoding="utf-8"))
POLICY = ("default-src 'none'; img-src data:; style-src 'unsafe-inline'; "
          "script-src 'unsafe-inline'; connect-src 'self'; base-uri 'none'; form-action 'none'")


def dashboard(data=None):
    live = data is None
    payload = "" if live else b64encode(gzip.compress(data, mtime=0)).decode("ascii")
    policy = POLICY if live else POLICY.replace("'self'", "'none'")
    return TEMPLATE.replace("__POLICY__", policy).replace("__ARCHIVE__", payload).encode()


def chunk(path, first=0, limit=None):
    cursor, parts = first, []
    if path.is_file():
        for cursor, part in records(path, first):
            parts.append(part)
            if limit and len(parts) >= limit:
                break
    return json.dumps([cursor, parts], separators=(",", ":")).encode("ascii")


def server(path, port):
    page = dashboard()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.headers.get("Host") != f"127.0.0.1:{self.server.server_port}":
                self.send_error(403)
                return
            match = re.fullmatch(r"/events\?from=(0|[1-9][0-9]{0,9})", self.path)
            if self.path == "/":
                data, mime = page, "text/html; charset=utf-8"
            elif match:
                try:
                    data, mime = chunk(path, int(match[1]), 240), "application/json"
                except (TypeError, OSError, ValueError):
                    self.send_error(422)
                    return
            else:
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", POLICY + "; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--series", type=int, default=1)
    parser.add_argument("--memory", action="store_true", help="观测经验实验")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--export", action="store_true")
    a = parser.parse_args()
    folder = ROOT / "runs" / (("经验-" if a.memory else "") + str(a.series))
    path = folder / "外部事件.jsonl"
    if a.export:
        if not path.is_file():
            parser.error("没有公开事件")
        report = folder / "观测报告.html"
        report.write_bytes(dashboard(chunk(path)))
        print(report)
    else:
        with server(path, a.port) as http:
            print(f"只读观测 http://127.0.0.1:{http.server_port}/", flush=True)
            http.serve_forever()


if __name__ == "__main__":
    main()
