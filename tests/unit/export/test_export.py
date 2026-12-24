"""Unit tests for src/storyforensics/export (owner 07). Run from the repo root:

    PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src <python> -m unittest tests/unit/export/test_export.py -v

The format tests are synthetic. The proof-slice tests need data/site/<build_id>/ (gitignored) and 03's parquet
inputs; they are skipped when those are absent.
"""
from __future__ import annotations

import gzip
import json
import math
import os
import shutil
import tempfile
import unittest
from pathlib import Path

from storyforensics.export import binfmt, titles as tix
from storyforensics.export.jsonfmt import cut_overview, dumps, film_shard, gz, h16, shard_stem, shard_width, term_shard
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


def _current_site_v2(slice_name="proof-s50000"):
    try:
        from storyforensics.export.build import Inputs, build_identity
        d = ROOT / "data" / "site" / build_identity(Inputs(ROOT, slice_name))["build_id"]
        return d if d.is_dir() else None
    except (FileNotFoundError, KeyError):
        return None


# 50K slice under test: SF_TEST_SLICE50=proof-s50000-2026-12-22 runs the same tests on the 2026-12-22 snapshot build.
SLICE50 = os.environ.get("SF_TEST_SLICE50", "proof-s50000")
# (pool films, bm25 N) per slice: 02/03 manifests (P2A-02, P2A-03; SNAPSHOT_2026-12-22, P2A_SNAPSHOT_REGRESSION).
EXPECT50 = {"proof-s50000": (11485, 40478), "proof-s50000-2026-12-22": (11472, 40472)}[SLICE50]
SITE50 = _current_site_v2(SLICE50)
IDX50 = ROOT / "data" / "index" / SLICE50
GOLDEN50 = ROOT / "experiments" / "retrieval" / "p1s" / "golden" / f"bm25_{SLICE50.replace('-', '_')}.json"
TITLE_GOLDEN = Path(__file__).resolve().parent / "golden" / "title_norm_v1.json"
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

    def test_bm25_v2_roundtrip_and_layout(self):
        """Format 2 (backend.md 2.9): per term df, then tmdb_id gaps, then u8 tfs, then varint doc lengths."""
        terms = [("caf", [2, 300, 1887664], [1, 2, 300], [5, 200, 127]), ("zebra", [7], [1], [128])]
        buf = binfmt.write_bm25_shard_v2(12, terms)
        self.assertEqual(binfmt.read_header(buf), {"kind": 2, "format_version": 2, "flags": 0, "count": 2,
                                                   "shard": 12})
        self.assertEqual(binfmt.read_bm25_shard(buf), {"caf": (3, [2, 300, 1887664], [1, 2, 255], [5, 200, 127]),
                                                       "zebra": (1, [7], [1], [128])})
        body = buf[16:]
        exp = (b"caf\x00\x03" + b"\x02" + binfmt.varint(298) + binfmt.varint(1887364) + bytes([1, 2, 255])
               + b"\x05" + binfmt.varint(200) + b"\x7f" + b"zebra\x00\x01\x07\x01" + binfmt.varint(128))
        self.assertEqual(body, exp)
        with self.assertRaises(ValueError):
            binfmt.write_bm25_shard_v2(0, [("x", [5, 5], [1, 1], [1, 1])])     # ids must strictly ascend
        with self.assertRaises(ValueError):
            binfmt.write_bm25_shard_v2(0, [("x", [5], [1], [])])               # ragged columns

    def test_labels_obj(self):
        from storyforensics.export.build import LABEL_KEYS, label_of, labels_obj
        a = {"id": 9, "t": "B", "l": "en", "x": "", "m": "0", "tr": "none"}
        b = {"id": 2, "t": "A", "y": 1999, "l": "fr", "x": "y", "m": "1", "tr": "dense", "p": "/a.jpg"}
        self.assertEqual(labels_obj([label_of(a), label_of(b)]),
                         {"id": [2, 9], "t": ["A", "B"], "y": [1999, None], "l": ["fr", "en"],
                          "p": ["/a.jpg", None], "tr": ["dense", "none"]})
        self.assertEqual(LABEL_KEYS, ["id", "t", "y", "l", "p", "tr"])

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

    def test_shard_width_and_params(self):
        self.assertEqual([shard_width(n) for n in (512, 4096, 84, 21, 160, 2048, 10, 11)], [3, 4, 2, 2, 3, 4, 1, 2])
        self.assertEqual(shard_stem(7, 84), "07")
        self.assertEqual(film_shard(578, 84), 578 % 84)
        self.assertEqual(term_shard("shark", 160), __import__("zlib").crc32(b"shark") % 160)
        from storyforensics.export.build import FULL_V2, PROFILES, V1
        self.assertEqual((V1.schema, V1.films_mod, V1.nb_mod, V1.bm25_shards), (1, 512, 512, 4096))
        self.assertEqual((FULL_V2.films_mod, FULL_V2.nb_mod, FULL_V2.bm25_shards, FULL_V2.labels_mod,
                          FULL_V2.pool_labels_mod), (2048, 512, 4096, 2048, 512))
        self.assertEqual((V1.labels_mod, V1.pool_labels_mod), (0, 0))
        self.assertEqual(PROFILES["proof-s50000"].pool_labels_mod, round(512 * 11485 / 279624))
        self.assertEqual(PROFILES["proof-s50000"].films_mod, round(2048 * 50000 / 1219849))
        self.assertEqual(PROFILES["proof-s50000"].bm25_shards, round(4096 * 1006939 / 25.8e6))
        self.assertEqual(PROFILES["proof-s50000"].labels_mod, PROFILES["proof-s50000"].films_mod)
        self.assertEqual(PROFILES["proof-s50000-2026-12-22"].pool_labels_mod, round(512 * 11472 / 280123))
        self.assertEqual(PROFILES["proof-s50000-2026-12-22"].films_mod, round(2048 * 50000 / 1222899))
        self.assertEqual(PROFILES["proof-s50000-2026-12-22"], PROFILES["proof-s50000"])

    def test_title_norm_golden(self):
        g = json.loads(TITLE_GOLDEN.read_text())
        self.assertEqual(g["norm"], tix.NORM_VERSION)
        self.assertEqual(g["articles"], list(tix.ARTICLES))
        for c in g["cases"]:
            self.assertEqual(tix.norm(c["input"]), c["norm"], c["input"])
            self.assertEqual(tix.keys_of(c["input"], None), c["keys"], c["input"])
        for c in g["film_keys"]:
            self.assertEqual(tix.keys_of(c["title"], c["original_title"]), c["keys"])
        for c in g["find_leaves"]["queries"]:
            self.assertEqual(tix.find_leaves(c["q"], g["find_leaves"]["los"]), c["leaves"], c["q"])

    def test_title_leaves_synthetic(self):
        import random
        rnd = random.Random(7)
        words = ["the", "a", "love", "night", "dark", "city", "la", "story", "blue", "x", "七人", "die"]
        films = [{"id": i, "t": " ".join(rnd.choice(words) for _ in range(rnd.randint(1, 4))),
                  "ot": rnd.choice([None, "Le " + str(i)]), "y": rnd.choice([None, 1990 + i % 30])}
                 for i in range(1, 3000)]
        cap = 4000
        leaves, oversize = tix.build_leaves(films, cap)
        los = [lo for lo, _ in leaves]
        self.assertEqual(los[0], "")
        self.assertEqual(los, sorted(los))
        self.assertEqual(len(set(los)), len(los))
        for lo, members in leaves:
            if lo not in oversize:
                self.assertLessEqual(len(gz(dumps(tix.leaf_obj(members)))), cap)
        held = [{f["id"] for f in m} for _, m in leaves]
        for f in films:
            for k in tix.keys_of(f["t"], f["ot"]):
                ks = tix.find_leaves(k, los)
                self.assertTrue(any(f["id"] in held[j] for j in ks), k)
                for n in range(1, len(k)):            # every typed prefix reaches the film too
                    self.assertTrue(any(f["id"] in held[j] for j in tix.find_leaves(k[:n], los)), (k, n))
        obj = tix.leaf_obj([{"id": 2, "t": "A", "ot": "A", "y": None}, {"id": 1, "t": "B", "ot": "C", "y": 2000}])
        self.assertEqual(obj, {"id": [1, 2], "t": ["B", "A"], "ot": ["C", None], "y": [2000, None]})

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


@unittest.skipUnless(SITE50 and IDX50.is_dir(), f"{SLICE50} export or 03 index not present")
class P2A50K(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import pyarrow.parquet as pq
        cls.site = Site(SITE50)
        cls.corpus = {r["id"]: r for r in pq.read_table(
            ROOT / "data" / "corpus" / SLICE50 / "corpus.parquet",
            columns=["id", "title", "original_title", "year", "overview", "poster_path", "in_pool", "tier"]).to_pylist()}

    def test_manifest_schema2_partition(self):
        m = self.site.manifest
        self.assertEqual(m["schema_version"], 2)
        self.assertEqual((m["partition"]["films_mod"], m["partition"]["nb_mod"], m["partition"]["bm25_shards"],
                          m["partition"]["labels_mod"], m["partition"]["pool_labels_mod"]), (84, 21, 160, 84, 21))
        self.assertEqual(m["kinds"]["poollabels"]["format_version"], 1)
        self.assertEqual(m["counts"]["poollabels"], EXPECT50[0])
        self.assertNotIn("cards", m["kinds"])
        self.assertEqual(m["kinds"]["labels"]["format_version"], 1)
        self.assertEqual(m["kinds"]["bm25"]["format_version"], 2)
        self.assertNotIn("docs", self.site.ix["bm25"])
        self.assertEqual(m["partition"]["full_scale"]["films_mod"], 2048)
        self.assertEqual(self.site.ix["films"]["shards"], 84)
        self.assertEqual(m["counts"]["published_films"], 50000)
        self.assertEqual(m["counts"]["pool_films"], EXPECT50[0])
        self.assertEqual(self.site.ix["bm25"]["N"], EXPECT50[1])
        self.assertTrue(m["kinds"]["films"]["index"].startswith("v2/films/index."))
        self.assertIs(m["public"], False)
        self.assertIs(m["test_only"], True)

    def test_pool_and_nonpool_films(self):
        n_pool = n_non = 0
        for i, r in list(self.corpus.items())[::997]:
            rec = self.site.film(i)
            self.assertEqual(rec["t"], r["title"])
            self.assertEqual(self.site.in_pool(rec), bool(r["in_pool"]))
            self.assertTrue((r["overview"] or "").startswith(rec["x"]))
            self.assertEqual(rec.get("p"), r["poster_path"] or None)
            nb = self.site.neighbours(i)
            if r["in_pool"]:
                n_pool += 1
                self.assertEqual(len(nb), 50)
            else:
                n_non += 1
                self.assertIsNone(nb)
        self.assertGreater(n_pool, 0)
        self.assertGreater(n_non, 0)
        self.assertEqual(self.site.film(1859725)["x"], "")   # overview quotes an IMDb id: withheld

    def test_title_search(self):
        for q in ("godfather", "The Godf", "the godfather"):
            res = self.site.title_search(q)
            self.assertIn(238, [r["id"] for r in res["results"]], q)
        for i, r in list(self.corpus.items())[::1999]:
            res = self.site.title_search(r["title"], limit=10_000, max_leaves=99)
            self.assertIn(i, [x["id"] for x in res["results"]], r["title"])
        self.assertEqual(self.site.title_search("")["results"], [])

    def test_golden_bm25_s50000_from_shards_only(self):
        g = json.loads(GOLDEN50.read_text())
        for q in g["queries"]:
            res = self.site.search(q["query"])
            self.assertEqual([r[0] for r in res[:5]], [e["tmdb_id"] for e in q["top5"]], q["query"])
            for r, e in zip(res, q["top5"]):
                self.assertLessEqual(abs(r[1] - e["score"]), g["score_tolerance"])
            self.assertEqual(len(res), q["n_scored"])

    def test_labels_match_corpus(self):
        for i, r in list(self.corpus.items())[::499]:
            lab = self.site.label(i)
            self.assertEqual((lab["id"], lab["t"], lab["y"], lab["p"]), (i, r["title"], r["year"], r["poster_path"] or None))
            self.assertEqual(lab["tr"], r["tier"])
            self.assertEqual(lab["tr"] in self.site.ix["labels"]["pool_tiers"], bool(r["in_pool"]))
            rec = self.site.film(i)
            self.assertEqual((lab["t"], lab["y"], lab["l"], lab["p"], lab["tr"]),
                             (rec["t"], rec.get("y"), rec["l"], rec.get("p"), rec["tr"]))
        self.assertIsNone(self.site.label(3))                   # not a published id

    def test_poollabels_title_every_neighbour(self):
        """Option B2: every neighbour row of a pool film is titled from poollabels (t, y, l = films record)."""
        s = Site(SITE50)
        for film in (578, 238):
            for nid, _, _ in s.neighbours(film):
                pl = s.label(nid, "poollabels")
                rec = s.film(nid)
                self.assertEqual(pl, {"id": nid, "t": rec["t"], "y": rec.get("y"), "l": rec["l"]})
        nonpool = next(i for i, r in self.corpus.items() if not r["in_pool"])
        self.assertIsNone(s.label(nonpool, "poollabels"))

    def test_bm25_v2_needs_no_docs_file(self):
        """A cold query reads only the bm25 index and the query terms' shards (format 2)."""
        s = Site(SITE50)
        s.fetched.clear()
        res = s.search("shark beach town")
        self.assertTrue(res and all(f.startswith("v2/bm25/") and "docs" not in f for f in s.fetched), s.fetched)
        self.assertLessEqual(len(s.fetched), 3)
        df, ids, tfs, dls = s.postings("shark")
        self.assertEqual(ids, sorted(set(ids)))
        self.assertTrue(set(ids) <= set(self.corpus))
        self.assertTrue(all(len(self.corpus[i]["overview"] or "") >= 40 for i in ids))

    def test_validator_catches_labels_tampering(self):
        from storyforensics.export.validate import validate
        with tempfile.TemporaryDirectory() as d:
            tree = Path(d) / "t"
            shutil.copytree(self.site.dir, tree)
            files = sorted((tree / "v2" / "labels").glob("0*.json.gz"))
            obj = json.loads(gzip.decompress(files[3].read_bytes()))
            obj["t"][0] = obj["t"][0] + " (changed)"            # value tamper -> L2
            files[3].write_bytes(gz(dumps(obj)))
            obj = json.loads(gzip.decompress(files[5].read_bytes()))
            obj["x"] = [""] * len(obj["id"])                    # extra key -> E1, L1
            files[5].write_bytes(gz(dumps(obj)))
            g = sorted((tree / "v2" / "poollabels").glob("*.json.gz"))[2]
            obj = json.loads(gzip.decompress(g.read_bytes()))
            obj["y"][0] = 1800                                  # value tamper -> PL2
            g.write_bytes(gz(dumps(obj)))
            rep = validate(ROOT, SLICE50, tree, determinism=False)
            failed = {c["id"] for c in rep.checks if not c["ok"]}
            self.assertFalse(rep.ok)
            for prefix in ("E7 audit bytes", "E1 labels keys", "L1 labels", "L2 labels", "PL2 poollabels"):
                self.assertTrue(any(c.startswith(prefix) for c in failed), (prefix, failed))

    def test_validator_catches_title_tampering(self):
        from storyforensics.export.validate import validate
        with tempfile.TemporaryDirectory() as d:
            tree = Path(d) / "t"
            shutil.copytree(self.site.dir, tree)
            f = sorted((tree / "v2" / "titles").glob("0*.json.gz"))[1]
            obj = json.loads(gzip.decompress(f.read_bytes()))
            obj["vote_count"] = [1] * len(obj["id"])
            f.write_bytes(gz(json.dumps(obj).encode()))
            rep = validate(ROOT, SLICE50, tree, determinism=False)
            failed = {c["id"] for c in rep.checks if not c["ok"]}
            self.assertFalse(rep.ok)
            self.assertTrue(any(c.startswith("E7 audit bytes") for c in failed), failed)
            self.assertTrue(any(c.startswith("E1 titles keys") for c in failed), failed)
            self.assertTrue(any(c.startswith("E2/E3 no denied keys") for c in failed), failed)


if __name__ == "__main__":
    unittest.main()
