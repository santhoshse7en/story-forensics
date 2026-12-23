"""Reference reader for an exported data tree: reads only the published files, as the browser would. Owner: 07.

Used by S9 (round trip) and the unit tests; 08's JS reader must give the same answers.
"""
from __future__ import annotations

import gzip
import json
import math
import re
import unicodedata
from pathlib import Path

from . import binfmt, titles as tix
from .jsonfmt import film_shard, shard_stem, term_shard

_TOKEN = re.compile(r"[a-z0-9]+")


def tokenize_v1(text: str, stopwords: set[str]) -> list[str]:
    """03's tokenizer v1: NFC, lowercase A-Z only, runs of [a-z0-9], drop len < 3 and stopwords, no stemming."""
    s = unicodedata.normalize("NFC", text)
    s = "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in s)
    return [t for t in _TOKEN.findall(s) if len(t) >= 3 and t not in stopwords]


class Site:
    def __init__(self, data_dir: Path):
        self.dir = Path(data_dir)
        self.fetched: list[str] = []          # every file read, for byte accounting
        self.manifest = self._json("manifest.json")
        k = self.manifest["kinds"]
        self.ix = {name: self._json(k[name]["index"]) for name in ("films", "neighbours", "bm25", "labels", "poollabels")
                   if name in k}
        self.schema = self.manifest["schema_version"]
        self._docs = None
        self._tix = None

    # -- raw access -------------------------------------------------------------------------------
    def _bytes(self, rel: str) -> bytes:
        self.fetched.append(rel)
        b = (self.dir / rel).read_bytes()
        return gzip.decompress(b) if rel.endswith(".gz") else b

    def _json(self, rel: str):
        return json.loads(self._bytes(rel))

    def _shard_rel(self, kind: str, shard: int) -> str | None:
        """<dir of the kind index>/<shard zero-padded to len(str(shards - 1))>.<h16>.<ext> (as 08's store.js)."""
        ix = self.ix[kind]
        h = ix["hashes"][shard]
        if h is None:
            return None
        ext = "json.gz" if kind in ("films", "labels", "poollabels") else "bin.gz"
        d = self.manifest["kinds"][kind]["index"].rsplit("/", 1)[0]
        return f"{d}/{shard_stem(shard, ix['shards'])}.{h}.{ext}"

    # -- per film ---------------------------------------------------------------------------------
    def film(self, tmdb_id: int) -> dict | None:
        rel = self._shard_rel("films", film_shard(tmdb_id, self.ix["films"]["shards"]))
        if rel is None:
            return None
        return next((r for r in self._json(rel) if r["id"] == tmdb_id), None)

    def neighbours(self, tmdb_id: int):
        rel = self._shard_rel("neighbours", film_shard(tmdb_id, self.ix["neighbours"]["shards"]))
        return None if rel is None else binfmt.lookup_neighbours(self._bytes(rel), tmdb_id)

    def label(self, tmdb_id: int, kind: str = "labels") -> dict | None:
        """Labels row (schema 2, P2B): {"id","t","y","l","p","tr"} from the labels shard tmdb_id mod shards;
        kind="poollabels": {"id","t","y","l"} of a pool film (neighbour rows)."""
        rel = self._shard_rel(kind, film_shard(tmdb_id, self.ix[kind]["shards"]))
        if rel is None:
            return None
        obj = self._json(rel)
        try:
            j = obj["id"].index(tmdb_id)
        except ValueError:
            return None
        return {k: obj[k][j] for k in obj}

    def in_pool(self, rec: dict) -> bool:
        return rec["tr"] in self.ix["films"].get("pool_tiers", ["dense", "dense_dna"])

    # -- titles (schema 2) --------------------------------------------------------------------------
    def titles_index(self) -> dict:
        if self._tix is None:
            self._tix = self._json(self.manifest["kinds"]["titles"]["index"])
            self._tix["_los"] = [lo for lo, _, _ in self._tix["leaves"]]
        return self._tix

    def title_leaf_rel(self, k: int) -> str:
        t = self.titles_index()
        d = self.manifest["kinds"]["titles"]["index"].rsplit("/", 1)[0]
        return f"{d}/{shard_stem(k, len(t['leaves']))}.{t['leaves'][k][1]}.json.gz"

    def title_search(self, query: str, limit: int = 20, max_leaves: int = 2) -> dict:
        """Prefix search: normalise, read the first `max_leaves` leaves of the query's key range, keep films with a
        key starting with the query. Rank: exact key first, then year (newest first, unknown last), then id.
        `partial` is true when the range spans more leaves than were read (the reader should ask for more text)."""
        t = self.titles_index()
        q = tix.norm(query)
        ks = tix.find_leaves(q, t["_los"])
        hits = {}
        for k in ks[:max_leaves]:
            obj = self._json(self.title_leaf_rel(k))
            for j, i in enumerate(obj["id"]):
                keys = tix.keys_of(obj["t"][j], obj["ot"][j])
                if any(key.startswith(q) for key in keys):
                    y = obj["y"][j]
                    hits[i] = (0 if q in keys else 1, y is None, -(y or 0), i, obj["t"][j], y)
        res = sorted(hits.values())
        return {"leaves": ks, "partial": len(ks) > max_leaves, "matched": len(res),
                "results": [{"id": h[3], "t": h[4], "y": h[5]} for h in res[:limit]]}

    def cards(self) -> dict:
        return self._json(self.manifest["kinds"]["cards"]["file"])     # schema 1 only

    # -- bm25 ---------------------------------------------------------------------------------------
    def bm25_format(self) -> int:
        return self.ix["bm25"]["format_version"]

    def docs(self) -> list[tuple[int, int]]:
        """bm25 format 1 only (docs file)."""
        if self._docs is None:
            self._docs = binfmt.read_bm25_docs(self._bytes(self.ix["bm25"]["docs"]))
        return self._docs

    def postings(self, term: str):
        rel = self._shard_rel("bm25", term_shard(term, self.ix["bm25"]["shards"]))
        if rel is None:
            return None
        return binfmt.read_bm25_shard(self._bytes(rel)).get(term)

    def search(self, query: str) -> list[tuple[int, float]]:
        ix = self.ix["bm25"]
        terms = sorted(set(tokenize_v1(query, set(ix["stopwords"]))))
        if not terms:
            return []
        v2 = self.bm25_format() == 2      # format 2: postings carry (tmdb_id, tf, dl); no docs file is read
        docs = None if v2 else self.docs()
        n, avgdl, k1, b = ix["N"], ix["avgdl"], ix["k1"], ix["b"]
        scores: dict[int, float] = {}
        for w in terms:
            p = self.postings(w)
            if p is None:
                continue
            if v2:
                df, keys, tfs, dls = p
            else:
                df, keys, tfs = p
                dls = [docs[d][1] for d in keys]
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            for d, tf, dl in zip(keys, tfs, dls):
                scores[d] = scores.get(d, 0.0) + idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl))
        res = [(d if v2 else docs[d][0], s) for d, s in scores.items() if s > 0]
        res.sort(key=lambda x: (-x[1], x[0]))
        return res
