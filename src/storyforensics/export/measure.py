"""Byte accounting for an exported tree: per kind, largest file, cold first film page, typical BM25 query; schema 2
adds per-record bytes, a non-pool film page, a title keystroke and a query with its result rows. Owner: 07.

Layouts: schema 2 rev 1 (P2A: cards file, bm25 docs file, titles/posters of rows from films shards) and rev 2 (P2B,
backend.md 2.9: labels shards, bm25 format 2 without a docs file). `actions` gives the same user actions for both.
"""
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
            man["kinds"]["lookup"]["genres"]] + ([man["kinds"]["cards"]["file"]] if "cards" in man["kinds"] else [])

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
    q = [man["kinds"]["bm25"]["index"]] + ([ix["docs"]] if "docs" in ix else []) + [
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
                       "note": "lists only (ids + scores); row titles: see actions"},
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
    if "docs" in ix:
        docs_rel = ix["docs"]
        out["bm25_docs_file"] = {"N": ix["N"], **_sizes(tree, [docs_rel]),
                                 "stored bytes per doc": round(_sizes(tree, [docs_rel])["stored"] / ix["N"], 3)}
    out["bm25_postings"] = {"postings": ix["postings"], "format_version": ix["format_version"],
                            "term shards stored": sum(term_files),
                            "stored bytes per posting (term shards)": round(sum(term_files) / ix["postings"], 3)}
    out["index_files"] = {k: _sizes(tree, [man["kinds"][k]["index"]]) for k in ("films", "neighbours", "bm25",
                                                                             "titles", "labels", "poollabels")
                          if k in man["kinds"]}
    if "poollabels" in man["kinds"]:
        pix = site.ix["poollabels"]
        pl_sizes = [(tree / shard("poollabels", i)).stat().st_size for i, h in enumerate(pix["hashes"]) if h]
        out["poollabels"] = {"shards": len(pl_sizes), "records": pix["records"], "shard stored bytes": _stats(pl_sizes),
                             "stored bytes per pool film": round(sum(pl_sizes) / pix["records"], 2)}
    if "labels" in man["kinds"]:
        lix = site.ix["labels"]
        lab_sizes = [(tree / shard("labels", i)).stat().st_size for i, h in enumerate(lix["hashes"]) if h]
        out["labels"] = {"shards": len(lab_sizes), "records": lix["records"], "shard stored bytes": _stats(lab_sizes),
                         "stored bytes per film": round(sum(lab_sizes) / lix["records"], 2)}
    out["actions"] = actions(tree, site, film_id=film_id, nonpool_id=nonpool_id, query=query,
                             title_query=title_query)
    return out


def actions(tree: Path, site: Site, film_id: int = 578, nonpool_id: int = 2856, query: str = "shark beach town",
            title_query: str = "the godf", rows: int = 10, title_rows: int = 6, wall_tiles: int = 18) -> dict:
    """Cold-cache data files per user action (schema 2), for either layout:
    rev 1 (cards + docs + films shards for row titles/posters) or rev 2 (labels). Stored bytes; manifest counted once
    per action where the page needs it."""
    man = site.manifest
    k = man["kinds"]
    fm = site.ix["films"]["shards"]
    has_labels = "labels" in k

    def sh(kind, i):
        return site._shard_rel(kind, film_shard(i, site.ix[kind]["shards"]))

    def labels_for(ids):          # where a row's title / year / language / poster path comes from
        if has_labels:
            return [k["labels"]["index"]] + sorted({sh("labels", i) for i in ids})
        return [k["films"]["index"]] + sorted({sh("films", i) for i in ids})

    def uniq(rels):
        return list(dict.fromkeys(rels))

    out = {}
    nb = site.neighbours(film_id) or []
    nb_ids = [n for n, _, _ in nb]
    page = ["manifest.json", k["films"]["index"], sh("films", film_id), k["neighbours"]["index"],
            sh("neighbours", film_id), k["lookup"]["genres"]]
    if "poollabels" in k:     # option B2: neighbour rows titled from the pool-only labels
        def nb_labels(ids):
            return [k["poollabels"]["index"]] + sorted({sh("poollabels", i) for i in ids})
        out["pool_film_page_10_rows"] = {"film": film_id, "via": "poollabels",
                                         **_sizes(tree, uniq(page + nb_labels(nb_ids[:10])))}
        out["pool_film_page_all_rows"] = {"film": film_id, "rows": len(nb_ids), "via": "poollabels",
                                          **_sizes(tree, uniq(page + nb_labels(nb_ids)))}
        out["pool_film_page_10_rows_via_labels"] = {"film": film_id,
                                                    **_sizes(tree, uniq(page + labels_for(nb_ids[:10])))}
    elif has_labels:
        out["pool_film_page_10_rows"] = {"film": film_id, **_sizes(tree, uniq(page + labels_for(nb_ids[:10])))}
        out["pool_film_page_all_rows"] = {"film": film_id, "rows": len(nb_ids),
                                          **_sizes(tree, uniq(page + labels_for(nb_ids)))}
    else:
        rels = uniq(page + [k["cards"]["file"]])
        out["pool_film_page_10_rows"] = {"film": film_id, **_sizes(tree, rels)}
        out["pool_film_page_all_rows"] = {"film": film_id, "rows": len(nb_ids), **_sizes(tree, rels)}
    out["nonpool_film_page"] = {"film": nonpool_id, **_sizes(tree, ["manifest.json", k["films"]["index"],
                                                                    sh("films", nonpool_id), k["lookup"]["genres"]])}
    res = site.title_search(title_query)
    tl = [k["titles"]["index"]] + [site.title_leaf_rel(j) for j in res["leaves"][:2]]
    out["title_keystroke"] = {"query": title_query, **_sizes(tree, tl)}
    out[f"title_keystroke_with_{title_rows}_posters"] = {
        "query": title_query, **_sizes(tree, uniq(tl + labels_for([r["id"] for r in res["results"][:title_rows]])))}
    ix = site.ix["bm25"]
    terms = tokenize_v1(query, set(ix["stopwords"]))
    q = [k["bm25"]["index"]] + ([ix["docs"]] if "docs" in ix else []) + [
        r for r in (site._shard_rel("bm25", term_shard(w, ix["shards"])) for w in terms) if r]
    hits = [i for i, _ in site.search(query)][:rows]
    out["bm25_query_list"] = {"query": query, **_sizes(tree, q)}
    out[f"bm25_query_with_{rows}_row_labels"] = {"query": query, "top": hits,
                                                 **_sizes(tree, uniq(q + labels_for(hits)))}
    # Explore first screen, data only: rev 1 = cards + films shards of the first wall tiles (pool films in id order,
    # as a stand-in for 08's wall order); rev 2 = labels index + labels shard 0 (its pool films are the first page).
    if has_labels:
        first = site._json(sh("labels", 0)) if site.ix["labels"]["hashes"][0] else {"id": []}
        pool_tiles = [i for i, tr in zip(first["id"], first["tr"]) if tr in site.ix["labels"]["pool_tiers"]]
        rels = ["manifest.json", k["labels"]["index"], sh("labels", 0)]
        out["explore_first_screen"] = {"tiles_available": len(pool_tiles), **_sizes(tree, rels)}
    else:
        cards = site.cards()
        tiles = cards["id"][:wall_tiles]
        rels = uniq(["manifest.json", k["cards"]["file"]] + labels_for(tiles))
        out["explore_first_screen"] = {"tiles": len(tiles), **_sizes(tree, rels)}
    return out


if __name__ == "__main__":
    import sys
    print(json.dumps(measure(Path(sys.argv[1])), indent=1))
