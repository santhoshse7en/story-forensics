"""P2A (02): deterministic 50,000-film sample of the explorable set E1 for the 50K engineering proof.

E1 = films with coalesce(adult,0)=0, coalesce(video,0)=0 (video IS NULL counts as not video), non-blank title.
The sample contains every film of data/corpus/proof-s5000 (so 03's Qwen3 cache and the eval pairs carry over) and
the out-of-pool evaluation-pair members that are in E1. The rest is filled by proportional allocation over joint
strata (pool x poster x overview band x decade x language top 10 + other), largest remainder, hash order within a
stratum: sha256(f"{seed}:{tmdb_id}")[:8].

Reuses pipelines/corpus/p1s/select_sample.py (pool flags, normalisation, poster rule, hash order, git/source
fingerprint). Record columns = the proof-s5000 columns (same names and types) plus a few E1 columns.

Usage (repo root; Python with pyarrow):
  PYTHONDONTWRITEBYTECODE=1 python -I pipelines/corpus/p2a/select_e1_sample.py [--n 50000] [--seed p2a-e1-50000]
      [--db <cinematic.sqlite>] [--out data/corpus/proof-s50000] [--work data/work/pool_flags-<snapshot>.db]
      [--base data/corpus/proof-s5000]
Source DB is only ever attached as file:<path>?mode=ro. The snapshot date comes from the source's _meta table.
proof-s50000 (2026-12-15) is reproduced with --db .../cinematic.previous.sqlite; the 2026-12-22 sample is
  --out data/corpus/proof-s50000-2026-12-22 (default --db).
If the base corpus is from an older snapshot, base films that left E1 are dropped (listed in the manifest) and the
pairs.csv source columns (titles, in_pool, overview_copy, ...) are recomputed from the current source.
"""
import argparse, csv, hashlib, io, json, sqlite3, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "p1s"))
from select_sample import (DEFAULT_DB, INDIAN7, build_flags, default_work, git_info, hkey, norm,  # noqa: E402
                           overview_copy, poster_ok, POSTER_RE, ro_uri)

TOP_LANGS = 10
OV_BANDS = ["none", "lt40", "40_149", "150_299", "300p"]
E1_WHERE = ("coalesce(m.adult,0)=0 and coalesce(m.video,0)=0 and trim(coalesce(m.title,''))<>''")


def ov_band(n):
    return "none" if n == 0 else "lt40" if n < 40 else "40_149" if n < 150 else "150_299" if n < 300 else "300p"


def decade(year):
    if year is None:
        return "none"
    if year < 1900:
        return "lt1900"
    if year >= 2020:
        return "2020s+"  # includes 8 future-dated films (2030s, 2090s)
    return f"{year // 10 * 10}s"


def year_of(rd):
    return int(rd[:4]) if rd and rd[:4].isdigit() else None


def allocate(cells, forced, n):
    """Fill count per cell so that forced + fill tracks cells[c] / N * n.
    ideal = max(0, share * n - forced); scaled to the remaining budget; largest remainder (ties by cell key);
    never more than the cell's free films (cells[c] - forced[c])."""
    total = sum(cells.values())
    budget = n - sum(forced.values())
    if budget < 0:
        raise SystemExit(f"forced films exceed n by {-budget}")
    ideal = {c: max(0.0, cells[c] / total * n - forced.get(c, 0)) for c in cells}
    z = sum(ideal.values())
    raw = {c: ideal[c] / z * budget for c in cells}
    alloc = {c: min(int(raw[c]), cells[c] - forced.get(c, 0)) for c in cells}
    order = sorted(cells, key=lambda c: (-(raw[c] - int(raw[c])), c))
    left = budget - sum(alloc.values())
    while left > 0:
        moved = False
        for c in order:
            if left and alloc[c] < cells[c] - forced.get(c, 0):
                alloc[c] += 1
                left -= 1
                moved = True
        if not moved:
            raise SystemExit("not enough free films to fill the budget")
    return alloc


def fetch_records(W, ids, meta, extra):
    """Corpus records for ids (same fields as proof-s5000). meta: tmdb_id -> dict from the E1 pass."""
    W.execute("drop table if exists temp.s")
    W.execute("create temp table s(tmdb_id integer primary key)")
    W.executemany("insert into temp.s values (?)", [(t,) for t in ids])
    gen, dirs = {}, {}
    for t, g in W.execute("select g.tmdb_id, g.genre_id from src.movie_genres g join temp.s using(tmdb_id) "
                          "order by g.tmdb_id, g.[order], g.genre_id"):
        gen.setdefault(t, []).append(g)
    for t, pid, name in W.execute("select c.tmdb_id, c.person_id, p.name from src.crew c join temp.s using(tmdb_id) "
                                  "join src.people p using(person_id) where c.job='Director' order by c.tmdb_id, c.rowid"):
        lst = dirs.setdefault(t, [])
        if pid not in [x[0] for x in lst]:
            lst.append((pid, name))
    rows = W.execute("select m.tmdb_id, m.title, m.original_title, m.release_date, m.original_language, m.runtime, "
                     "coalesce(m.vote_count,0), m.overview, nullif(m.poster_path,'') "
                     "from src.movies m join temp.s using(tmdb_id)").fetchall()
    recs, bad = [], []
    for t, title, ot, rd, lang, rt, vc, ov, pp in sorted(rows):
        if not poster_ok(pp):
            bad.append({"tmdb_id": t, "poster_path": pp})
            pp = None
        on = norm(ov)
        m = meta[t]
        if m["in_pool"]:
            tier = "dense_dna" if len(on) >= 300 and (vc >= 10 or lang in INDIAN7) else "dense"
        elif m["primary_reason"] == "6_overview_lt_150" and len(on) >= 40:
            tier = "lexical"  # DA §3: passes rules 1-5, overview 40-149: BM25/title only, never a candidate
        else:
            tier = "none"
        recs.append({
            "id": t, "title": title, "original_title": ot, "year": year_of(rd),
            "release_date": rd or None, "original_language": lang,
            "genre_ids": gen.get(t, []), "runtime": rt if rt else None,
            "director_names": [n for _, n in dirs.get(t, [])[:2]], "poster_path": pp,
            "overview": on, "overview_raw_differs": on != (ov or ""), "overview_len": len(on),
            "text_md5": hashlib.md5(on.encode("utf-8")).hexdigest(),
            "tier": tier, "vote_count": vc, "in_pool": m["in_pool"], **extra(t, m)})
    return recs, bad


def schema():
    import pyarrow as pa
    return pa.schema([
        ("id", pa.int64()), ("title", pa.string()), ("original_title", pa.string()), ("year", pa.int16()),
        ("release_date", pa.string()), ("original_language", pa.string()), ("genre_ids", pa.list_(pa.int16())),
        ("runtime", pa.int16()), ("director_names", pa.list_(pa.string())), ("poster_path", pa.string()),
        ("overview", pa.string()), ("overview_raw_differs", pa.bool_()), ("overview_len", pa.int32()),
        ("text_md5", pa.string()), ("tier", pa.string()), ("vote_count", pa.int32()), ("in_pool", pa.bool_()),
        ("sample_reason", pa.string()), ("stratum", pa.string()), ("snapshot_date", pa.string()),
        ("build_id", pa.string()), ("builder_git_sha", pa.string()),
        # E1 columns (new in proof-s50000)
        ("primary_reason", pa.string()), ("in_s5000", pa.bool_()), ("ov_band", pa.string()),
        ("decade", pa.string()), ("lang_group", pa.string())])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=50000)
    ap.add_argument("--seed", default="p2a-e1-50000")
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--out", default=str(ROOT / "data/corpus/proof-s50000"))
    ap.add_argument("--work", default=None, help="default data/work/pool_flags-<source snapshot>.db")
    ap.add_argument("--base", default=str(ROOT / "data/corpus/proof-s5000"))
    a = ap.parse_args()
    db, out, base = (Path(x).resolve() for x in (a.db, a.out, a.base))
    work = Path(a.work).resolve() if a.work else default_work(db)
    for p in (out, work):
        if "cinematic-universe" in str(p):
            raise SystemExit("refusing to write under cinematic-universe")
    fp = build_flags(db, work, False)

    import pyarrow as pa, pyarrow.parquet as pq
    bman = json.loads((base / "manifest.json").read_text())
    for f, v in bman["files"].items():  # base corpus must be the one its manifest describes
        if hashlib.sha256((base / f).read_bytes()).hexdigest() != v["sha256"]:
            raise SystemExit(f"base {f} sha256 differs from its manifest")
    bt = pq.read_table(base / "corpus.parquet", columns=["id", "sample_reason", "text_md5"]).to_pylist()
    base_reason = {r["id"]: r["sample_reason"] for r in bt}
    base_md5 = {r["id"]: r["text_md5"] for r in bt}
    with open(base / "pairs.csv", encoding="utf-8", newline="") as fh:
        rd = csv.DictReader(fh)
        cols, prs = rd.fieldnames, list(rd)
    members = sorted({int(p[x]) for p in prs for x in ("a", "b")})

    W = sqlite3.connect(work, uri=True)
    W.execute(f"ATTACH '{ro_uri(db)}' AS src")
    # --- E1 pass: one row per film, strata keys ---
    meta = {}
    for t, lang, rd, ov, pp, pr in W.execute(
            "select m.tmdb_id, m.original_language, m.release_date, m.overview, nullif(m.poster_path,''), "
            f"f.primary_reason from src.movies m join fr f using(tmdb_id) where {E1_WHERE}"):
        meta[t] = {"lang": lang, "in_pool": pr == "in_pool", "primary_reason": pr,
                   "poster": pp is not None and poster_ok(pp), "ov_band": ov_band(len(norm(ov))),
                   "decade": decade(year_of(rd))}
    lang_n = {}
    for m in meta.values():
        lang_n[m["lang"]] = lang_n.get(m["lang"], 0) + 1
    top = [l for l, _ in sorted(lang_n.items(), key=lambda kv: (-kv[1], kv[0]))[:TOP_LANGS]]
    for m in meta.values():
        m["lang_group"] = m["lang"] if m["lang"] in top else "other"
        m["cell"] = ("pool" if m["in_pool"] else "nonpool", "poster" if m["poster"] else "no_poster",
                     m["ov_band"], m["decade"], m["lang_group"])
    N = len(meta)

    # --- forced: all proof-s5000 films still in E1 + every other eval-pair member that is in E1 ---
    # Same snapshot as the base: no base film may leave E1. Newer snapshot: films that left E1 are dropped and listed.
    base_dropped = sorted(set(base_reason) - set(meta))
    if base_dropped and bman["source"]["snapshot"] == fp["snapshot"]:
        raise SystemExit(f"{len(base_dropped)} proof-s5000 films not in E1: {base_dropped[:5]}")
    forced = {t: ("s5000_fill" if r == "fill" else r) for t, r in base_reason.items() if t in meta}
    # pair_nonpool: pair member outside the pool; pair_member: in the pool now but not in the base sample
    pair_nonpool = sorted(t for t in members if t in meta and t not in forced)
    for t in pair_nonpool:
        forced[t] = "pair_nonpool" if not meta[t]["in_pool"] else "pair_member"
    cells, fcells = {}, {}
    for t, m in meta.items():
        cells[m["cell"]] = cells.get(m["cell"], 0) + 1
    for t in forced:
        fcells[meta[t]["cell"]] = fcells.get(meta[t]["cell"], 0) + 1
    need = allocate(cells, fcells, a.n)
    by_cell = {}
    for t, m in meta.items():
        if t not in forced:
            by_cell.setdefault(m["cell"], []).append(t)
    sample = dict(forced)
    for c, k in need.items():
        if k:
            for t in sorted(by_cell[c], key=lambda t: (hkey(a.seed, t), t))[:k]:
                sample[t] = "fill"
    assert len(sample) == a.n, len(sample)

    head, dirty = git_info()
    script_sha = hashlib.sha256(Path(__file__).read_bytes() + (HERE.parent / "p1s/select_sample.py").read_bytes()
                                ).hexdigest()
    h8 = hashlib.sha256(json.dumps({"source": fp, "git": head, "script": script_sha, "seed": a.seed, "n": a.n,
                                    "base": bman["build_id"]}, sort_keys=True).encode()).hexdigest()[:8]
    build_id = f"{fp['snapshot']}-{h8}-s{a.n}" + ("-dirty" if dirty else "")

    def extra(t, m):
        return {"sample_reason": sample[t], "stratum": "/".join(m["cell"]), "snapshot_date": fp["snapshot"],
                "build_id": build_id, "builder_git_sha": head, "primary_reason": m["primary_reason"],
                "in_s5000": t in base_reason, "ov_band": m["ov_band"], "decade": m["decade"],
                "lang_group": m["lang_group"]}
    recs, bad_posters = fetch_records(W, sorted(sample), meta, extra)
    assert len(recs) == a.n
    out.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(recs, schema=schema()), out / "corpus.parquet")

    # pairs.csv: proof-s5000 pairs (01's relations, tags, remake_group kept); every source-derived column (titles,
    # language, year, in_pool, same_overview, rule-6 overview_copy/ratio) recomputed from this source, and the
    # *_in_sample columns for this sample. On the base's own snapshot this reproduces the base values.
    ids = set(sample)
    q = ",".join(map(str, members))
    src = {t: (ti, l, y, ov) for t, ti, l, y, ov in W.execute(
        "select tmdb_id, title, original_language, substr(release_date,1,4), coalesce(overview,'') "
        f"from src.movies where tmdb_id in ({q})")}
    inpool = {t for (t,) in W.execute(f"select tmdb_id from fr where primary_reason='in_pool' and tmdb_id in ({q})")}
    def s3(t):
        v = src.get(t)
        return ("", "", "") if v is None else tuple("" if x is None else x for x in v[:3])
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\r\n")
    w.writeheader()
    for p in prs:
        A, B = int(p["a"]), int(p["b"])
        oa, ob = (src[t][3] if t in src else None for t in (A, B))
        oc, orat = overview_copy(oa, ob)
        (p["a_title"], p["a_lang"], p["a_year"]), (p["b_title"], p["b_lang"], p["b_year"]) = s3(A), s3(B)
        p.update(a_in_pool=int(A in inpool), b_in_pool=int(B in inpool), a_in_sample=int(A in ids),
                 b_in_sample=int(B in ids), both_in_sample=int(A in ids and B in ids),
                 same_overview=int(oa is not None and ob is not None and
                                   hashlib.md5(norm(oa).encode()).digest() == hashlib.md5(norm(ob).encode()).digest()),
                 overview_copy=oc, overview_ratio="" if orat is None else f"{orat:.4f}")
        w.writerow(p)
    (out / "pairs.csv").write_bytes(buf.getvalue().encode("utf-8"))
    (out / "genres.json").write_bytes((base / "genres.json").read_bytes())

    # --- representativeness tables: E1 share vs sample share per marginal ---
    def marg(key, levels):
        e1, sm = {}, {}
        for t, m in meta.items():
            e1[m[key]] = e1.get(m[key], 0) + 1
        for t in sample:
            sm[meta[t][key]] = sm.get(meta[t][key], 0) + 1
        return [{"level": lv, "e1": e1.get(lv, 0), "e1_share": round(e1.get(lv, 0) / N, 5), "sample": sm.get(lv, 0),
                 "sample_share": round(sm.get(lv, 0) / a.n, 5)} for lv in levels]
    for m in meta.values():
        m["pool"] = "pool" if m["in_pool"] else "nonpool"
        m["poster_s"] = "poster" if m["poster"] else "no_poster"
    decs = ["lt1900"] + [f"{d}s" for d in range(1900, 2020, 10)] + ["2020s+", "none"]
    marginals = {"pool": marg("pool", ["pool", "nonpool"]), "poster": marg("poster_s", ["poster", "no_poster"]),
                 "ov_band": marg("ov_band", OV_BANDS), "decade": marg("decade", decs),
                 "lang_group": marg("lang_group", top + ["other"])}
    clipped = sorted("/".join(c) for c in cells if fcells.get(c, 0) > cells[c] / N * a.n + 1)
    reasons = {}
    for v in sample.values():
        reasons[v] = reasons.get(v, 0) + 1
    tiers = {}
    for r in recs:
        tiers[r["tier"]] = tiers.get(r["tier"], 0) + 1
    manifest = {
        "build_id": build_id, "builder_git_sha": head, "dirty_worktree": dirty, "script_sha256": script_sha,
        "seed": a.seed, "n": a.n, "source": fp, "source_path": str(db), "work_db": str(work),
        "e1_size": N, "e1_rule": E1_WHERE,
        "pool_size_in_e1": sum(m["in_pool"] for m in meta.values()),
        "base": {"dir": str(base.relative_to(ROOT)) if base.is_relative_to(ROOT) else str(base),
                 "build_id": bman["build_id"], "n": len(base_reason),
                 "corpus_sha256": bman["files"]["corpus.parquet"]["sha256"], "snapshot": bman["source"]["snapshot"],
                 "dropped_not_in_e1": base_dropped,
                 "text_md5_changed": sorted(r["id"] for r in recs if r["id"] in base_md5
                                            and r["text_md5"] != base_md5[r["id"]])},
        "hash_order": "sha256(f'{seed}:{tmdb_id}')[:8] big-endian, ascending, within joint cell",
        "strata_dims": ["pool", "poster", "ov_band (normalised overview length)", "decade (release_date year)",
                        f"lang_group (top {TOP_LANGS} original_language in E1 + other)"],
        "top_languages": top, "cells": len(cells), "cells_sampled": sum(1 for c in cells if fcells.get(c, 0) + need[c]),
        "cells_forced_over_target": clipped,
        "sample_reason_counts": reasons, "tier_counts": tiers, "pair_nonpool_added": pair_nonpool,
        "marginals": marginals,
        "poster_path": {"pattern": POSTER_RE.pattern, "with_poster": sum(r["poster_path"] is not None for r in recs),
                        "null": sum(r["poster_path"] is None for r in recs), "invalid_dropped": bad_posters,
                        "url_template": "https://image.tmdb.org/t/p/{size}{poster_path}", "rehosted": False},
        "files": {}}
    for f in ("corpus.parquet", "pairs.csv", "genres.json"):
        b = (out / f).read_bytes()
        manifest["files"][f] = {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("build_id", "e1_size", "pool_size_in_e1", "sample_reason_counts",
                                                "tier_counts", "cells", "cells_sampled")}, indent=1))


if __name__ == "__main__":
    main()
