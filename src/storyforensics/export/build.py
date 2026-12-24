"""S8 export: corpus + BM25 + neighbours -> static data tree (backend.md 2.2-2.6, 2.8). Owner: 07.

Pure transform. Reads only the declared inputs; never reads vote_count or any column not listed in CORPUS_COLUMNS.
Writes staging/<build_id>/ (manifest.json + v<schema>/...). Same inputs and parameters -> same bytes.

Two schemas (backend.md 2.8):
  1  proof slice: pool films only, every per-film kind `tmdb_id mod 512`, bm25 4,096 term shards, paths v1/.
  2  ADR 0005 families: film records for every film of the slice (non-pool films included), title index for every
     film, neighbours for pool films, bm25 over films with overview >= min chars; shard counts are build
     parameters (Params) recorded in the kind indexes and the manifest; paths v2/.
     P2B revision (backend.md 2.9): labels kind (id -> t, y, l, p, tr; every film; tmdb_id mod labels_mod) replaces
     the pool-only cards file; bm25 format 2 puts tmdb_id and doc length into the postings (no docs file).
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import shutil
import tomllib
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path

import pandas as pd
import pyarrow.parquet as pq

from . import binfmt, titles as tix
from .jsonfmt import (N_SHARDS, N_TERM_SHARDS, X_MAX, cut_overview, dumps, film_shard, gz, h16, sha256, shard_stem,
                      shard_width, term_shard)

SCHEMA_VERSION = 1  # schema of the default (proof-s5000) profile; Params.schema decides per build
# films 2: optional key "p" (poster path) added; backend.md 2.6 bumps format_version for a new optional key.
FORMATS = {"cards": 1, "films": 2, "neighbours": 1, "bm25": 1, "lookup": 1}
# Schema 2 (backend.md 2.8): films 3 = records for non-pool films too (tr "lexical"/"none", x may be ""), pool flag
# defined by films index `pool_tiers`; new kind titles 1.
# P2B (backend.md 2.9): bm25 2 = postings (tmdb_id gap, tf, dl), no docs file; new kind labels 1; no cards kind.
FORMATS_V2 = {"films": 3, "neighbours": 1, "bm25": 2, "lookup": 1, "titles": 1, "labels": 1, "poollabels": 1}
POOL_LABEL_KEYS = ["id", "t", "y", "l"]   # poollabels (P2B option B2): pool films only, titles for neighbour rows
LABEL_KEYS = ["id", "t", "y", "l", "p", "tr"]   # columnar labels (backend.md 2.9); every key is a films key
POOL_TIERS = ["dense", "dense_dna"]
E1_FILMS = 1_219_849          # 02, P2A-02 (Measured): full explorable set the schema-2 moduli are scaled against


@dataclass(frozen=True)
class Params:
    """Partition parameters. Schema 1 fixes them (512 / 512 / 4,096); schema 2 records them in the manifest."""
    schema: int = 1
    films_mod: int = N_SHARDS
    nb_mod: int = N_SHARDS
    bm25_shards: int = N_TERM_SHARDS
    title_cap_bytes: int = 65_536
    labels_mod: int = 0           # schema 2 only (P2B): labels shards; 0 = no labels kind (schema 1)
    pool_labels_mod: int = 0      # schema 2 only (P2B option B2): poollabels shards (pool films); 0 = none

    def as_dict(self) -> dict:
        return asdict(self)


V1 = Params()
# bm25 4,096 term shards (owner, 2026-12-24): P2B's 2,048 made repeat searches read about twice the bytes. Costs about
# 2,048 more files at full size, close to the max_files guard in config/site.toml (P2B-00-fixes-2026-12-24).
FULL_V2 = Params(schema=2, films_mod=2048, nb_mod=512, bm25_shards=4096, labels_mod=2048, pool_labels_mod=512)
# proof-s50000: moduli scaled so per-shard bytes match the full E1 build (P2A-07):
#   films 2048 x 50,000 / 1,219,849 = 83.9 -> 84; neighbours 512 x 11,485 / 279,624 = 21.0 -> 21;
#   bm25 4,096 x 1,006,939 postings / ~25.8 M (03's Heaps Estimate at 1,036,958 docs) = 159.9 -> 160;
#   labels as films (every film, tmdb_id mod): 84; poollabels as neighbours (pool films): 512 x 11,485 / 279,624 -> 21.
S50000_V2 = Params(schema=2, films_mod=84, nb_mod=21, bm25_shards=160, labels_mod=84, pool_labels_mod=21)
# proof-s50000-2026-12-22 (snapshot 2026-12-22, 02 SNAPSHOT_2026-12-22): same moduli. Re-derived: films
#   2048 x 50,000 / 1,222,899 = 83.7 -> 84; neighbours and poollabels 512 x 11,472 / 280,123 = 21.0 -> 21.
PROFILES = {"proof-s5000": V1, "proof-s50000": S50000_V2, "proof-s50000-2026-12-22": S50000_V2}


def default_params(slice_name: str) -> Params:
    return PROFILES.get(slice_name, FULL_V2)


def formats(params: Params) -> dict:
    return FORMATS if params.schema == 1 else FORMATS_V2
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
        self.slice_name = slice_name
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


def build_identity(inp: Inputs, params: Params | None = None) -> dict:
    """backend.md 1.3: <snapshot>-<h8>[-s<N>][-dirty]. Schema 2 adds the partition parameters to export_fp."""
    params = params or default_params(inp.slice_name)
    src = inp.corpus_manifest["source"]
    source_fp = canon_fp({k: src[k] for k in ("snapshot", "built_utc", "size", "mtime")})
    efp = {"schema_version": params.schema, "formats": formats(params), "site_toml_sha256": file_sha(inp.site_toml)}
    if params.schema != 1:
        efp["partition"] = params.as_dict()
        efp["titles"] = {"norm": tix.NORM_VERSION, "leaves": tix.LEAF_RULE, "articles": list(tix.ARTICLES)}
    export_fp = canon_fp(efp)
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

    def __init__(self, root: str = "v1"):
        self.root = root
        self.files: dict[str, bytes] = {}
        self.kinds: dict[str, dict] = {}

    def add(self, kind: str, stem: str, ext: str, raw: bytes, compress: bool) -> str:
        stored = gz(raw) if compress else raw
        rel = f"{self.root}/{kind}/{stem}.{h16(stored)}.{ext}" + (".gz" if compress else "")
        if rel in self.files:
            raise ValueError(f"duplicate file {rel}")
        self.files[rel] = stored
        k = self.kinds.setdefault(kind, {"files": 0, "stored_bytes": 0, "raw_bytes": 0})
        k["files"] += 1
        k["stored_bytes"] += len(stored)
        k["raw_bytes"] += len(raw)
        return rel


def load_published(inp: Inputs, params: Params | None = None) -> list[dict]:
    """Published films sorted by id, as plain Python values (None stays None).
    Schema 1: pool films only (ADR 0003). Schema 2: every film of the slice (ADR 0005)."""
    params = params or default_params(inp.slice_name)
    t = pq.read_table(inp.corpus_dir / "corpus.parquet", columns=CORPUS_COLUMNS)
    rows = [r for r in t.to_pylist() if r["in_pool"] or params.schema != 1]
    rows.sort(key=lambda r: r["id"])
    if len({r["id"] for r in rows}) != len(rows):
        raise ValueError("duplicate tmdb_id in corpus")
    return rows


def poster_re(root: Path) -> re.Pattern:
    """Poster path rule from 10's config/site.toml [validate] film_p_pattern (same source as S9 and check_site)."""
    cfg = tomllib.loads((root / "config" / "site.toml").read_text())
    return re.compile(cfg["validate"]["film_p_pattern"])


def deny_strings(root: Path) -> list[re.Pattern]:
    """10's [deny] string_patterns (IMDb-like ids); a published overview or BM25 term must not match them."""
    cfg = tomllib.loads((root / "config" / "site.toml").read_text())
    return [re.compile(x) for x in cfg["deny"]["string_patterns"]]


def x_withheld(r, deny_res) -> bool:
    """True if the cut overview contains a denied string (P2A: one overview quotes an IMDb id); x is then ""."""
    x, _ = cut_overview(r["overview"] or "")
    return any(d.search(x) for d in deny_res)


def film_record(r, p_re: re.Pattern, deny_res=()) -> tuple[dict, bool]:
    x, was_cut = cut_overview(r["overview"] or "")
    if deny_res and x_withheld(r, deny_res):
        x, was_cut = "", False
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


def label_of(rec: dict) -> tuple:
    """Labels row (backend.md 2.9) from a films record: same values as the record, null where the record omits a key."""
    return (rec["id"], rec["t"], rec.get("y"), rec["l"], rec.get("p"), rec["tr"])


def labels_obj(rows: list[tuple], keys: list[str] = LABEL_KEYS) -> dict:
    """Columnar labels shard, sorted by id: {"id","t","y","l","p","tr"} (poollabels: {"id","t","y","l"});
    y and p are null when unknown/absent."""
    rows = sorted(rows)
    return {k: [r[j] for r in rows] for j, k in enumerate(keys)}


def kind_index(tree: Tree, kind: str, params: dict, hashes: list, fmts: dict = FORMATS) -> str:
    obj = {"kind": kind, "format_version": fmts[kind], **params, "hashes": hashes}
    return tree.add(kind, "index", "json", dumps(obj), compress=False)


def bm25_doc_ids(films: list[dict], bmeta: dict, params: Params) -> list[int]:
    """Films the BM25 index must cover: all published films (schema 1); overview >= min chars (schema 2)."""
    if params.schema == 1:
        return [r["id"] for r in films]
    lo = int(bmeta["min_overview_chars"])
    return [r["id"] for r in films if len(r["overview"] or "") >= lo]


def export(root: Path, slice_name: str, out_dir: Path, created: str | None = None,
           params: Params | None = None) -> dict:
    inp = Inputs(root, slice_name)
    params = params or default_params(slice_name)
    fmts = formats(params)
    ident = build_identity(inp, params)
    bid = ident["build_id"]
    created = created or created_utc(root, bid)
    v = f"v{params.schema}"
    tree = Tree(v)
    films = load_published(inp, params)
    ids = [r["id"] for r in films]
    pool_ids = [r["id"] for r in films if r["in_pool"]]
    pool_set = set(pool_ids)
    bad_tier = [r["id"] for r in films if bool(r["in_pool"]) != (r["tier"] in POOL_TIERS)]
    if bad_tier:
        raise ValueError(f"in_pool disagrees with tier for {bad_tier[:5]}")
    fm, nm, bs = params.films_mod, params.nb_mod, params.bm25_shards

    # --- films + cards ----------------------------------------------------------------------------
    shards: dict[int, list] = {}
    n_cut, written_keys, p_re, deny_res = 0, set(), poster_re(root), deny_strings(root)
    withheld = [r["id"] for r in films if x_withheld(r, deny_res)]
    n_poster = sum(1 for r in films if r["poster_path"])
    cards = {"id": [], "t": [], "y": [], "l": []}
    lab_shards: dict[int, list] = {}
    pl_shards: dict[int, list] = {}
    for r in films:
        rec, was_cut = film_record(r, p_re, deny_res)
        n_cut += was_cut
        written_keys |= rec.keys()
        shards.setdefault(film_shard(rec["id"], fm), []).append(rec)
        if params.schema == 1:  # cards (schema 1 only): every published film is a pool film
            cards["id"].append(rec["id"]); cards["t"].append(rec["t"])
            cards["y"].append(rec.get("y")); cards["l"].append(rec["l"])
        else:                   # labels (schema 2, P2B): every film, columnar, tmdb_id mod labels_mod
            lab_shards.setdefault(film_shard(rec["id"], params.labels_mod), []).append(label_of(rec))
            if r["in_pool"]:    # poollabels (option B2): id, t, y, l of pool films, tmdb_id mod pool_labels_mod
                pl_shards.setdefault(film_shard(rec["id"], params.pool_labels_mod), []).append(label_of(rec)[:4])
    film_hashes = [None] * fm
    for s in sorted(shards):
        rel = tree.add("films", shard_stem(s, fm), "json", dumps(shards[s]), compress=True)
        film_hashes[s] = rel.split(".")[1]
    n_p = sum(1 for vv in shards.values() for r in vv if "p" in r)
    fix = {"shards": fm, "key": f"tmdb_id mod {fm}",
           "pattern": f"{v}/films/{{{'s' * shard_width(fm)}}}.{{h16}}.json.gz", "x_max_chars": X_MAX,
           "x_cut": n_cut, "records": len(ids), "p_published": n_p, "p_dropped_invalid": n_poster - n_p,
           "p_url": "https://image.tmdb.org/t/p/{size}{p}"}
    if params.schema != 1:
        fix.update({"pool_tiers": POOL_TIERS, "pool_records": len(pool_ids),
                    "x_empty": sum(1 for r in films if not r["overview"]), "x_withheld_denied_string": len(withheld)})
    elif withheld:
        raise ValueError(f"schema 1 build has overviews with denied strings: {withheld[:5]}")
    films_ix = kind_index(tree, "films", fix, film_hashes, fmts)
    cards_rel = labels_ix = pl_ix = None
    if params.schema == 1:
        cards_rel = tree.add("cards", "cards", "json", dumps(cards), compress=True)
        written_keys |= set(cards)
    else:
        lm = params.labels_mod
        lab_hashes = [None] * lm
        for sh in sorted(lab_shards):
            obj = labels_obj(lab_shards[sh])
            rel = tree.add("labels", shard_stem(sh, lm), "json", dumps(obj), compress=True)
            lab_hashes[sh] = rel.split(".")[1]
        labels_ix = kind_index(tree, "labels", {
            "shards": lm, "key": f"tmdb_id mod {lm}",
            "pattern": f"{v}/labels/{{{'s' * shard_width(lm)}}}.{{h16}}.json.gz",
            "columns": LABEL_KEYS, "records": len(ids), "pool_tiers": POOL_TIERS,
            "pool_records": len(pool_ids), "p_published": sum(1 for vv in lab_shards.values() for x in vv if x[4]),
            "p_url": "https://image.tmdb.org/t/p/{size}{p}"}, lab_hashes, fmts)
        pm = params.pool_labels_mod
        pl_hashes = [None] * pm
        for sh in sorted(pl_shards):
            obj = labels_obj(pl_shards[sh], POOL_LABEL_KEYS)
            rel = tree.add("poollabels", shard_stem(sh, pm), "json", dumps(obj), compress=True)
            pl_hashes[sh] = rel.split(".")[1]
        pl_ix = kind_index(tree, "poollabels", {
            "shards": pm, "key": f"tmdb_id mod {pm}",
            "pattern": f"{v}/poollabels/{{{'s' * shard_width(pm)}}}.{{h16}}.json.gz",
            "columns": POOL_LABEL_KEYS, "records": len(pool_ids),
            "use": "titles of neighbour-list rows (every neighbour is a pool film)"}, pl_hashes, fmts)

    # --- titles (schema 2) --------------------------------------------------------------------------
    titles_ix, n_title_entries, title_leaves = None, 0, {}
    if params.schema != 1:
        tf = [{"id": r["id"], "t": r["title"], "ot": r["original_title"],
               "y": int(r["year"]) if r["year"] is not None else None} for r in films]
        leaves, oversize = tix.build_leaves(tf, params.title_cap_bytes)
        rows, n_leaves = [], len(leaves)
        for k, (lo, members) in enumerate(leaves):
            obj = tix.leaf_obj(members)
            rel = tree.add("titles", shard_stem(k, n_leaves), "json", dumps(obj), compress=True)
            rows.append([lo, rel.split(".")[1], len(obj["id"])])
            n_title_entries += len(obj["id"])
        title_leaves = leaves
        tobj = {"kind": "titles", "format_version": fmts["titles"], "norm": tix.NORM_VERSION,
                "articles": list(tix.ARTICLES), "leaf_rule": tix.LEAF_RULE, "order": "code points", "cap_bytes": params.title_cap_bytes,
                "pattern": f"{v}/titles/{{{'n' * shard_width(n_leaves)}}}.{{h16}}.json.gz",
                "films": len(ids), "entries": n_title_entries, "keys": len(tix.entries_of(tf)),
                "oversize": oversize, "leaves": rows}
        titles_ix = tree.add("titles", "index", "json", dumps(tobj), compress=False)

    # --- neighbours -------------------------------------------------------------------------------
    nb = pd.read_parquet(inp.index_dir / "neighbours.parquet").sort_values(["tmdb_id", "rank"], kind="stable")
    with_src = "src" in nb.columns
    lists: dict[int, list] = {}
    for tid, nid, sc, src in zip(nb.tmdb_id.tolist(), nb.neighbour_id.tolist(), nb.score_u8.tolist(),
                                 nb.src.tolist() if with_src else [0] * len(nb)):
        lists.setdefault(int(tid), []).append((int(nid), int(sc), int(src)))
    nb_shards: dict[int, list] = {}
    for tid in sorted(lists):
        if tid in pool_set:
            nb_shards.setdefault(film_shard(tid, nm), []).append((tid, lists[tid]))
    nb_hashes = [None] * nm
    for s in sorted(nb_shards):
        rel = tree.add("neighbours", shard_stem(s, nm), "bin",
                       binfmt.write_neighbours(s, nb_shards[s], with_src), compress=True)
        nb_hashes[s] = rel.split(".")[1]
    p = inp.nb_meta["params"]
    nb_ix = kind_index(tree, "neighbours", {
        "shards": nm, "key": f"tmdb_id mod {nm}",
        "pattern": f"{v}/neighbours/{{{'s' * shard_width(nm)}}}.{{h16}}.bin.gz",
        "k": p["k"], "src_present": with_src, "fusion": p["fusion"], "nb_fp": inp.nb_meta["nb_fp"],
        "score": "u8 = round(255 * fused / fused of rank 1); orders only, not a measure",
        "src_bits": {"0": "bm25", "1": "dense", "2": "reverse only", "3": "reranked"},
        "lists": sum(len(vv) for vv in nb_shards.values())}, nb_hashes, fmts)

    # --- bm25 -------------------------------------------------------------------------------------
    bdir = inp.index_dir / "bm25"
    docs = pd.read_parquet(bdir / "docs.parquet").sort_values("doc")
    doc_ids = bm25_doc_ids(films, inp.bm25_meta, params)
    if docs["tmdb_id"].tolist() != doc_ids or docs["doc"].tolist() != list(range(len(doc_ids))):
        raise ValueError("bm25 docs do not match the published films in its scope, in tmdb_id order")
    doc_tid = docs.tmdb_id.astype(int).tolist()
    doc_len = docs.doc_length.astype(int).tolist()
    bm_fmt = fmts["bm25"]
    docs_rel = None
    if bm_fmt == 1:   # format 1: separate docs file (doc id -> tmdb_id, dl); format 2 puts both in the postings
        docs_rel = tree.add("bm25", "docs", "bin", binfmt.write_bm25_docs(list(zip(doc_tid, doc_len))), compress=True)
    post = pd.read_parquet(bdir / "postings.parquet")
    by_term: dict[str, tuple[list, list]] = {}
    denied_terms = {w for w in set(post.term.tolist()) if any(d.search(w) for d in deny_res)}
    if denied_terms:
        post = post[~post.term.isin(denied_terms)]
    for term, d, tf in zip(post.term.tolist(), post.doc.tolist(), post.tf.tolist()):
        e = by_term.setdefault(term, ([], []))
        e[0].append(int(d)); e[1].append(int(tf))
    term_shards: dict[int, list] = {}
    for term in sorted(by_term, key=lambda w: w.encode("utf-8")):
        dl, tl = by_term[term]
        if dl != sorted(dl):
            raise ValueError(f"postings of {term!r} not sorted by doc")
        term_shards.setdefault(term_shard(term, bs), []).append((term, dl, tl))
    bm_hashes = [None] * bs
    for s in sorted(term_shards):
        if bm_fmt == 1:
            raw = binfmt.write_bm25_shard(s, term_shards[s])
        else:
            raw = binfmt.write_bm25_shard_v2(s, [(w, [doc_tid[d] for d in dl], tl, [doc_len[d] for d in dl])
                                                 for w, dl, tl in term_shards[s]])
        rel = tree.add("bm25", shard_stem(s, bs), "bin", raw, compress=True)
        bm_hashes[s] = rel.split(".")[1]
    bmeta = inp.bm25_meta
    total_dl = int(docs.doc_length.astype(int).sum())
    nd = len(doc_ids)
    bix = {"shards": bs, "key": f"crc32(term utf-8) mod {bs}",
           "pattern": f"{v}/bm25/{{{'t' * shard_width(bs)}}}.{{h16}}.bin.gz",
           "empty_shard": "hash null: no term of the index falls in this shard; do not fetch, treat as no match",
           **({"docs": docs_rel} if docs_rel else {
               "doc_key": "tmdb_id",
               "posting_layout": "per term: varint df; df x varint tmdb_id gap (first absolute); df x u8 tf; "
                                 "df x varint dl"}),
           "N": nd, "total_dl": total_dl, "avgdl": total_dl / nd,
           "k1": bmeta["k1"], "b": bmeta["b"], "tokenizer": bmeta["tokenizer"], "stopwords": bmeta["stopwords"],
           "terms": len(by_term), "postings": len(post), "idf": bmeta["idf"], "score": bmeta["score"]}
    if params.schema != 1:
        bix.update({"scope": f"published films with overview >= {bmeta['min_overview_chars']} characters",
                    "min_overview_chars": int(bmeta["min_overview_chars"]),
                    "terms_withheld_denied_string": len(denied_terms)})
    elif denied_terms:
        raise ValueError(f"schema 1 build has denied bm25 terms: {sorted(denied_terms)[:5]}")
    bm_ix = kind_index(tree, "bm25", bix, bm_hashes, fmts)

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
    audit_rel = f"{v}/builds/{bid}.json"
    test_reasons = []
    if ident["sample"]["n"]:
        test_reasons.append(f"sample build -s{ident['sample']['n']} (backend.md 1.3: never deployed publicly)")
    if ident["dirty"]:
        test_reasons.append("dirty worktree (backend.md 1.3, E12)")
    counts = {"published_films": len(ids), "neighbour_lists": sum(len(vv) for vv in nb_shards.values()),
              "dna_films": 0, "pairs": 0, "overview_cut": n_cut, "films_with_p": n_p}
    kinds = {
        "cards": {"format_version": FORMATS["cards"], "file": cards_rel},
        "films": {"format_version": fmts["films"], "index": films_ix},
        "neighbours": {"format_version": fmts["neighbours"], "index": nb_ix},
        "bm25": {"format_version": fmts["bm25"], "index": bm_ix},
        "lookup": {"format_version": fmts["lookup"], "genres": genres_rel},
    }
    extra = {}
    if params.schema != 1:
        counts.update({"pool_films": len(pool_ids), "bm25_docs": nd, "title_entries": n_title_entries,
                       "title_leaves": len(title_leaves), "labels": len(ids), "poollabels": len(pool_ids)})
        kinds["titles"] = {"format_version": fmts["titles"], "index": titles_ix}
        kinds["labels"] = {"format_version": fmts["labels"], "index": labels_ix}
        kinds["poollabels"] = {"format_version": fmts["poollabels"], "index": pl_ix}
        del kinds["cards"]
        extra = {"partition": {**params.as_dict(), "full_scale": FULL_V2.as_dict(),
                               "scale_note": "proof moduli scaled so per-shard bytes match the full E1 build"
                                             if params != FULL_V2 else "full scale"},
                 "scope": {"films": "every film of the slice", "titles": "every film of the slice",
                           "labels": "every film of the slice", "poollabels": "pool films only",
                           "neighbours": "pool films only",
                           "bm25": f"films with overview >= {bmeta['min_overview_chars']} characters",
                           "pool_tiers": POOL_TIERS}}
    manifest = {
        "schema_version": params.schema,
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
        "counts": counts,
        **extra,
        "licence_review": {"doc": "docs/architecture/licensing.md", "accepted_by_owner": None},
        "fields_published": [k for k in FILM_KEYS if k in written_keys],
        "attribution": ATTRIBUTION,
        "kinds": kinds,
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

