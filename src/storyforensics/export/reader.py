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

from . import binfmt
from .jsonfmt import film_shard, term_shard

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
        self.ix = {name: self._json(k[name]["index"]) for name in ("films", "neighbours", "bm25")}
        self._docs = None

    # -- raw access -------------------------------------------------------------------------------
    def _bytes(self, rel: str) -> bytes:
        self.fetched.append(rel)
        b = (self.dir / rel).read_bytes()
        return gzip.decompress(b) if rel.endswith(".gz") else b

    def _json(self, rel: str):
        return json.loads(self._bytes(rel))

    def _shard_rel(self, kind: str, shard: int) -> str | None:
        ix = self.ix[kind]
        h = ix["hashes"][shard]
        if h is None:
            return None
        width = 4 if kind == "bm25" else 3
        ext = "json.gz" if kind == "films" else "bin.gz"
        return f"v1/{kind}/{shard:0{width}d}.{h}.{ext}"

    # -- per film ---------------------------------------------------------------------------------
    def film(self, tmdb_id: int) -> dict | None:
        rel = self._shard_rel("films", film_shard(tmdb_id))
        if rel is None:
            return None
        return next((r for r in self._json(rel) if r["id"] == tmdb_id), None)

    def neighbours(self, tmdb_id: int):
        rel = self._shard_rel("neighbours", film_shard(tmdb_id))
        return None if rel is None else binfmt.lookup_neighbours(self._bytes(rel), tmdb_id)

    def cards(self) -> dict:
        return self._json(self.manifest["kinds"]["cards"]["file"])

    # -- bm25 ---------------------------------------------------------------------------------------
    def docs(self) -> list[tuple[int, int]]:
        if self._docs is None:
            self._docs = binfmt.read_bm25_docs(self._bytes(self.ix["bm25"]["docs"]))
        return self._docs

    def postings(self, term: str):
        rel = self._shard_rel("bm25", term_shard(term))
        if rel is None:
            return None
        return binfmt.read_bm25_shard(self._bytes(rel)).get(term)

    def search(self, query: str) -> list[tuple[int, float]]:
        ix = self.ix["bm25"]
        terms = sorted(set(tokenize_v1(query, set(ix["stopwords"]))))
        if not terms:
            return []
        docs = self.docs()
        n, avgdl, k1, b = ix["N"], ix["avgdl"], ix["k1"], ix["b"]
        scores: dict[int, float] = {}
        for w in terms:
            p = self.postings(w)
            if p is None:
                continue
            df, dl_ids, tfs = p
            idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
            for d, tf in zip(dl_ids, tfs):
                dl = docs[d][1]
                scores[d] = scores.get(d, 0.0) + idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl))
        res = [(docs[d][0], s) for d, s in scores.items() if s > 0]
        res.sort(key=lambda x: (-x[1], x[0]))
        return res
