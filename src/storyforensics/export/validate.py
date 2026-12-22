"""S9 validate (backend.md section 3). Runs on staging/<build_id>/ before promotion; any failed check fails the build.
Owner: 07. Checks applied to the proof slice: I4, I5, E1-E4, E6-E12, plus G1 (03's golden BM25 queries scored from the
exported shards only). Not applicable here: I1-I3 (02/03 stage checks), I6/I7 (no Story DNA, no pairs), E5 (no
Wikipedia content).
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
from .build import Inputs, export, film_record, load_published, poster_re
from .jsonfmt import N_TERM_SHARDS, X_MAX, sha256, term_shard
from .reader import Site, tokenize_v1

HASHED = re.compile(r"\.([0-9a-f]{16})\.(json|json\.gz|bin|bin\.gz)$")
GOLDEN = "experiments/retrieval/p1s/golden/bm25_proof_s5000.json"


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


def validate(root: Path, slice_name: str, tree: Path, determinism: bool = True) -> Report:
    rep = Report()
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
    refs = []
    for name, k in man["kinds"].items():
        refs += [v for kk, v in k.items() if kk != "format_version"]
    ix = {n: _load(tree / man["kinds"][n]["index"]) for n in ("films", "neighbours", "bm25")}
    for n, obj in ix.items():
        digits = 4 if n == "bm25" else 3
        ext = "json.gz" if n == "films" else "bin.gz"
        refs += [f"v1/{n}/{i:0{digits}d}.{h}.{ext}" for i, h in enumerate(obj["hashes"]) if h]
    refs.append(ix["bm25"]["docs"])
    missing = [r for r in refs if r not in on_disk]
    rep.add("E7 every referenced file exists", not missing, missing[:5])
    orphan = sorted(expect - set(refs))
    rep.add("E7 no unreferenced data file", not orphan, orphan[:5])

    # E1-E4 fields, deny lists, overview ----------------------------------------------------------------
    key_res = [re.compile(x, re.I) for x in deny["key_patterns"]]
    str_res = [re.compile(x) for x in deny["string_patterns"]]
    film_keys, card_keys, denied_keys, imdb_like, raw_hits = set(), set(), set(), [], []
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
        if rel.startswith("v1/films/") and "/index." not in rel:
            film_keys |= keys
            for r in obj:
                films_out[r["id"]] = r
        if rel.startswith("v1/cards/"):
            card_keys |= keys
    rep.add("E1 films keys on allow-list", film_keys <= set(fields["films"]), sorted(film_keys - set(fields["films"])))
    rep.add("E1 cards keys on allow-list", card_keys <= set(fields["cards"]), sorted(card_keys - set(fields["cards"])))
    written = [k for k in fields["films"] if k in film_keys | card_keys]
    rep.add("E1 fields_published = keys written", man["fields_published"] == written,
            {"manifest": man["fields_published"], "written": written})
    rep.add("E2/E3 no denied keys (imdb, rating, votes, vote_*, popularity, tagline, *_path, images)",
            not denied_keys, sorted(denied_keys))
    rep.add("E2 no IMDb-like id strings", not imdb_like, imdb_like[:5])
    rep.add("E2/E3 no 'vote_count' or 'imdb' bytes in any decompressed file", not raw_hits, raw_hits[:5])

    corpus = load_published(Inputs(root, slice_name))
    over = [i for i, r in films_out.items() if len(r["x"]) > X_MAX]
    rep.add("E4 x <= 600 code points", not over, over[:5])
    src_text = {r["id"]: r["overview"] for r in corpus}
    notprefix = [i for i, r in films_out.items() if not src_text[i].startswith(r["x"])]
    n_cut = sum(1 for i, r in films_out.items() if r["x"] != src_text[i])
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
    exp_films = {r["id"]: film_record(r, poster_re(root))[0] for r in corpus}
    rep.add("E8 films: every published film present, records equal source", films_out == exp_films,
            {"published": len(ids), "in_shards": len(films_out)})
    site = Site(tree)
    cards = site.cards()
    rep.add("E8 cards equal source (columnar, sorted by id)",
            cards == {"id": ids, "t": [exp_films[i]["t"] for i in ids], "y": [exp_films[i].get("y") for i in ids],
                      "l": [exp_films[i]["l"] for i in ids]})
    inp = Inputs(root, slice_name)
    nb = pd.read_parquet(inp.index_dir / "neighbours.parquet").sort_values(["tmdb_id", "rank"])
    exp_nb: dict[int, list] = {}
    for t, n, s, b in zip(nb.tmdb_id.tolist(), nb.neighbour_id.tolist(), nb.score_u8.tolist(), nb.src.tolist()):
        exp_nb.setdefault(int(t), []).append((int(n), int(s), int(b)))
    got_nb: dict[int, list] = {}
    flags_ok = True
    for i, h in enumerate(ix["neighbours"]["hashes"]):
        if h:
            buf = gzip.decompress((tree / f"v1/neighbours/{i:03d}.{h}.bin.gz").read_bytes())
            hd = binfmt.read_header(buf)
            flags_ok &= hd["kind"] == 1 and hd["shard"] == i and hd["flags"] & 1 == 1 and hd["format_version"] == 1
            got_nb.update(binfmt.read_neighbours(buf))
    rep.add("E8 neighbours decode = 03 parquet (all lists); header kind/shard/src flag", got_nb == {
        k: v for k, v in exp_nb.items() if k in id_set} and flags_ok, {"lists": len(got_nb)})
    k = ix["neighbours"]["k"]
    short = [t for t, v in got_nb.items() if len(v) != k]
    selfs = [t for t, v in got_nb.items() if any(n == t for n, _, _ in v)]
    unpub = sorted({n for v in got_nb.values() for n, _, _ in v} - id_set)
    rep.add("I5 every published film has a list of exactly k, no self, all neighbour ids published",
            set(got_nb) == id_set and not short and not selfs and not unpub,
            {"missing": len(id_set - set(got_nb)), "short": short[:5], "self": selfs[:5], "unpublished": unpub[:5]})

    bdir = inp.index_dir / "bm25"
    docs = site.docs()
    exp_docs = pd.read_parquet(bdir / "docs.parquet").sort_values("doc")
    rep.add("E8 bm25 docs decode = docs.parquet; I4 N = published films",
            docs == list(zip(exp_docs.tmdb_id.astype(int), exp_docs.doc_length.astype(int)))
            and ix["bm25"]["N"] == len(ids) == len(docs) and [d[0] for d in docs] == ids)
    terms = pd.read_parquet(bdir / "terms.parquet")
    post = pd.read_parquet(bdir / "postings.parquet")
    exp_post: dict[str, tuple[list, list]] = {}
    for w, d, tf in zip(post.term.tolist(), post.doc.tolist(), post.tf.tolist()):
        e = exp_post.setdefault(w, ([], []))
        e[0].append(int(d)); e[1].append(int(tf))
    df_of = dict(zip(terms.term.tolist(), terms.df.astype(int).tolist()))
    got_terms, wrong_shard, order_bad, n_post = {}, [], [], 0
    for i, h in enumerate(ix["bm25"]["hashes"]):
        if not h:
            continue
        buf = gzip.decompress((tree / f"v1/bm25/{i:04d}.{h}.bin.gz").read_bytes())
        hd = binfmt.read_header(buf)
        sh = binfmt.read_bm25_shard(buf)
        if hd["shard"] != i or hd["kind"] != 2 or not sh:
            wrong_shard.append(i)
        tl = list(sh)
        if tl != sorted(tl, key=lambda w: w.encode()):
            order_bad.append(i)
        for w, v in sh.items():
            if term_shard(w) != i:
                wrong_shard.append(w)
            got_terms[w] = v
            n_post += v[0]
    eq = (set(got_terms) == set(exp_post)
          and all(got_terms[w] == (df_of[w], *exp_post[w]) for w in exp_post))
    empty = sum(1 for h in ix["bm25"]["hashes"] if h is None)
    exp_empty = N_TERM_SHARDS - terms["shard"].nunique()
    rep.add("E8 bm25 term shards decode = terms/postings parquet; terms in their crc32 shard; sorted",
            eq and not wrong_shard and not order_bad, {"terms": len(got_terms), "wrong": wrong_shard[:5],
                                                       "order": order_bad[:5]})
    rep.add("I4 total postings and terms match the index", n_post == len(post) == ix["bm25"]["postings"]
            and len(got_terms) == ix["bm25"]["terms"], {"postings": n_post})
    rep.add("bm25 empty shards have null hash and no file", empty == exp_empty, {"empty": empty})
    rep.add("bm25 avgdl = total_dl / N", math.isclose(ix["bm25"]["avgdl"], sum(d[1] for d in docs) / len(docs),
                                                       rel_tol=0, abs_tol=1e-12))

    # G1: 03's golden queries scored from the exported shards only -------------------------------------
    gpath = root / GOLDEN
    if gpath.is_file():
        rep.add(*golden_check(tree, gpath))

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
            and "dna" not in man["kinds"] and "pairs" not in man["kinds"])

    # E9 determinism: full re-export from the same inputs, every file hash compared ----------------------
    if determinism:
        again = tree.parent / (tree.name + ".e9")
        export(root, slice_name, again, created=man["created_utc"])
        a = {p.relative_to(tree).as_posix(): sha256(p.read_bytes()) for p in tree.rglob("*") if p.is_file()}
        b = {p.relative_to(again).as_posix(): sha256(p.read_bytes()) for p in again.rglob("*") if p.is_file()}
        diff = sorted(set(a) ^ set(b)) + sorted(r for r in set(a) & set(b) if a[r] != b[r])
        shutil.rmtree(again)
        rep.add("E9 determinism: second export byte-identical (all files)", not diff,
                {"files_compared": len(a), "diff": diff[:5]})
    return rep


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
