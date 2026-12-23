"""S9 validate (backend.md section 3). Runs on staging/<build_id>/ before promotion; any failed check fails the build.
Owner: 07. Checks applied to the proof slice: I4, I5, E1-E4, E6-E12, plus G1 (03's golden BM25 queries scored from the
exported shards only). Not applicable here: I1-I3 (02/03 stage checks), I6/I7 (no Story DNA, no pairs), E5 (no
Wikipedia content). Schema 2 (backend.md 2.8) adds: pool flag, cards = pool, neighbours = pool, I4 over the bm25
scope (overview >= min chars), T1-T4 title index checks; the golden file is chosen per slice.
P2B revision (backend.md 2.9): L1-L3 labels checks instead of cards; bm25 format 2 postings (tmdb_id, tf, dl) checked
against 03's parquet; no docs file.
"""
from __future__ import annotations

import gzip
import json
import math
import re
import shutil
import tomllib
from pathlib import Path

import pandas as pd

from . import binfmt
from . import titles as tix
from .build import LABEL_KEYS, POOL_LABEL_KEYS, POOL_TIERS, Inputs, Params, bm25_doc_ids, default_params, deny_strings, export, film_record, \
    load_published, poster_re, x_withheld, label_of
from .jsonfmt import X_MAX, film_shard, sha256, shard_stem, term_shard
from .reader import Site, tokenize_v1

HASHED = re.compile(r"\.([0-9a-f]{16})\.(json|json\.gz|bin|bin\.gz)$")
GOLDEN_DIR = "experiments/retrieval/p1s/golden"


def golden_path(slice_name: str) -> str:
    """03's golden BM25 file for the slice: proof-s5000 -> bm25_proof_s5000.json, proof-s50000 -> ..._s50000."""
    return f"{GOLDEN_DIR}/bm25_{slice_name.replace('-', '_')}.json"


GOLDEN = golden_path("proof-s5000")  # kept for callers of the proof-slice name


class Report:
    def __init__(self):
        self.checks: list[dict] = []

    def add(self, cid: str, ok: bool, detail="") -> None:
        self.checks.append({"id": cid, "ok": bool(ok), "detail": detail})

    @property
    def ok(self) -> bool:
        return all(c["ok"] for c in self.checks)


def _load(p: Path):
    b = p.read_bytes()
    return json.loads(gzip.decompress(b) if p.name.endswith(".gz") else b)


def _walk(obj, keys: set, strings: list):
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(k)
            _walk(v, keys, strings)
    elif isinstance(obj, list):
        for v in obj:
            _walk(v, keys, strings)
    elif isinstance(obj, str):
        strings.append(obj)


def validate(root: Path, slice_name: str, tree: Path, determinism: bool = True, params: Params | None = None) -> Report:
    rep = Report()
    params = params or default_params(slice_name)
    cfg = tomllib.loads((root / "config" / "site.toml").read_text())
    dep, fields, deny = cfg["deploy"], cfg["fields"], cfg["deny"]
    man = json.loads((tree / "manifest.json").read_bytes())
    on_disk = {p.relative_to(tree).as_posix(): p for p in tree.rglob("*") if p.is_file()}

    # E6 denylist, E10 sizes ------------------------------------------------------------------------
    bad = [r for r in on_disk if any(r.lower().endswith(s) for s in deny["file_suffixes"] + deny["data_image_suffixes"])
           or Path(r).name in deny["file_names"] or Path(r).name.startswith((".env", "._"))]
    rep.add("E6 denied file types", not bad, bad[:10])
    sizes = {r: p.stat().st_size for r, p in on_disk.items()}
    big = [r for r, s in sizes.items() if s > dep["max_file_bytes"]]
    total = sum(sizes.values())
    ceiling = dep["max_total_bytes_test"] if man.get("test_only") else dep["max_total_bytes"]
    largest = max(sizes.items(), key=lambda kv: kv[1])
    rep.add("E10 per-file <= max_file_bytes", not big, big)
    rep.add("E10 total <= ceiling", total <= ceiling, f"{total} bytes, ceiling {ceiling}, {len(sizes)} files, "
            f"largest {largest[0]} {largest[1]}")
    rep.add("E10 file count <= max_files guard", len(sizes) <= dep["max_files"], len(sizes))

    # E7 hashes and audit ---------------------------------------------------------------------------
    audit_rel = man["audit"]["file"]
    audit_p = tree / audit_rel
    rep.add("E7 audit sha256 = manifest.audit.sha256", sha256(audit_p.read_bytes()) == man["audit"]["sha256"])
    audit = _load(audit_p)
    listed = {f["path"]: f for f in audit["files"]}
    expect = set(on_disk) - {"manifest.json", audit_rel}
    rep.add("E7 audit lists exactly the files on disk", set(listed) == expect,
            {"unlisted": sorted(expect - set(listed))[:5], "missing": sorted(set(listed) - expect)[:5]})
    mism = [r for r, f in listed.items() if r in on_disk and (sizes[r] != f["bytes"]
                                                             or sha256(on_disk[r].read_bytes()) != f["sha256"])]
    rep.add("E7 audit bytes + sha256 match", not mism, mism[:5])
    name_bad = [r for r in on_disk if (m := HASHED.search(r)) and m.group(1) != sha256(on_disk[r].read_bytes())[:16]]
    unhashed = [r for r in on_disk if r not in ("manifest.json", audit_rel) and not HASHED.search(r)]
    rep.add("E7 name hash = content hash; every data file hashed", not name_bad and not unhashed,
            {"bad": name_bad[:5], "unhashed": unhashed[:5]})
    at = audit["totals"]
    rep.add("E7 audit totals", at == {"files": len(listed), "bytes": sum(f["bytes"] for f in listed.values())})
    rep.add("E7 manifest totals (all files but manifest)",
            man["totals"] == {"files": len(on_disk) - 1, "bytes": total - sizes["manifest.json"]})
    rep.add("schema_version and partition = build parameters",
            man["schema_version"] == params.schema and (params.schema == 1 or (
                man["partition"]["films_mod"] == params.films_mod and man["partition"]["nb_mod"] == params.nb_mod
                and man["partition"]["bm25_shards"] == params.bm25_shards
                and man["partition"].get("labels_mod", 0) == params.labels_mod
                and man["partition"].get("pool_labels_mod", 0) == params.pool_labels_mod)), man.get("partition"))
    refs = []
    for name, k in man["kinds"].items():
        refs += [v for kk, v in k.items() if kk != "format_version"]
    ix = {n: _load(tree / man["kinds"][n]["index"]) for n in ("films", "neighbours", "bm25", "labels",
                                                               "poollabels") if n in man["kinds"]}
    mods = {"films": params.films_mod, "neighbours": params.nb_mod, "bm25": params.bm25_shards,
            "labels": params.labels_mod, "poollabels": params.pool_labels_mod}
    rep.add("kinds present: schema 1 cards, no labels/poollabels; schema 2 labels + poollabels, no cards (P2B)",
            ("cards" in man["kinds"]) == (params.schema == 1) == ("labels" not in man["kinds"])
            == ("poollabels" not in man["kinds"]), sorted(man["kinds"]))
    for n, obj in ix.items():
        ext = "json.gz" if n in ("films", "labels", "poollabels") else "bin.gz"
        d = man["kinds"][n]["index"].rsplit("/", 1)[0]
        refs += [f"{d}/{shard_stem(i, obj['shards'])}.{h}.{ext}" for i, h in enumerate(obj["hashes"]) if h]
    rep.add("partition: kind index shards = build parameters, len(hashes) = shards",
            all(ix[n]["shards"] == mods[n] == len(ix[n]["hashes"]) for n in ix),
            {n: ix[n]["shards"] for n in ix})
    tix_obj = None
    if "titles" in man["kinds"]:
        tix_obj = _load(tree / man["kinds"]["titles"]["index"])
        d = man["kinds"]["titles"]["index"].rsplit("/", 1)[0]
        nl = len(tix_obj["leaves"])
        refs += [f"{d}/{shard_stem(k, nl)}.{h}.json.gz" for k, (_, h, _) in enumerate(tix_obj["leaves"])]
    if ix["bm25"]["format_version"] == 1:
        refs.append(ix["bm25"]["docs"])
    rep.add("bm25 format: 1 with a docs file (schema 1); 2 without one (schema 2)",
            (ix["bm25"]["format_version"], "docs" in ix["bm25"]) == ((1, True) if params.schema == 1 else (2, False)),
            ix["bm25"]["format_version"])
    missing = [r for r in refs if r not in on_disk]
    rep.add("E7 every referenced file exists", not missing, missing[:5])
    orphan = sorted(expect - set(refs))
    rep.add("E7 no unreferenced data file", not orphan, orphan[:5])

    # E1-E4 fields, deny lists, overview ----------------------------------------------------------------
    key_res = [re.compile(x, re.I) for x in deny["key_patterns"]]
    str_res = [re.compile(x) for x in deny["string_patterns"]]
    film_keys, card_keys, title_keys, denied_keys, imdb_like, raw_hits = set(), set(), set(), set(), [], []
    label_keys: set = set()
    pl_keys: set = set()
    pl_objs: dict[str, dict] = {}
    title_leaf_objs: dict[str, dict] = {}
    label_objs: dict[str, dict] = {}
    films_out: dict[int, dict] = {}
    for rel, p in sorted(on_disk.items()):
        raw = p.read_bytes()
        raw = gzip.decompress(raw) if rel.endswith(".gz") else raw
        if b'"vote_count"' in raw or b'"imdb' in raw.lower():  # quoted: base62 poster names may contain "imdb"
            raw_hits.append(rel)
        if not (rel.endswith(".json") or rel.endswith(".json.gz")):
            continue
        obj = json.loads(raw)
        keys, strings = set(), []
        _walk(obj, keys, strings)
        denied_keys |= {k for k in keys if any(r.search(k) for r in key_res)
                        and not (k == "fields_published" and rel in ("manifest.json", audit_rel))}
        if any(r.search(s) for s in strings for r in str_res):
            imdb_like.append(rel)
        kind = rel.split("/")[1] if rel.count("/") >= 2 else ""
        if kind == "films" and "/index." not in rel:
            film_keys |= keys
            for r in obj:
                films_out[r["id"]] = r
        if kind == "cards":
            card_keys |= keys
        if kind == "labels" and "/index." not in rel:
            label_keys |= keys
            label_objs[rel] = obj
        if kind == "poollabels" and "/index." not in rel:
            pl_keys |= keys
            pl_objs[rel] = obj
        if kind == "titles" and "/index." not in rel:
            title_keys |= keys
            title_leaf_objs[rel] = obj
    rep.add("E1 films keys on allow-list", film_keys <= set(fields["films"]), sorted(film_keys - set(fields["films"])))
    rep.add("E1 cards keys on allow-list", card_keys <= set(fields["cards"]), sorted(card_keys - set(fields["cards"])))
    if tix_obj is not None:
        # config/site.toml has no [fields] titles row yet (10); until then titles keys must be films keys.
        allowed_t = set(fields.get("titles", [])) or (set(fields["films"]) & {"id", "t", "ot", "y"})
        rep.add("E1 titles keys on allow-list (site.toml titles, else {id,t,ot,y} of films)",
                title_keys <= allowed_t, {"keys": sorted(title_keys), "allowed": sorted(allowed_t),
                                          "site_toml_has_titles_row": "titles" in fields})
    if "labels" in man["kinds"]:
        # config/site.toml has no [fields] labels row yet (10); until then labels keys must be these films keys.
        allowed_l = set(fields.get("labels", [])) or (set(fields["films"]) & set(LABEL_KEYS))
        rep.add("E1 labels keys on allow-list (site.toml labels, else {id,t,y,l,p,tr} of films)",
                label_keys <= allowed_l and label_keys == set(LABEL_KEYS),
                {"keys": sorted(label_keys), "allowed": sorted(allowed_l), "site_toml_has_labels_row": "labels" in fields})
    if "poollabels" in man["kinds"]:
        allowed_pl = set(fields.get("poollabels", [])) or (set(fields["films"]) & set(POOL_LABEL_KEYS))
        rep.add("E1 poollabels keys on allow-list (site.toml poollabels, else {id,t,y,l} of films)",
                pl_keys <= allowed_pl and pl_keys == set(POOL_LABEL_KEYS),
                {"keys": sorted(pl_keys), "allowed": sorted(allowed_pl), "site_toml_has_row": "poollabels" in fields})
    written = [k for k in fields["films"] if k in film_keys | card_keys]
    rep.add("E1 fields_published = keys written", man["fields_published"] == written,
            {"manifest": man["fields_published"], "written": written})
    rep.add("E2/E3 no denied keys (imdb, rating, votes, vote_*, popularity, tagline, *_path, images)",
            not denied_keys, sorted(denied_keys))
    rep.add("E2 no IMDb-like id strings", not imdb_like, imdb_like[:5])
    rep.add("E2/E3 no 'vote_count' or 'imdb' bytes in any decompressed file", not raw_hits, raw_hits[:5])

    corpus = load_published(Inputs(root, slice_name), params)
    over = [i for i, r in films_out.items() if len(r["x"]) > X_MAX]
    rep.add("E4 x <= 600 code points", not over, over[:5])
    src_text = {r["id"]: r["overview"] for r in corpus}
    notprefix = [i for i, r in films_out.items() if not src_text[i].startswith(r["x"])]
    _deny, _src = deny_strings(root), {r["id"]: r for r in corpus}
    n_cut = sum(1 for i, r in films_out.items() if r["x"] != src_text[i] and not x_withheld(_src[i], _deny))
    p_re = re.compile(cfg["validate"]["film_p_pattern"])
    p_bad = [i for i, r in films_out.items() if "p" in r and not (isinstance(r["p"], str) and p_re.fullmatch(r["p"])
                                                                    and "//" not in r["p"] and ":" not in r["p"])]
    p_src = {r["id"]: r["poster_path"] for r in corpus}
    p_ne = [i for i, r in films_out.items() if "p" in r and r["p"] != p_src[i]]
    p_n = sum(1 for r in films_out.values() if "p" in r)
    p_valid = sum(1 for v in p_src.values() if v and p_re.fullmatch(v))
    rep.add("P1 poster p matches film_p_pattern (one file name, no URL/host/scheme)", not p_bad, p_bad[:5])
    rep.add("P2 p equals corpus poster_path; every valid path published, nulls omitted",
            not p_ne and p_n == p_valid == man["counts"]["films_with_p"] == ix["films"]["p_published"],
            {"published": p_n, "valid_in_corpus": p_valid, "dropped_invalid": ix["films"]["p_dropped_invalid"]})
    rep.add("E4 x is a prefix of overview_norm; cut count recorded",
            not notprefix and n_cut == man["counts"]["overview_cut"] == ix["films"]["x_cut"],
            {"not_prefix": notprefix[:5], "cut": n_cut})

    # E8 round trip (all shards; the slice is small) + I4/I5 ---------------------------------------
    ids = [r["id"] for r in corpus]
    id_set = set(ids)
    pool_ids = [r["id"] for r in corpus if r["in_pool"]]
    pool_set = set(pool_ids)
    pool_tiers = ix["films"].get("pool_tiers", POOL_TIERS)
    flag_bad = [i for i, r in films_out.items() if (r["tr"] in pool_tiers) != (i in pool_set)]
    rep.add("pool flag: tr in films index pool_tiers <=> corpus in_pool (non-pool films flagged)",
            not flag_bad and (params.schema == 1 or ix["films"]["pool_records"] == len(pool_ids)),
            {"bad": flag_bad[:5], "pool": len(pool_ids), "records": len(films_out)})
    deny_res = deny_strings(root)
    exp_films = {r["id"]: film_record(r, poster_re(root), deny_res)[0] for r in corpus}
    withheld = [r["id"] for r in corpus if x_withheld(r, deny_res)]
    rep.add("E2 overviews containing a denied string are withheld (x empty) and counted",
            all(films_out.get(i, {}).get("x") == "" for i in withheld)
            and ix["films"].get("x_withheld_denied_string", 0) == len(withheld), {"withheld": withheld[:5]})
    rep.add("E8 films: every published film present, records equal source", films_out == exp_films,
            {"published": len(ids), "in_shards": len(films_out)})
    site = Site(tree)
    if "cards" in man["kinds"]:
        cards = site.cards()
        rep.add("E8 cards equal source (columnar, sorted by id; pool films only)",
                cards == {"id": pool_ids, "t": [exp_films[i]["t"] for i in pool_ids],
                          "y": [exp_films[i].get("y") for i in pool_ids], "l": [exp_films[i]["l"] for i in pool_ids]})
    if "labels" in man["kinds"]:
        labels_checks(rep, tree, man, ix["labels"], label_objs, exp_films, pool_ids, p_re)
    if "poollabels" in man["kinds"]:
        pool_labels_checks(rep, man, ix["poollabels"], pl_objs, exp_films, pool_ids)
    inp = Inputs(root, slice_name)
    nb = pd.read_parquet(inp.index_dir / "neighbours.parquet").sort_values(["tmdb_id", "rank"])
    exp_nb: dict[int, list] = {}
    for t, n, s, b in zip(nb.tmdb_id.tolist(), nb.neighbour_id.tolist(), nb.score_u8.tolist(), nb.src.tolist()):
        exp_nb.setdefault(int(t), []).append((int(n), int(s), int(b)))
    got_nb: dict[int, list] = {}
    flags_ok = True
    for i, h in enumerate(ix["neighbours"]["hashes"]):
        if h:
            buf = gzip.decompress((tree / site._shard_rel("neighbours", i)).read_bytes())
            hd = binfmt.read_header(buf)
            flags_ok &= hd["kind"] == 1 and hd["shard"] == i and hd["flags"] & 1 == 1 and hd["format_version"] == 1
            got_nb.update(binfmt.read_neighbours(buf))
    rep.add("E8 neighbours decode = 03 parquet (all lists); header kind/shard/src flag", got_nb == {
        k: v for k, v in exp_nb.items() if k in pool_set} and flags_ok, {"lists": len(got_nb)})
    k = ix["neighbours"]["k"]
    short = [t for t, v in got_nb.items() if len(v) != k]
    selfs = [t for t, v in got_nb.items() if any(n == t for n, _, _ in v)]
    unpub = sorted({n for v in got_nb.values() for n, _, _ in v} - pool_set)
    rep.add("I5 every pool film has a list of exactly k, no self, all neighbour ids are published pool films; "
            "no list for non-pool films",
            set(got_nb) == pool_set and not short and not selfs and not unpub,
            {"missing": len(pool_set - set(got_nb)), "short": short[:5], "self": selfs[:5], "not_pool": unpub[:5]})

    bdir = inp.index_dir / "bm25"
    bm_v2 = ix["bm25"]["format_version"] == 2
    exp_docs = pd.read_parquet(bdir / "docs.parquet").sort_values("doc")
    exp_doc_list = list(zip(exp_docs.tmdb_id.astype(int), exp_docs.doc_length.astype(int)))
    docs = exp_doc_list if bm_v2 else site.docs()   # format 2 has no docs file: N and total_dl checked below
    scope_ids = bm25_doc_ids(corpus, inp.bm25_meta, params)
    rep.add("E8 bm25 docs (format 1: docs file decode; format 2: 03's docs.parquet) = docs.parquet; I4 N = published "
            "films in the bm25 scope (schema 1: all; schema 2: overview >= min chars), tmdb_id order; total_dl",
            docs == exp_doc_list
            and ix["bm25"]["N"] == len(scope_ids) == len(docs) and [d[0] for d in docs] == scope_ids
            and ix["bm25"]["total_dl"] == sum(d[1] for d in exp_doc_list)
            and set(scope_ids) <= id_set, {"N": ix["bm25"]["N"], "scope": len(scope_ids), "published": len(ids)})
    terms = pd.read_parquet(bdir / "terms.parquet")
    post = pd.read_parquet(bdir / "postings.parquet")
    denied_terms = {w for w in set(terms.term.tolist()) if any(d.search(w) for d in deny_res)}
    rep.add("E2 bm25 terms matching a denied string withheld and counted",
            ix["bm25"].get("terms_withheld_denied_string", 0) == len(denied_terms), sorted(denied_terms)[:5])
    post = post[~post.term.isin(denied_terms)]
    terms = terms[~terms.term.isin(denied_terms)]
    exp_post: dict[str, tuple[list, list]] = {}
    for w, d, tf in zip(post.term.tolist(), post.doc.tolist(), post.tf.tolist()):
        e = exp_post.setdefault(w, ([], []))
        e[0].append(int(d)); e[1].append(int(tf))
    df_of = dict(zip(terms.term.tolist(), terms.df.astype(int).tolist()))
    got_terms, wrong_shard, order_bad, n_post = {}, [], [], 0
    bs = ix["bm25"]["shards"]
    for i, h in enumerate(ix["bm25"]["hashes"]):
        if not h:
            continue
        buf = gzip.decompress((tree / site._shard_rel("bm25", i)).read_bytes())
        hd = binfmt.read_header(buf)
        sh = binfmt.read_bm25_shard(buf)
        if hd["shard"] != i or hd["kind"] != 2 or hd["format_version"] != ix["bm25"]["format_version"] or not sh:
            wrong_shard.append(i)
        tl = list(sh)
        if tl != sorted(tl, key=lambda w: w.encode()):
            order_bad.append(i)
        for w, v in sh.items():
            if term_shard(w, bs) != i:
                wrong_shard.append(w)
            got_terms[w] = v
            n_post += v[0]
    if bm_v2:   # postings are (tmdb_id, tf, dl): map 03's doc ids through docs.parquet
        exp_post = {w: ([docs[d][0] for d in dl], tl, [docs[d][1] for d in dl]) for w, (dl, tl) in exp_post.items()}
    eq = (set(got_terms) == set(exp_post)
          and all(got_terms[w] == (df_of[w], *exp_post[w]) for w in exp_post))
    empty = sum(1 for h in ix["bm25"]["hashes"] if h is None)
    exp_empty = bs - len({term_shard(w, bs) for w in terms.term.tolist()})
    rep.add("E8 bm25 term shards decode = terms/postings parquet (format 2: tmdb_id and doc length per posting); "
            "terms in their crc32 shard; sorted; header format = index format",
            eq and not wrong_shard and not order_bad, {"terms": len(got_terms), "wrong": wrong_shard[:5],
                                                       "order": order_bad[:5]})
    rep.add("I4 total postings and terms match the index", n_post == len(post) == ix["bm25"]["postings"]
            and len(got_terms) == ix["bm25"]["terms"], {"postings": n_post})
    rep.add("bm25 empty shards have null hash and no file", empty == exp_empty, {"empty": empty})
    rep.add("bm25 avgdl = total_dl / N", math.isclose(ix["bm25"]["avgdl"], sum(d[1] for d in docs) / len(docs),
                                                       rel_tol=0, abs_tol=1e-12))

    # G1: 03's golden queries scored from the exported shards only -------------------------------------
    gpath = root / golden_path(slice_name)
    rep.add("G1 golden file for this slice present", gpath.is_file(), str(gpath.relative_to(root)))
    if gpath.is_file():
        rep.add(*golden_check(tree, gpath))

    # T1-T4: title index (schema 2) ---------------------------------------------------------------------
    if params.schema != 1:
        title_checks(rep, tree, man, tix_obj, title_leaf_objs, corpus, params)

    # E11 licence gate, E12 provenance -------------------------------------------------------------
    acc = (man.get("licence_review") or {}).get("accepted_by_owner")
    rep.add("E11 public only with owner licence acceptance", man["public"] is False or bool(acc))
    emb = man["models"]["embedder"]
    pinned = bool(re.fullmatch(r"[0-9a-f]{40}", emb.get("revision") or ""))
    rep.add("E12 embedder pinned by 40-hex revision; snapshot_date present", pinned and bool(man.get("snapshot_date")))
    clean = not man.get("dirty") and not man["build_id"].endswith("-dirty")
    rep.add("E12 code_commit clean (waived only for test_only builds)", clean or man.get("test_only") is True,
            "dirty build: waived, test_only" if not clean else "clean")
    rep.add("E11 sample/dirty builds are marked test_only and public false",
            not (re.search(r"-s\d+", man["build_id"]) or not clean) or (man["test_only"] and man["public"] is False))
    rep.add("counts", man["counts"]["published_films"] == len(ids) and man["counts"]["neighbour_lists"] == len(got_nb)
            and man["counts"]["dna_films"] == 0 and man["counts"]["pairs"] == 0
            and "dna" not in man["kinds"] and "pairs" not in man["kinds"]
            and (params.schema == 1 or (man["counts"]["pool_films"] == len(pool_ids)
                                        and man["counts"]["bm25_docs"] == len(docs)
                                        and man["counts"]["labels"] == len(ids)
                                        and man["counts"]["poollabels"] == len(pool_ids))))

    # E9 determinism: full re-export from the same inputs, every file hash compared ----------------------
    if determinism:
        again = tree.parent / (tree.name + ".e9")
        export(root, slice_name, again, created=man["created_utc"], params=params)
        a = {p.relative_to(tree).as_posix(): sha256(p.read_bytes()) for p in tree.rglob("*") if p.is_file()}
        b = {p.relative_to(again).as_posix(): sha256(p.read_bytes()) for p in again.rglob("*") if p.is_file()}
        diff = sorted(set(a) ^ set(b)) + sorted(r for r in set(a) & set(b) if a[r] != b[r])
        shutil.rmtree(again)
        rep.add("E9 determinism: second export byte-identical (all files)", not diff,
                {"files_compared": len(a), "diff": diff[:5]})
    return rep


def labels_checks(rep: Report, tree: Path, man: dict, lix: dict, objs: dict, exp_films: dict, pool_ids: list,
                  p_re: re.Pattern):
    """L1 every film once, in shard id mod shards, sorted by id; L2 columns = the films record (t, y, l, p, tr; null
    where the record omits y/p), p matches film_p_pattern; L3 index counts (records, pool_records, p_published)."""
    d = man["kinds"]["labels"]["index"].rsplit("/", 1)[0]
    n = lix["shards"]
    rels = {i: f"{d}/{shard_stem(i, n)}.{h}.json.gz" for i, h in enumerate(lix["hashes"]) if h}
    wrong, unsorted, ragged, seen = [], [], [], {}
    for i, rel in rels.items():
        obj = objs.get(rel, {})
        if list(obj) != LABEL_KEYS or len({len(v) for v in obj.values()}) != 1:
            ragged.append(rel)
            continue
        if obj["id"] != sorted(set(obj["id"])):
            unsorted.append(rel)
        for j, tid in enumerate(obj["id"]):
            if film_shard(tid, n) != i:
                wrong.append(tid)
            seen[tid] = tuple(obj[k][j] for k in LABEL_KEYS)
    exp = {i: label_of(r) for i, r in exp_films.items()}
    rep.add("L1 labels: every published film exactly once, in shard tmdb_id mod shards; columns aligned; sorted by id; "
            "no orphan labels file",
            not wrong and not unsorted and not ragged and set(seen) == set(exp)
            and sum(len(o.get("id", [])) for o in objs.values()) == len(exp) and set(objs) == set(rels.values()),
            {"wrong_shard": wrong[:5], "unsorted": unsorted[:3], "ragged": ragged[:3], "labels": len(seen)})
    bad = [i for i, v in seen.items() if v != exp.get(i)]
    p_bad = [i for i, v in seen.items() if v[4] is not None and not p_re.fullmatch(v[4])]
    rep.add("L2 labels columns = films record (t, y, l, p, tr); p matches film_p_pattern", not bad and not p_bad,
            {"mismatch": bad[:5], "p_bad": p_bad[:5]})
    pool_tiers = lix.get("pool_tiers")
    n_pool = sum(1 for v in seen.values() if v[5] in pool_tiers)
    rep.add("L3 labels index counts (records, pool_records via pool_tiers, p_published) and pool flag",
            lix["records"] == len(seen) and lix["pool_records"] == n_pool == len(pool_ids)
            and {i for i, v in seen.items() if v[5] in pool_tiers} == set(pool_ids)
            and lix["p_published"] == sum(1 for v in seen.values() if v[4] is not None)
            and lix["columns"] == LABEL_KEYS, {"records": lix["records"], "pool": n_pool})


def pool_labels_checks(rep: Report, man: dict, pix: dict, objs: dict, exp_films: dict, pool_ids: list):
    """PL1 every pool film exactly once (no non-pool film), in shard id mod shards, columns aligned, sorted, no
    orphan file; PL2 columns = films record (t, y, l); index records/columns."""
    d = man["kinds"]["poollabels"]["index"].rsplit("/", 1)[0]
    n = pix["shards"]
    rels = {i: f"{d}/{shard_stem(i, n)}.{h}.json.gz" for i, h in enumerate(pix["hashes"]) if h}
    wrong, bad_shape, seen = [], [], {}
    for i, rel in rels.items():
        obj = objs.get(rel, {})
        if list(obj) != POOL_LABEL_KEYS or len({len(v) for v in obj.values()}) != 1 or obj["id"] != sorted(set(obj["id"])):
            bad_shape.append(rel)
            continue
        for j, tid in enumerate(obj["id"]):
            if film_shard(tid, n) != i:
                wrong.append(tid)
            seen[tid] = tuple(obj[k][j] for k in POOL_LABEL_KEYS)
    rep.add("PL1 poollabels: every pool film exactly once and no other film, in shard tmdb_id mod shards; columns "
            "aligned; sorted; no orphan file",
            not wrong and not bad_shape and set(seen) == set(pool_ids)
            and sum(len(o.get("id", [])) for o in objs.values()) == len(pool_ids) and set(objs) == set(rels.values()),
            {"wrong_shard": wrong[:5], "bad_shape": bad_shape[:3], "rows": len(seen)})
    bad = [i for i, v in seen.items() if v != label_of(exp_films[i])[:4]]
    rep.add("PL2 poollabels columns = films record (t, y, l); index records and columns",
            not bad and pix["records"] == len(pool_ids) and pix["columns"] == POOL_LABEL_KEYS, {"mismatch": bad[:5]})


def golden_check(tree: Path, gpath: Path) -> tuple[str, bool, dict]:
    g = json.loads(gpath.read_text())
    site = Site(tree)
    ix = site.ix["bm25"]
    bad = []
    for q in g["queries"]:
        toks = tokenize_v1(q["query"], set(ix["stopwords"]))
        res = site.search(q["query"])
        exp = [(e["tmdb_id"], e["score"]) for e in q["top5"]]
        ok = (toks == q["tokens"] and len(res) == q.get("n_scored", len(res))
              and [r[0] for r in res[:5]] == [e[0] for e in exp]
              and all(abs(r[1] - e[1]) <= g["score_tolerance"] for r, e in zip(res[:5], exp)))
        if q.get("score_6th") is not None:
            ok &= len(res) > 5 and abs(res[5][1] - q["score_6th"]) <= g["score_tolerance"]
        if not ok:
            bad.append(q["query"])
    return "G1 03 golden BM25 queries re-scored from exported shards", not bad, {
        "queries": len(g["queries"]), "failed": bad}


def title_checks(rep: Report, tree: Path, man: dict, tobj: dict, leaf_objs: dict, corpus: list, params: Params):
    """T1 leaves <= cap (or recorded oversize); T2 every leaf = the films with a key in its range, columns equal
    source; T3 every key of every film is found by the client lookup in the leaf range; T4 counts, order, norm."""
    d = man["kinds"]["titles"]["index"].rsplit("/", 1)[0]
    nl = len(tobj["leaves"])
    rels = [f"{d}/{shard_stem(k, nl)}.{h}.json.gz" for k, (_, h, _) in enumerate(tobj["leaves"])]
    los = [lo for lo, _, _ in tobj["leaves"]]
    sizes = [(tree / r).stat().st_size for r in rels]
    over = [los[k] for k, b in enumerate(sizes) if b > tobj["cap_bytes"]]
    rep.add("T1 every title leaf gzip <= cap_bytes (or listed as one-key oversize)",
            set(over) <= set(tobj["oversize"]) and tobj["cap_bytes"] == params.title_cap_bytes,
            {"leaves": nl, "max": max(sizes), "cap": tobj["cap_bytes"], "over": over[:5]})
    order_ok = los and los[0] == "" and all(a < b for a, b in zip(los, los[1:]))
    src = {r["id"]: r for r in corpus}
    exp: list[set] = [set() for _ in range(nl)]
    lost, n_keys = [], 0
    import bisect
    for r in corpus:
        for k in tix.keys_of(r["title"], r["original_title"]):
            n_keys += 1
            leaf = bisect.bisect_right(los, k) - 1        # the leaf whose range holds this key
            exp[leaf].add(r["id"])
            if leaf not in tix.find_leaves(k, los):
                lost.append((r["id"], k))
    rep.add("T3 client lookup (find_leaves) of every key of every film includes the leaf holding it",
            not lost and order_ok, {"lost": lost[:5], "order_ok": bool(order_ok)})
    got_bad, rec_bad, n_entries = [], [], 0
    for k, rel in enumerate(rels):
        obj = leaf_objs.get(rel)
        if obj is None:
            got_bad.append(los[k])
            continue
        ids = obj["id"]
        n_entries += len(ids)
        if set(ids) != exp[k] or len(ids) != tobj["leaves"][k][2] or ids != sorted(set(ids)):
            got_bad.append(los[k])
        for j, i in enumerate(ids):
            r = src[i]
            ot = r["original_title"] if r["original_title"] and r["original_title"] != r["title"] else None
            if (obj["t"][j], obj["ot"][j], obj["y"][j]) != (r["title"], ot, r["year"]):
                rec_bad.append(i)
    rep.add("T2 every leaf = exactly the films with a key in its range; columns equal source; sorted by id",
            not got_bad and not rec_bad and set(rels) == set(leaf_objs),
            {"bad_leaves": got_bad[:5], "bad_records": rec_bad[:5]})
    films_in = {i for o in leaf_objs.values() for i in o["id"]}
    no_key = sum(1 for r in corpus if not tix.keys_of(r["title"], r["original_title"]))
    rep.add("T4 titles index counts; every published film with a key in >= 1 leaf; norm version",
            n_entries == tobj["entries"] == man["counts"]["title_entries"] and nl == man["counts"]["title_leaves"]
            and n_keys == tobj["keys"] and len(films_in) == len(corpus) - no_key
            and tobj["norm"] == tix.NORM_VERSION,
            {"entries": n_entries, "keys": n_keys, "films_in_index": len(films_in), "films_without_key": no_key})
