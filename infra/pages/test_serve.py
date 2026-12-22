"""Tests for infra/pages/serve.py (local preview server, P1S-09 B1). No TMDB data; loopback only.

    python3 -m unittest infra/pages/test_serve.py -v
"""
from __future__ import annotations

import gzip
import http.client
import shutil
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import serve  # noqa: E402

N_SHARDS = 64


class ServeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        site = cls.tmp / "_site"
        (site / "data" / "v1" / "bm25").mkdir(parents=True)
        (site / "index.html").write_text("<!doctype html><title>t</title>")
        (site / "app.js").write_text("export {}")
        cls.payload = gzip.compress(b'{"a":1}', mtime=0)
        for i in range(N_SHARDS):
            (site / "data" / "v1" / "bm25" / f"{i:03d}.0123456789abcdef.json.gz").write_bytes(cls.payload)
        (site / "data" / "v1" / "n.bin").write_bytes(b"SFD1\0\0")
        cls.site = site
        cls.srv = serve.make_server(site, "127.0.0.1", 0, quiet=True)
        cls.port = cls.srv.server_address[1]
        cls.thread = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        shutil.rmtree(cls.tmp)

    def get(self, path, conn=None):
        c = conn or http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", path, headers={"Accept-Encoding": "gzip, br"})
        r = c.getresponse()
        body = r.read()
        if conn is None:
            c.close()
        return r, body

    def test_backlog_and_protocol(self):
        self.assertEqual(self.srv.request_queue_size, serve.BACKLOG)
        self.assertGreaterEqual(serve.BACKLOG, 128)
        r, _ = self.get("/index.html")
        self.assertEqual(r.version, 11)
        self.assertEqual(r.getheader("Content-Type"), "text/html")

    def test_gz_served_raw_without_content_encoding(self):
        r, body = self.get("/data/v1/bm25/000.0123456789abcdef.json.gz")
        self.assertEqual(r.status, 200)
        self.assertEqual(r.getheader("Content-Type"), "application/gzip")
        self.assertIsNone(r.getheader("Content-Encoding"))
        self.assertEqual(body, self.payload)  # byte-for-byte, gzip magic intact
        r, _ = self.get("/data/v1/n.bin")
        self.assertEqual(r.getheader("Content-Type"), "application/octet-stream")
        r, _ = self.get("/app.js")
        self.assertEqual(r.getheader("Content-Type"), "text/javascript")

    def test_keep_alive_reuses_connection(self):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        for i in range(5):
            r, body = self.get(f"/data/v1/bm25/{i:03d}.0123456789abcdef.json.gz", conn=c)
            self.assertEqual((r.status, body), (200, self.payload))
        c.close()

    def test_parallel_burst_has_no_failures(self):
        # 10 rounds of 64 simultaneous new connections (like one query's shard fan-out, repeated).
        def fetch(i):
            r, body = self.get(f"/data/v1/bm25/{i % N_SHARDS:03d}.0123456789abcdef.json.gz")
            return r.status == 200 and body == self.payload

        with ThreadPoolExecutor(max_workers=N_SHARDS) as ex:
            results = list(ex.map(fetch, range(N_SHARDS * 10)))
        self.assertEqual(results.count(False), 0)

    def test_no_directory_listing_and_no_traversal(self):
        r, _ = self.get("/data/v1/bm25/")
        self.assertEqual(r.status, 404)
        r, body = self.get("/../../../etc/passwd")
        self.assertEqual(r.status, 404)
        self.assertNotIn(b"root:", body)

    def test_refuses_non_loopback_and_unassembled_dir(self):
        with self.assertRaises(ValueError):
            serve.make_server(self.site, "0.0.0.0", 0)
        with self.assertRaises(ValueError):
            serve.make_server(self.site / "data", "127.0.0.1", 0)
        self.assertTrue(serve.is_loopback("::1"))
        self.assertTrue(serve.is_loopback("localhost"))
        self.assertFalse(serve.is_loopback("192.168.1.2"))


if __name__ == "__main__":
    unittest.main()
