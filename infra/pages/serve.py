#!/usr/bin/env python3
"""Local preview server for an assembled _site/ tree. Owner: 10 devops-security. Stdlib only, loopback only.

Replaces `python3 -m http.server` for local testing (P1S-09 bug B1). That server listens with a backlog of 5 and
speaks HTTP/1.0 (one request per connection), so the page's parallel term-shard fetches can get
ERR_CONNECTION_RESET. This one uses a thread per connection, a listen backlog of 1,024 and HTTP/1.1 keep-alive.
The kernel may cap the backlog (macOS kern.ipc.somaxconn, 4,096 on the dev Mac; Linux net.core.somaxconn).

    bash infra/pages/assemble.sh web data/site/<build_id> _site --noindex
    python3 infra/pages/serve.py _site            # http://127.0.0.1:8000/

What it mimics from GitHub Pages (assumptions, Unverified until the test deploy measures them, deployment.md 12.6):
- Files are served byte-for-byte. `.gz` files get `Content-Type: application/gzip` and **no** `Content-Encoding`,
  so the browser does not inflate them and the page's own DecompressionStream does. `.bin` gets
  application/octet-stream, `.json` application/json, `.js` text/javascript.
- No directory listings (404), like Pages.
What it does not mimic: HTTPS, HTTP/2, Pages' Cache-Control (max-age=600 believed, Unverified; this server sends
`Cache-Control: no-cache` so a rebuilt _site is always re-read), on-the-fly gzip/brotli of .html/.js/.json, 404.html.
"""
from __future__ import annotations

import argparse
import functools
import ipaddress
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BACKLOG = 1024

TYPES = {
    ".gz": "application/gzip",
    ".bin": "application/octet-stream",
    ".json": "application/json",
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".css": "text/css",
    ".html": "text/html",
    ".svg": "image/svg+xml",
    ".wasm": "application/wasm",
    ".woff2": "font/woff2",
    ".txt": "text/plain",
    ".webmanifest": "application/manifest+json",
}


class PreviewServer(ThreadingHTTPServer):
    request_queue_size = BACKLOG  # passed to listen(); http.server's default is 5
    daemon_threads = True


class PreviewHandler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"  # keep-alive; every response below carries Content-Length
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, **TYPES}
    quiet = False

    def guess_type(self, path):
        # Last suffix decides: "x.json.gz" -> application/gzip, never Content-Encoding (see module docstring).
        ext = Path(str(path)).suffix.lower()
        return TYPES.get(ext) or super().guess_type(path)

    def list_directory(self, path):
        self.send_error(404, "Not Found")  # Pages has no directory listings
        return None

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, fmt, *args):
        if not self.quiet:
            super().log_message(fmt, *args)


def is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def make_server(site: Path, bind: str = "127.0.0.1", port: int = 8000, quiet: bool = False) -> PreviewServer:
    if not is_loopback(bind):
        raise ValueError(f"refusing to bind {bind!r}: the site holds licence-restricted TMDB data; loopback only")
    if not (site / "index.html").is_file():
        raise ValueError(f"no index.html in {site}; serve an assembled _site, not web/")
    handler = functools.partial(type("H", (PreviewHandler,), {"quiet": quiet}), directory=str(site.resolve()))
    return PreviewServer((bind, port), handler)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("site", type=Path, help="assembled site directory (output of assemble.sh)")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--bind", default="127.0.0.1", help="loopback address only (default 127.0.0.1)")
    ap.add_argument("--quiet", action="store_true", help="no per-request log lines")
    a = ap.parse_args(argv)
    try:
        srv = make_server(a.site, a.bind, a.port, a.quiet)
    except (ValueError, OSError) as e:
        print(e, file=sys.stderr)
        return 2
    host, port = srv.server_address[:2]
    print(f"serving {a.site} at http://{host}:{port}/ (backlog {BACKLOG}, HTTP/1.1, threaded); Ctrl-C stops",
          file=sys.stderr)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
