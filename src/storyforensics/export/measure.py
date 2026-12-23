"""Byte accounting for an exported tree: per kind, largest file, cold first film page, typical BM25 query; schema 2
adds per-record bytes, a non-pool film page, a title keystroke and a query with its result rows. Owner: 07."""
from __future__ import annotations

import gzip
import json
import statistics
from pathlib import Path

from .jsonfmt import dumps, film_shard, term_shard
from .reader import Site, tokenize_v1


def _sizes(tree: Path, rels: list[str]) -> dict:
    stored = raw = 0
    for r in rels:
        b = (tree / r).read_bytes()
        stored += len(b)
        raw += len(gzip.decompress(b)) if r.endswith(".gz") else len(b)
    return {"files": len(rels), "stored": stored, "raw": raw}


def _p95(xs):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1))))]


def _stats(xs) -> dict:
    return {"n": len(xs), "mean": round(statistics.fmean(xs), 1), "median": statistics.median(xs),
            "p95": _p95(xs), "min": min(xs), "max": max(xs)}


def measure(tree: Path, film_id: int = 578, query: str = "shark beach town", nonpool_id: int | None = None,
            title_query: str = "the godf", result_rows: int = 20) -> dict:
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
    fm, nm = site.ix["films"]["shards"], site.ix["neighbours"]["shards"]
    base = ["manifest.json", man["kinds"]["films"]["index"], man["kinds"]["neighbours"]["index"],
            man["kinds"]["cards"]["file"], man["kinds"]["lookup"]["genres"]]

    def shard(kind, i):
        return site._shard_rel(kind, i)

    page = base + [shard("films", film_shard(film_id, fm)), shard("neighbours", film_shard(film_id, nm))]
    per_page = []
    for i in range(max(fm, nm)):
        rels = [shard("films", i % fm), shard("neighbours", i % nm)]
        if all(rels):
            per_page.append(_sizes(tree, rels)["stored"])
    ix = site.ix["bm25"]
    terms = tokenize_v1(query, set(ix["stopwords"]))
    q = [man["kinds"]["bm25"]["index"], ix["docs"]] + [
        r for r in (shard("bm25", term_shard(w, ix["shards"])) for w in terms) if r]
    term_files = [(tree / shard("bm25", i)).stat().st_size for i, h in enumerate(ix["hashes"]) if h]
    out = {
        "schema_version": man["schema_version"], "partition": man.get("partition"),
        "per_kind": per_kind, "total": total, "largest": [largest, (tree / largest).stat().st_size],
        "first_film_page": {"film": film_id, "files": page, **_sizes(tree, page),
                            f"films+neighbours shard pair stored bytes median/max over {max(fm, nm)} pairs":
                                [statistics.median(per_page), max(per_page)]},
        "bm25_query": {"query": query, "terms": terms, "files": q, **_sizes(tree, q),
                       "term shard stored bytes": _stats(term_files),
                       "note": "cards (titles for results) is shared with the film page and cached"},
    }
    if man["schema_version"] == 1:
        return out

    # ---- schema 2 extras -------------------------------------------------------------------------
    fix = site.ix["films"]
    shard_rels = [shard("films", i) for i, h in enumerate(fix["hashes"]) if h]
    per_shard_bpf, rec_raw, rec_gz_share, shard_stored, shard_n = [], [], [], [], []
    for rel in shard_rels:
        b = (tree / rel).read_bytes()
        recs = json.loads(gzip.decompress(b))
        ratio = len(b) / len(gzip.decompress(b))
        per_shard_bpf.append(len(b) / len(recs))
        shard_stored.append(len(b))
        shard_n.append(len(recs))
        for r in recs:
            raw = len(dumps(r)) + 1                     # + separator
            rec_raw.append(raw)
            rec_gz_share.append(raw * ratio)
    out["film_records"] = {
        "shards": len(shard_rels), "records": sum(shard_n),
        "shard stored bytes": _stats(shard_stored), "records per shard": _stats(shard_n),
        "gzip bytes per record (shard stored / records), over shards": _stats(per_shard_bpf),
        "gzip bytes per record overall (sum stored / records)": round(sum(shard_stored) / sum(shard_n), 1),
        "raw bytes per record": _stats(rec_raw),
        "gzip bytes per record apportioned (raw x shard ratio), over records":
            {k: (round(v, 1) if isinstance(v, float) else v) for k, v in _stats(rec_gz_share).items()},
    }
    if nonpool_id is None:
        nonpool_id = next(i for rel in shard_rels for r in json.loads(gzip.decompress((tree / rel).read_bytes()))
                          if not site.in_pool(r) and (i := r["id"]))
    npage = ["manifest.json", man["kinds"]["films"]["index"], shard("films", film_shard(nonpool_id, fm))]
    out["nonpool_film_page"] = {"film": nonpool_id, "files": npage, **_sizes(tree, npage),
                                "note": "a non-pool film fetches no neighbours, cards or genres beyond lookup"}
    out["first_film_page"]["note"] = "pool film: + neighbours index, neighbours shard, cards (pool), genres"

    # title keystroke: manifest is already loaded on landing; titles index + one leaf
    t = site.titles_index()
    res = site.title_search(title_query)
    tk = [man["kinds"]["titles"]["index"]] + [site.title_leaf_rel(k) for k in res["leaves"][:2]]
    leaf_sizes = [(tree / site.title_leaf_rel(k)).stat().st_size for k in range(len(t["leaves"]))]
    out["title_search"] = {"query": title_query, "leaves_in_range": len(res["leaves"]), "partial": res["partial"],
                           "matched": res["matched"], "top3": res["results"][:3], "files": tk, **_sizes(tree, tk),
                           "leaves": len(t["leaves"]), "entries": t["entries"], "keys": t["keys"],
                           "entries per film": round(t["entries"] / t["films"], 3),
                           "leaf stored bytes": _stats(leaf_sizes),
                           "stored bytes per entry": round(sum(leaf_sizes) / t["entries"], 2)}

    # bm25 query with its result rows: 08 fetches the films shard of each of the top rows (x, p, and titles of
    # non-pool results, which are not in the pool-only cards file)
    hits = site.search(query)[:result_rows]
    row_shards = sorted({shard("films", film_shard(i, fm)) for i, _ in hits})
    out["bm25_query"]["with_result_rows"] = {
        "rows": len(hits), "distinct films shards": len(row_shards),
        "non-pool rows": sum(1 for i, _ in hits if not site.in_pool(site.film(i))),
        **_sizes(tree, q + [man["kinds"]["films"]["index"]] + row_shards)}
    docs_rel = ix["docs"]
    out["bm25_docs_file"] = {"N": ix["N"], **_sizes(tree, [docs_rel]),
                             "stored bytes per doc": round(_sizes(tree, [docs_rel])["stored"] / ix["N"], 3)}
    out["index_files"] = {k: _sizes(tree, [man["kinds"][k]["index"]]) for k in ("films", "neighbours", "bm25",
                                                                             "titles")}
    return out


if __name__ == "__main__":
    import sys
    print(json.dumps(measure(Path(sys.argv[1])), indent=1))
