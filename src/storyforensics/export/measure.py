"""Byte accounting for an exported tree: per kind, largest file, cold first film page, typical BM25 query. Owner: 07."""
from __future__ import annotations

import gzip
import json
import statistics
from pathlib import Path

from .jsonfmt import film_shard, term_shard
from .reader import Site, tokenize_v1


def _sizes(tree: Path, rels: list[str]) -> dict:
    stored = raw = 0
    for r in rels:
        b = (tree / r).read_bytes()
        stored += len(b)
        raw += len(gzip.decompress(b)) if r.endswith(".gz") else len(b)
    return {"files": len(rels), "stored": stored, "raw": raw}


def measure(tree: Path, film_id: int = 578, query: str = "shark beach town") -> dict:
    tree = Path(tree)
    files = sorted(p.relative_to(tree).as_posix() for p in tree.rglob("*") if p.is_file())
    kinds: dict[str, list] = {}
    for r in files:
        kinds.setdefault("manifest" if r == "manifest.json" else r.split("/")[1], []).append(r)
    per_kind = {k: _sizes(tree, v) for k, v in sorted(kinds.items())}
    total = _sizes(tree, files)
    largest = max(files, key=lambda r: (tree / r).stat().st_size)

    site = Site(tree)
    man = site.manifest
    base = ["manifest.json", man["kinds"]["films"]["index"], man["kinds"]["neighbours"]["index"],
            man["kinds"]["cards"]["file"], man["kinds"]["lookup"]["genres"]]

    def shard(kind, i):
        return site._shard_rel(kind, i)

    page = base + [shard("films", film_shard(film_id)), shard("neighbours", film_shard(film_id))]
    per_page = []
    for i in range(512):
        rels = [shard("films", i), shard("neighbours", i)]
        if all(rels):
            per_page.append(_sizes(tree, rels)["stored"])
    ix = site.ix["bm25"]
    terms = tokenize_v1(query, set(ix["stopwords"]))
    q = [man["kinds"]["bm25"]["index"], ix["docs"]] + [r for r in (shard("bm25", term_shard(w)) for w in terms) if r]
    term_files = [(tree / r).stat().st_size for i, h in enumerate(ix["hashes"]) if h
                  for r in [shard("bm25", i)]]
    return {
        "per_kind": per_kind, "total": total, "largest": [largest, (tree / largest).stat().st_size],
        "first_film_page": {"film": film_id, "files": page, **_sizes(tree, page),
                            "films+neighbours shard pair stored bytes median/max over 512 shards":
                                [statistics.median(per_page), max(per_page)]},
        "bm25_query": {"query": query, "terms": terms, "files": q, **_sizes(tree, q),
                       "term shard stored bytes median/max": [statistics.median(term_files), max(term_files)],
                       "note": "cards (titles for results) is shared with the film page and cached"},
    }


if __name__ == "__main__":
    import sys
    print(json.dumps(measure(Path(sys.argv[1])), indent=1))
