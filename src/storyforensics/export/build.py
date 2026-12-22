"""S8 export: corpus + BM25 + neighbours -> static data tree (backend.md 2.2-2.6). Owner: 07.

Pure transform. Reads only the declared inputs; never reads vote_count or any column not listed in CORPUS_COLUMNS.
Writes staging/<build_id>/ (manifest.json + v1/...). Same inputs -> same bytes.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import shutil
import tomllib
import subprocess
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from . import binfmt
from .jsonfmt import N_SHARDS, N_TERM_SHARDS, X_MAX, cut_overview, dumps, film_shard, gz, h16, sha256, term_shard

SCHEMA_VERSION = 1
# films 2: optional key "p" (poster path) added; backend.md 2.6 bumps format_version for a new optional key.
FORMATS = {"cards": 1, "films": 2, "neighbours": 1, "bm25": 1, "lookup": 1}
# The only corpus columns the exporter reads (E2/E3: vote_count, imdb ids never enter the export view).
CORPUS_COLUMNS = ["id", "title", "original_title", "year", "original_language", "genre_ids", "runtime",
                  "director_names", "poster_path", "overview", "text_md5", "tier", "in_pool"]
FILM_KEYS = ["id", "t", "ot", "y", "l", "g", "rt", "d", "x", "m", "tr", "p"]
ATTRIBUTION = "This product uses the TMDB API but is not endorsed or certified by TMDB."


def canon_fp(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def file_sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git_info(root: Path) -> tuple[str, bool]:
    head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True,
                          check=True).stdout.strip()
    dirty = bool(subprocess.run(["git", "-C", str(root), "status", "--porcelain"], capture_output=True, text=True,
                                check=True).stdout.strip())
    return head, dirty


class Inputs:
    """Paths of one slice's inputs (02 corpus, 03 index, 03 embed meta, 10 site.toml)."""

    def __init__(self, root: Path, slice_name: str):
        self.root = root
        self.corpus_dir = root / "data" / "corpus" / slice_name
        self.index_dir = root / "data" / "index" / slice_name
        self.site_toml = root / "config" / "site.toml"
        self.corpus_manifest = json.loads((self.corpus_dir / "manifest.json").read_text())
        self.nb_meta = json.loads((self.index_dir / "neighbours.json").read_text())
        self.bm25_meta = json.loads((self.index_dir / "bm25" / "index.json").read_text())
        embed_fp = self.nb_meta["params"]["embed_fp"]
        self.embed_meta = json.loads((root / "data" / "cache" / "embed" / embed_fp[:12] / "meta.json").read_text())
        if self.embed_meta["embed_fp"] != embed_fp:
            raise ValueError("embed meta.json fingerprint != neighbours.json embed_fp")


def build_identity(inp: Inputs) -> dict:
    """backend.md 1.3: <snapshot>-<h8>[-s<N>][-dirty]."""
    src = inp.corpus_manifest["source"]
    source_fp = canon_fp({k: src[k] for k in ("snapshot", "built_utc", "size", "mtime")})
    export_fp = canon_fp({"schema_version": SCHEMA_VERSION, "formats": FORMATS,
                          "site_toml_sha256": file_sha(inp.site_toml)})
    head, dirty = git_info(inp.root)
    sample = {"seed": inp.corpus_manifest.get("seed"), "n": inp.corpus_manifest.get("n")}
    fps = {"source_fp": source_fp, "code_commit": head, "embed_fp": inp.embed_meta["embed_fp"],
           "nb_fp": inp.nb_meta["nb_fp"], "dna_fp": None, "ev_fp": None, "export_fp": export_fp, "sample": sample}
    h8 = canon_fp(fps)[:8]
    build_id = f"{src['snapshot']}-{h8}" + (f"-s{sample['n']}" if sample["n"] else "") + ("-dirty" if dirty else "")
    return {"build_id": build_id, "snapshot_date": src["snapshot"], "built_utc": src["built_utc"],
            "code_commit": head, "dirty": dirty, "sample": sample, "fingerprints": fps}


def created_utc(root: Path, build_id: str) -> str:
    """Taken from the first S0 record of the build id, reused on reruns (backend.md 1.3)."""
    rec = root / "data" / "runs" / build_id / "s0.json"
    if rec.is_file():
        return json.loads(rec.read_text())["created_utc"]
    ts = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    rec.parent.mkdir(parents=True, exist_ok=True)
    rec.write_text(json.dumps({"build_id": build_id, "created_utc": ts}, indent=1) + "\n")
    return ts


class Tree:
    """Collects files in memory, names them by content hash, tracks per-kind sizes."""

    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.kinds: dict[str, dict] = {}

    def add(self, kind: str, stem: str, ext: str, raw: bytes, compress: bool) -> str:
        stored = gz(raw) if compress else raw
        rel = f"v1/{kind}/{stem}.{h16(stored)}.{ext}" + (".gz" if compress else "")
        if rel in self.files:
            raise ValueError(f"duplicate file {rel}")
        self.files[rel] = stored
        k = self.kinds.setdefault(kind, {"files": 0, "stored_bytes": 0, "raw_bytes": 0})
        k["files"] += 1
        k["stored_bytes"] += len(stored)
        k["raw_bytes"] += len(raw)
        return rel


def load_published(inp: Inputs) -> list[dict]:
    """Published films (in_pool), sorted by id, as plain Python values (None stays None)."""
    t = pq.read_table(inp.corpus_dir / "corpus.parquet", columns=CORPUS_COLUMNS)
    rows = [r for r in t.to_pylist() if r["in_pool"]]
    rows.sort(key=lambda r: r["id"])
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("duplicate tmdb_id in corpus")
    return rows


def poster_re(root: Path) -> re.Pattern:
    """Poster path rule from 10's config/site.toml [validate] film_p_pattern (same source as S9 and check_site)."""
    cfg = tomllib.loads((root / "config" / "site.toml").read_text())
    return re.compile(cfg["validate"]["film_p_pattern"])


def film_record(r, p_re: re.Pattern) -> tuple[dict, bool]:
    x, was_cut = cut_overview(r["overview"])
    rec = {"id": int(r["id"]), "t": r["title"]}
    if r["original_title"] and r["original_title"] != r["title"]:
        rec["ot"] = r["original_title"]
    if r["year"] is not None:
        rec["y"] = int(r["year"])
    rec["l"] = r["original_language"]
    if r["genre_ids"]:
        rec["g"] = [int(g) for g in r["genre_ids"]]
    if r["runtime"]:
        rec["rt"] = int(r["runtime"])
    if r["director_names"]:
        rec["d"] = list(r["director_names"])
    rec["x"] = x
    rec["m"] = r["text_md5"][:8]
    rec["tr"] = r["tier"]
    if r["poster_path"] and p_re.fullmatch(r["poster_path"]):
        rec["p"] = r["poster_path"]  # file name only; 08 builds the image.tmdb.org URL in code
    return rec, was_cut


def kind_index(tree: Tree, kind: str, params: dict, hashes: list) -> str:
    obj = {"kind": kind, "format_version": FORMATS[kind], **params, "hashes": hashes}
    return tree.add(kind, "index", "json", dumps(obj), compress=False)


def export(root: Path, slice_name: str, out_dir: Path, created: str | None = None) -> dict:
    inp = Inputs(root, slice_name)
    ident = build_identity(inp)
    bid = ident["build_id"]
    created = created or created_utc(root, bid)
    tree = Tree()
    films = load_published(inp)
    ids = [r["id"] for r in films]
    id_set = set(ids)

    # --- films + cards ----------------------------------------------------------------------------
    shards: dict[int, list] = {}
    n_cut, written_keys, p_re = 0, set(), poster_re(root)
    n_poster = sum(1 for r in films if r["poster_path"])
    cards = {"id": [], "t": [], "y": [], "l": []}
    for r in films:
        rec, was_cut = film_record(r, p_re)
        n_cut += was_cut
        written_keys |= rec.keys()
        shards.setdefault(film_shard(rec["id"]), []).append(rec)
        cards["id"].append(rec["id"]); cards["t"].append(rec["t"])
        cards["y"].append(rec.get("y")); cards["l"].append(rec["l"])
    film_hashes = [None] * N_SHARDS
    for s in sorted(shards):
        rel = tree.add("films", f"{s:03d}", "json", dumps(shards[s]), compress=True)
        film_hashes[s] = rel.split(".")[1]
    films_ix = kind_index(tree, "films", {"shards": N_SHARDS, "key": "tmdb_id mod 512",
                                          "pattern": "v1/films/{sss}.{h16}.json.gz", "x_max_chars": X_MAX,
                                          "x_cut": n_cut, "records": len(ids),
                                          "p_published": sum(1 for v in shards.values() for r in v if "p" in r),
                                          "p_dropped_invalid": n_poster - sum(1 for v in shards.values() for r in v if "p" in r),
                                          "p_url": "https://image.tmdb.org/t/p/{size}{p}"}, film_hashes)
    cards_rel = tree.add("cards", "cards", "json", dumps(cards), compress=True)
    written_keys |= set(cards)

    # --- neighbours -------------------------------------------------------------------------------
    nb = pd.read_parquet(inp.index_dir / "neighbours.parquet").sort_values(["tmdb_id", "rank"], kind="stable")
    with_src = "src" in nb.columns
    lists: dict[int, list] = {}
    for tid, nid, sc, src in zip(nb.tmdb_id.tolist(), nb.neighbour_id.tolist(), nb.score_u8.tolist(),
                                 nb.src.tolist() if with_src else [0] * len(nb)):
        lists.setdefault(int(tid), []).append((int(nid), int(sc), int(src)))
    nb_shards: dict[int, list] = {}
    for tid in sorted(lists):
        if tid in id_set:
            nb_shards.setdefault(film_shard(tid), []).append((tid, lists[tid]))
    nb_hashes = [None] * N_SHARDS
    for s in sorted(nb_shards):
        rel = tree.add("neighbours", f"{s:03d}", "bin",
                       binfmt.write_neighbours(s, nb_shards[s], with_src), compress=True)
        nb_hashes[s] = rel.split(".")[1]
    p = inp.nb_meta["params"]
    nb_ix = kind_index(tree, "neighbours", {
        "shards": N_SHARDS, "key": "tmdb_id mod 512", "pattern": "v1/neighbours/{sss}.{h16}.bin.gz",
        "k": p["k"], "src_present": with_src, "fusion": p["fusion"], "nb_fp": inp.nb_meta["nb_fp"],
        "score": "u8 = round(255 * fused / fused of rank 1); orders only, not a measure",
        "src_bits": {"0": "bm25", "1": "dense", "2": "reverse only", "3": "reranked"},
        "lists": sum(len(v) for v in nb_shards.values())}, nb_hashes)

    # --- bm25 -------------------------------------------------------------------------------------
    bdir = inp.index_dir / "bm25"
    docs = pd.read_parquet(bdir / "docs.parquet").sort_values("doc")
    if docs["tmdb_id"].tolist() != ids or docs["doc"].tolist() != list(range(len(ids))):
        raise ValueError("bm25 docs do not match the published films in tmdb_id order")
    docs_rel = tree.add("bm25", "docs", "bin", binfmt.write_bm25_docs(
        list(zip(docs.tmdb_id.astype(int).tolist(), docs.doc_length.astype(int).tolist()))), compress=True)
    post = pd.read_parquet(bdir / "postings.parquet")
    by_term: dict[str, tuple[list, list]] = {}
    for term, d, tf in zip(post.term.tolist(), post.doc.tolist(), post.tf.tolist()):
        e = by_term.setdefault(term, ([], []))
        e[0].append(int(d)); e[1].append(int(tf))
    term_shards: dict[int, list] = {}
    for term in sorted(by_term, key=lambda w: w.encode("utf-8")):
        dl, tl = by_term[term]
        if dl != sorted(dl):
            raise ValueError(f"postings of {term!r} not sorted by doc")
        term_shards.setdefault(term_shard(term), []).append((term, dl, tl))
    bm_hashes = [None] * N_TERM_SHARDS
    for s in sorted(term_shards):
        rel = tree.add("bm25", f"{s:04d}", "bin", binfmt.write_bm25_shard(s, term_shards[s]), compress=True)
        bm_hashes[s] = rel.split(".")[1]
    bmeta = inp.bm25_meta
    total_dl = int(docs.doc_length.astype(int).sum())
    bm_ix = kind_index(tree, "bm25", {
        "shards": N_TERM_SHARDS, "key": "crc32(term utf-8) mod 4096", "pattern": "v1/bm25/{tttt}.{h16}.bin.gz",
        "empty_shard": "hash null: no term of the index falls in this shard; do not fetch, treat as no match",
        "docs": docs_rel, "N": len(ids), "total_dl": total_dl, "avgdl": total_dl / len(ids),
        "k1": bmeta["k1"], "b": bmeta["b"], "tokenizer": bmeta["tokenizer"], "stopwords": bmeta["stopwords"],
        "terms": len(by_term), "postings": len(post), "idf": bmeta["idf"], "score": bmeta["score"]}, bm_hashes)

    # --- lookup -----------------------------------------------------------------------------------
    genres = json.loads((inp.corpus_dir / "genres.json").read_text())
    genres = {k: genres[k] for k in sorted(genres, key=int)}
    genres_rel = tree.add("lookup", "genres", "json", dumps(genres), compress=False)

    # --- audit + manifest -------------------------------------------------------------------------
    files = [{"path": rel, "bytes": len(b), "sha256": sha256(b)} for rel, b in sorted(tree.files.items())]
    totals = {"files": len(files), "bytes": sum(f["bytes"] for f in files)}
    audit = {"build_id": bid, "files": files, "totals": totals,
             "kinds": {k: tree.kinds[k] for k in sorted(tree.kinds)}}
    audit_raw = dumps(audit)
    audit_rel = f"v1/builds/{bid}.json"
    test_reasons = []
    if ident["sample"]["n"]:
        test_reasons.append(f"sample build -s{ident['sample']['n']} (backend.md 1.3: never deployed publicly)")
    if ident["dirty"]:
        test_reasons.append("dirty worktree (backend.md 1.3, E12)")
    manifest = {
        "schema_version": SCHEMA_VERSION,
        "build_id": bid,
        "snapshot_date": ident["snapshot_date"],
        "source": {"name": "tmdb", "built_utc": ident["built_utc"]},
        "code_commit": ident["code_commit"],
        "dirty": ident["dirty"],
        "created_utc": created,
        "public": False,
        "test_only": bool(test_reasons),
        "test_only_reasons": test_reasons,
        "models": {
            "embedder": {"id": inp.embed_meta["model"], "revision": inp.embed_meta["revision"], "dims": 1024},
            "reranker": None, "llm": None, "browser_query_model": None},
        "pipelines": {"bm25_tokenizer": bmeta["tokenizer"], "fusion": p["fusion"], "nb_fp": inp.nb_meta["nb_fp"],
                      "embed_fp": inp.embed_meta["embed_fp"], "story_dna_prompt": None, "story_dna_schema": None,
                      "concept_vocab": None, "evidence_rules": None, "tropes_sha256": None},
        "inputs": {"corpus_build_id": inp.corpus_manifest["build_id"], "slice": slice_name},
        "counts": {"published_films": len(ids), "neighbour_lists": sum(len(v) for v in nb_shards.values()),
                   "dna_films": 0, "pairs": 0, "overview_cut": n_cut,
                   "films_with_p": sum(1 for v in shards.values() for r in v if "p" in r)},
        "licence_review": {"doc": "docs/architecture/licensing.md", "accepted_by_owner": None},
        "fields_published": [k for k in FILM_KEYS if k in written_keys],
        "attribution": ATTRIBUTION,
        "kinds": {
            "cards": {"format_version": FORMATS["cards"], "file": cards_rel},
            "films": {"format_version": FORMATS["films"], "index": films_ix},
            "neighbours": {"format_version": FORMATS["neighbours"], "index": nb_ix},
            "bm25": {"format_version": FORMATS["bm25"], "index": bm_ix},
            "lookup": {"format_version": FORMATS["lookup"], "genres": genres_rel},
        },
        "audit": {"file": audit_rel, "sha256": sha256(audit_raw)},
        "totals": {"files": totals["files"] + 1, "bytes": totals["bytes"] + len(audit_raw)},
    }

    # --- write ------------------------------------------------------------------------------------
    if out_dir.exists():
        shutil.rmtree(out_dir)
    for rel, b in list(tree.files.items()) + [(audit_rel, audit_raw), ("manifest.json", dumps(manifest))]:
        path = out_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b)
    return {"build_id": bid, "out": str(out_dir), "files": manifest["totals"]["files"] + 1,
            "overview_cut": n_cut, "identity": ident, "created_utc": created}

