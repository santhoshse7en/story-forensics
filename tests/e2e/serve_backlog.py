"""Static server for 09's e2e runs: http.server with a larger listen backlog.

Python's http.server listens with a backlog of 5 (socketserver.TCPServer.request_queue_size) and speaks
HTTP/1.0, so each request is a new connection. Used to test whether ERR_CONNECTION_RESET on parallel
shard fetches comes from that backlog. Usage: python3 tests/e2e/serve_backlog.py <port> <dir> [backlog]
"""
import functools
import http.server
import sys

port, root = int(sys.argv[1]), sys.argv[2]
backlog = int(sys.argv[3]) if len(sys.argv) > 3 else 128


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = backlog


handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=root)
with Server(("127.0.0.1", port), handler) as httpd:
    print(f"serving {root} on 127.0.0.1:{port} backlog {backlog}", flush=True)
    httpd.serve_forever()
