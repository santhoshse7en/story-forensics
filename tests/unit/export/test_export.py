"""Unit tests for src/storyforensics/export (owner 07). Run from the repo root:

    PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src <python> -m unittest tests/unit/export/test_export.py -v

The format tests are synthetic. The proof-slice tests need data/site/<build_id>/ (gitignored) and 03's parquet
inputs; they are skipped when those are absent.
"""
from __future__ import annotations

import gzip
import json
import math
import shutil
import tempfile
import unittest
from pathlib import Path

from storyforensics.export import binfmt
from storyforensics.export.jsonfmt import cut_overview, film_shard, gz, h16, term_shard
from storyforensics.export.reader import Site, tokenize_v1

ROOT = Path(__file__).resolve().parents[3]


def _current_site():
    """The site of the build id the current inputs produce (older proof-slice builds may sit next to it)."""
    try:
        from storyforensics.export.build import Inputs, build_identity
        d = ROOT / "data" / "site" / build_identity(Inputs(ROOT, "proof-s5000"))["build_id"]
        return d if d.is_dir() else None
    except (FileNotFoundError, KeyError):
        return None


SITE = _current_site()
IDX = ROOT / "data" / "index" / "proof-s5000"
GOLDEN = ROOT / "experiments" / "retrieval" / "p1s" / "golden" / "bm25_proof_s5000.json"


class Format(unittest.TestCase):
    def test_varint(self):
        for n in (0, 1, 127, 128, 255, 300, 16383, 16384, 2**32 - 1):
            b = binfmt.varint(n)
            self.assertEqual(binfmt.read_varint(b + b"\xff", 0), (n, len(b)))
        self.assertEqual(binfmt.varint(300), b"\xac\x02")

    def test_header(self):
        h = binfmt.header(2, 1, 0, 7, 4095)
        self.assertEqual(len(h), 16)
        self.assertEqual(h[:4], b"SFD1")
        self.assertEqual(binfmt.read_header(h), {"kind": 2, "format_version": 1, "flags": 0, "count": 7, "shard": 4095})

    def test_neighbours_roundtrip_and_lookup(self):
        lists = [(5, [(9, 255, 3), (1029, 10, 4)]), (517, []), (1029, [(5, 200, 1)])]
        buf = binfmt.write_neighbours(5, lists)
        self.assertEqual(binfmt.read_neighbours(buf), {k: v for k, v in lists})
        self.assertEqual(binfmt.lookup_neighbours(buf, 1029), [(5, 200, 1)])
        self.assertIsNone(binfmt.lookup_neighbours(buf, 6))
        nosrc = binfmt.write_neighbours(5, lists, with_src=False)
        self.assertEqual(binfmt.read_neighbours(nosrc)[5], [(9, 255, None), (1029, 10, None)])
        # directory offsets are absolute from the start of the uncompressed file
        self.assertEqual(int.from_bytes(buf[20:24], "little"), 16 + 3 * 8)

    def test_bm25_roundtrip(self):
        terms = [("caf", [0, 3, 400], [1, 2, 300]), ("zebra", [7], [1])]
        buf = binfmt.write_bm25_shard(12, terms)
        self.assertEqual(binfmt.read_bm25_shard(buf), {"caf": (3, [0, 3, 400], [1, 2, 255]), "zebra": (1, [7], [1])})
        docs = [(3, 10), (70000, 65535)]
        self.assertEqual(binfmt.read_bm25_docs(binfmt.write_bm25_docs(docs)), docs)

    def test_gzip_deterministic(self):
        a, b = gz(b"hello" * 100), gz(b"hello" * 100)
        self.assertEqual(a, b)
        self.assertEqual(a[4:8], b"\0\0\0\0")          # mtime 0
        self.assertEqual(a[3] & 0x08, 0)              # no FNAME
        self.assertEqual(gzip.decompress(a), b"hello" * 100)
        self.assertEqual(len(h16(a)), 16)

    def test_cut_overview(self):
        self.assertEqual(cut_overview("short"), ("short", False))
        s = ("word " * 200).strip()                     # 999 chars
        x, cut = cut_overview(s)
        self.assertTrue(cut and len(x) <= 600 and s.startswith(x) and x.endswith("word"))
        s2 = "a" * 600 + " tail"                      # char 600 is a space: keep all 600
        self.assertEqual(cut_overview(s2), ("a" * 600, True))
        s3 = "字" * 700                                # no space: hard cut at 600 code points
        self.assertEqual(cut_overview(s3), ("字" * 600, True))

    def test_shard_keys(self):
        self.assertEqual(film_shard(578), 578 % 512)
        self.assertEqual(term_shard("shark"), __import__("zlib").crc32(b"shark") % 4096)

    def test_tokenizer_golden(self):
        g = ROOT / "experiments" / "retrieval" / "p1s" / "golden" / "tokenizer_v1.json"
        if not g.is_file():
            self.skipTest("no tokenizer golden file")
        gold = json.loads(g.read_text())
        stop = set(gold["stopwords"])
        for case in gold["cases"]:
            self.assertEqual(tokenize_v1(case["input"], stop), case["expected"], case["name"])


@unittest.skipUnless(SITE and IDX.is_dir(), "proof-slice export or 03 index not present")
class ProofSlice(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pandas as pd
        cls.pd = pd
        cls.site = Site(SITE / "data") if (SITE / "data").is_dir() else Site(SITE)

    def test_neighbours_shard_matches_parquet(self):
        nb = self.pd.read_parquet(IDX / "neighbours.parquet")
        for film in (578, 13, 77):                    # Jaws, Forrest Gump, Memento
            exp = nb[nb.tmdb_id == film].sort_values("rank")
            got = self.site.neighbours(film)
            self.assertEqual(got, list(zip(exp.neighbour_id.astype(int), exp.score_u8.astype(int),
                                           exp.src.astype(int))), film)
        # a whole shard decoded matches all of its films
        shard = film_shard(578)
        h = self.site.ix["neighbours"]["hashes"][shard]
        buf = gzip.decompress((self.site.dir / f"v1/neighbours/{shard:03d}.{h}.bin.gz").read_bytes())
        dec = binfmt.read_neighbours(buf)
        self.assertEqual(sorted(dec), sorted(int(t) for t in nb.tmdb_id.unique() if t % 512 == shard))
        self.assertEqual(binfmt.read_header(buf)["flags"] & 1, 1)

    def test_bm25_shard_matches_parquet(self):
        post = self.pd.read_parquet(IDX / "bm25" / "postings.parquet")
        terms = self.pd.read_parquet(IDX / "bm25" / "terms.parquet").set_index("term")
        for w in ("shark", "memory", "wife", "village"):
            df, docs, tfs = self.site.postings(w)
            p = post[post.term == w].sort_values("doc")
            self.assertEqual(df, int(terms.loc[w, "df"]))
            self.assertEqual(docs, p.doc.astype(int).tolist())
            self.assertEqual(tfs, p.tf.astype(int).tolist())
        self.assertIsNone(self.site.postings("zzzznotaterm"))

    def test_golden_bm25_from_shards_only(self):
        g = json.loads(GOLDEN.read_text())
        for q in g["queries"]:
            res = self.site.search(q["query"])
            self.assertEqual([r[0] for r in res[:5]], [e["tmdb_id"] for e in q["top5"]], q["query"])
            for r, e in zip(res, q["top5"]):
                self.assertLessEqual(abs(r[1] - e["score"]), g["score_tolerance"])
            self.assertEqual(len(res), q["n_scored"])

    def test_films_against_corpus_spot(self):
        import pyarrow.parquet as pq
        t = pq.read_table(ROOT / "data/corpus/proof-s5000/corpus.parquet",
                          columns=["id", "title", "original_language", "overview", "text_md5",
                                   "poster_path"]).to_pylist()
        by = {r["id"]: r for r in t}
        for film in (13, 77, 578):
            rec = self.site.film(film)
            self.assertEqual(rec["t"], by[film]["title"])
            self.assertEqual(rec["l"], by[film]["original_language"])
            self.assertTrue(by[film]["overview"].startswith(rec["x"]))
            self.assertEqual(rec["m"], by[film]["text_md5"][:8])
            self.assertNotIn("vote_count", rec)
            self.assertEqual(rec.get("p"), by[film]["poster_path"])
        self.assertEqual(self.site.ix["films"]["format_version"], 2)
        nulls = [r["id"] for r in t if not r["poster_path"]][:3]
        for film in nulls:
            self.assertNotIn("p", self.site.film(film))
        longest = max(t, key=lambda r: len(r["overview"]))
        x = self.site.film(longest["id"])["x"]
        self.assertTrue(len(x) <= 600 and len(longest["overview"]) > 600)

    def test_validator_catches_tampering(self):
        from storyforensics.export.validate import validate
        with tempfile.TemporaryDirectory() as d:
            tree = Path(d) / "t"
            shutil.copytree(self.site.dir, tree)
            f = next((tree / "v1" / "films").glob("066.*.json.gz"))
            recs = json.loads(gzip.decompress(f.read_bytes()))
            recs[0]["vote_count"] = 1
            f.write_bytes(gz(json.dumps(recs).encode()))
            rep = validate(ROOT, "proof-s5000", tree, determinism=False)
            failed = {c["id"] for c in rep.checks if not c["ok"]}
            self.assertFalse(rep.ok)
            self.assertTrue(any(c.startswith("E7 audit bytes") for c in failed), failed)
            self.assertTrue(any(c.startswith("E1 films keys") for c in failed), failed)
            self.assertTrue(any(c.startswith("E2/E3 no denied keys") for c in failed), failed)


if __name__ == "__main__":
    unittest.main()
