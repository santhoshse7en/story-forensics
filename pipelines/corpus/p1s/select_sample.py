"""P1 proof slice, step S1 (02): select a deterministic 5,000-film sample of the comparison pool and write a small
corpus for 03/07/08/09.

Usage (from the repo root; Python with pandas/pyarrow):
  PYTHONDONTWRITEBYTECODE=1 python -I pipelines/corpus/p1s/select_sample.py [--n 5000] [--seed p1s-5000]
      [--db <cinematic.sqlite>] [--out data/corpus/proof-s5000] [--work data/work/pool_flags-<snapshot>.db] [--rebuild-flags]
The snapshot date comes from the source's _meta table, never from this code. proof-s5000 was built from the
2026-12-15 snapshot: reproduce it with --db .../cinematic.previous.sqlite.

Source DB is only ever attached as file:<path>?mode=ro. All writes go under the repo's gitignored data/ dir.
Pool = pipelines/corpus/p1/pool_flags.sql (primary_reason = 'in_pool'), docs/data/P1_DATA_ARCHITECTURE.md §2.
"""
import argparse, csv, hashlib, json, math, os, re, sqlite3, subprocess, sys, unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_pairs import all_pairs  # noqa: E402

DEFAULT_DB = "/Users/santhosh.kumar/Documents/GitHub_Personal/cinematic-universe/data/tmdb/cinematic.sqlite"
FLAGS_SQL = ROOT / "pipelines/corpus/p1/pool_flags.sql"
INDIAN7 = ["hi", "ta", "te", "ml", "kn", "bn", "mr"]
REASON_COLS = ["r_adult", "r_video", "r_doc", "r_runtime_missing", "r_runtime_short", "r_overview_short",
               "r_boilerplate", "r_duplicate", "r_nonnarr"]


def ro_uri(path):
    return f"file:{Path(path).resolve()}?mode=ro"


def norm(x):
    """DA §1: NFC; CR and NBSP to space; collapse all Unicode whitespace; trim."""
    x = unicodedata.normalize("NFC", x or "").replace("\r", " ").replace(" ", " ")
    return re.sub(r"\s+", " ", x).strip()


# TMDB image path: one leading slash, no further slash/whitespace/scheme, image extension. Hot-linked by the site as
# https://image.tmdb.org/t/p/<size><poster_path>; never rehosted (owner decision 2026-12-22).
POSTER_RE = re.compile(r"^/[A-Za-z0-9_\-]+\.(jpg|jpeg|png|webp|svg)$")


def poster_ok(x):
    return x is None or bool(POSTER_RE.match(x))


def lnorm(x):
    """EVAL §1 rule 6 l(x): norm(), NFKC, casefold, non-word non-space chars to space, collapse whitespace."""
    x = unicodedata.normalize("NFKC", norm(x)).casefold()
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", x)).strip()


def overview_copy(a, b):
    """EVAL §1 rule 6 on raw overviews a, b (None = film not in snapshot). Returns (tag, ratio)."""
    if a is None or b is None:
        return "", None
    if hashlib.md5(norm(a).encode()).digest() == hashlib.md5(norm(b).encode()).digest():
        return "identical", 1.0
    import difflib
    r = difflib.SequenceMatcher(None, lnorm(a), lnorm(b), autojunk=False).ratio()
    return ("near_identical" if r >= 0.90 else ""), r


def hkey(seed, tmdb_id):
    return int.from_bytes(hashlib.sha256(f"{seed}:{tmdb_id}".encode()).digest()[:8], "big")


def source_meta(db):
    """The source's own _meta table (snapshot date, built_utc, films, ...). Never hard-code the snapshot."""
    con = sqlite3.connect(ro_uri(db), uri=True)
    meta = dict(con.execute("select key, value from _meta"))
    con.close()
    return meta


def source_fp(db):
    """Source fingerprint: _meta snapshot/built_utc/films + file size/mtime. The key set is frozen (it feeds build ids
    and the flag-db reuse check); the file path goes into manifests separately as source_path."""
    meta = source_meta(db)
    st = os.stat(db)
    return {"snapshot": meta["snapshot"], "built_utc": meta["built_utc"], "films": int(meta["films"]),
            "size": st.st_size, "mtime": int(st.st_mtime)}


def default_work(db):
    """Pool-flag work db keyed by the source snapshot, so two snapshots never share one flag table."""
    return ROOT / f"data/work/pool_flags-{source_meta(db)['snapshot']}.db"


def check_flags_fp(work, db):
    """Return (ok, detail): the work db's stored fingerprint equals the source's current fingerprint."""
    con = sqlite3.connect(ro_uri(work), uri=True)
    try:
        old = json.loads(con.execute("select v from p1s_meta where k='fp'").fetchone()[0])
    except (sqlite3.Error, TypeError):
        old = None
    con.close()
    want = dict(source_fp(db), sql_sha256=hashlib.sha256(FLAGS_SQL.read_text().encode()).hexdigest())
    return old == want, f"work {old and old.get('snapshot')} vs source {want['snapshot']}"


def build_flags(db, work, rebuild):
    """Run pool_flags.sql into the work db (source attached read-only). Reused if source and SQL are unchanged."""
    sql = FLAGS_SQL.read_text()
    fp = dict(source_fp(db), sql_sha256=hashlib.sha256(sql.encode()).hexdigest())
    if work.exists() and not rebuild:
        con = sqlite3.connect(work)
        try:
            old = json.loads(con.execute("select v from p1s_meta where k='fp'").fetchone()[0])
        except sqlite3.Error:
            old = None
        con.close()
        if old == fp:
            return fp
    work.parent.mkdir(parents=True, exist_ok=True)
    if work.exists():
        work.unlink()
    lines = [l for l in sql.splitlines() if not l.startswith(".")]  # drop sqlite3 CLI dot-commands
    lines = [f"ATTACH '{ro_uri(db)}' AS src;" if l.startswith("ATTACH ") else l for l in lines]
    assert sum(l.startswith("ATTACH ") for l in lines) == 1 and "mode=ro" in "\n".join(lines)
    con = sqlite3.connect(work, uri=True)
    con.executescript("\n".join(lines))
    con.execute("create table p1s_meta(k text primary key, v text)")
    con.execute("insert into p1s_meta values('fp', ?)", (json.dumps(fp, sort_keys=True),))
    con.commit()
    con.close()
    return fp


def git_info():
    def g(*a):
        return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True).stdout.strip()
    return g("rev-parse", "HEAD"), bool(g("status", "--porcelain"))


def allocate(pool_strata, forced_strata, n, n_forced):
    """Fill counts per stratum. Indian strata: at least ceil(pool share * n) films in total.
    Other strata: share the remaining budget in proportion to (pool share * n - already forced), largest remainder."""
    total = sum(pool_strata.values())
    need = {}
    for s, p in pool_strata.items():
        if s[0] in INDIAN7:
            need[s] = max(0, math.ceil(p / total * n) - forced_strata.get(s, 0))
    budget = n - n_forced - sum(need.values())
    if budget < 0:
        raise SystemExit(f"forced films + Indian floors exceed n by {-budget}")
    rest = [s for s in pool_strata if s[0] not in INDIAN7]
    ideal = {s: max(0.0, pool_strata[s] / total * n - forced_strata.get(s, 0)) for s in rest}
    z = sum(ideal.values())
    raw = {s: ideal[s] / z * budget for s in rest}
    alloc = {s: int(raw[s]) for s in rest}
    for s in sorted(rest, key=lambda s: (-(raw[s] - alloc[s]), s))[: budget - sum(alloc.values())]:
        alloc[s] += 1
    need.update(alloc)
    return need


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=5000)
    ap.add_argument("--seed", default="p1s-5000")
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--out", default=str(ROOT / "data/corpus/proof-s5000"))
    ap.add_argument("--work", default=None, help="default data/work/pool_flags-<source snapshot>.db")
    ap.add_argument("--rebuild-flags", action="store_true")
    a = ap.parse_args()
    db, out = Path(a.db).resolve(), Path(a.out).resolve()
    work = Path(a.work).resolve() if a.work else default_work(db)
    for p in (out, work):
        if "cinematic-universe" in str(p):
            raise SystemExit("refusing to write under cinematic-universe")
    fp = build_flags(db, work, a.rebuild_flags)

    W = sqlite3.connect(work, uri=True)
    W.execute(f"ATTACH '{ro_uri(db)}' AS src")
    genred = {r[0] for r in W.execute("select distinct tmdb_id from src.movie_genres")}
    pool = {}  # tmdb_id -> (lang, has_genre)
    for t, lang in W.execute("select tmdb_id, lang from fr where primary_reason='in_pool'"):
        pool[t] = (lang if lang in INDIAN7 else "other", t in genred)

    pairs, reason_by_id = all_pairs()
    members = set(reason_by_id)
    q = ",".join(map(str, members))
    flags = {r[0]: r[1:] for r in W.execute(
        f"select tmdb_id, primary_reason, olen, {', '.join(REASON_COLS)} from fr where tmdb_id in ({q})")}
    excluded = []
    for t in sorted(members - set(pool)):
        f = flags.get(t)
        reasons = [c[2:] for c, v in zip(REASON_COLS, f[2:]) if v] if f else ["not_in_snapshot"]
        excluded.append({"tmdb_id": t, "origin": reason_by_id[t], "primary_reason": f[0] if f else None,
                         "overview_trim_len": f[1] if f else None, "all_reasons": reasons})
    forced = {t: reason_by_id[t] for t in members if t in pool}

    strata = lambda t: (pool[t][0], "genre" if pool[t][1] else "no_genre")
    pool_strata, forced_strata = {}, {}
    for t in pool:
        pool_strata[strata(t)] = pool_strata.get(strata(t), 0) + 1
    for t in forced:
        forced_strata[strata(t)] = forced_strata.get(strata(t), 0) + 1
    need = allocate(pool_strata, forced_strata, a.n, len(forced))
    by_stratum = {}
    for t in pool:
        if t not in forced:
            by_stratum.setdefault(strata(t), []).append(t)
    sample = dict(forced)
    for s, k in need.items():
        cand = sorted(by_stratum.get(s, []), key=lambda t: (hkey(a.seed, t), t))
        if len(cand) < k:
            raise SystemExit(f"stratum {s} has {len(cand)} < {k}")
        for t in cand[:k]:
            sample[t] = "fill"
    assert len(sample) == a.n, len(sample)

    # --- fetch fields for the sample (read-only source) ---
    W.execute("create temp table s(tmdb_id integer primary key)")
    W.executemany("insert into temp.s values (?)", [(t,) for t in sample])
    rows = W.execute("select m.tmdb_id, m.title, m.original_title, m.release_date, m.original_language, m.runtime, "
                     "coalesce(m.vote_count,0), m.overview, nullif(m.poster_path,'') from src.movies m join temp.s using(tmdb_id)").fetchall()
    gen = {}
    for t, g in W.execute("select g.tmdb_id, g.genre_id from src.movie_genres g join temp.s using(tmdb_id) "
                          "order by g.tmdb_id, g.[order], g.genre_id"):
        gen.setdefault(t, []).append(g)
    dirs = {}
    for t, pid, name in W.execute("select c.tmdb_id, c.person_id, p.name from src.crew c join temp.s using(tmdb_id) "
                                  "join src.people p using(person_id) where c.job='Director' order by c.tmdb_id, c.rowid"):
        lst = dirs.setdefault(t, [])
        if pid not in [x[0] for x in lst]:
            lst.append((pid, name))
    genres = {str(i): n for i, n in W.execute("select genre_id, name from src.genres order by genre_id")}

    head, dirty = git_info()
    script_sha = hashlib.sha256(Path(__file__).read_bytes() + (Path(__file__).parent / "eval_pairs.py").read_bytes()
                                ).hexdigest()
    h8 = hashlib.sha256(json.dumps({"source": fp, "git": head, "script": script_sha, "seed": a.seed, "n": a.n},
                                   sort_keys=True).encode()).hexdigest()[:8]
    build_id = f"{fp['snapshot']}-{h8}-s{a.n}" + ("-dirty" if dirty else "")

    recs = []
    bad_posters = []
    for t, title, ot, rd, lang, rt, vc, ov, pp in sorted(rows):
        if not poster_ok(pp):
            bad_posters.append({"tmdb_id": t, "poster_path": pp})
            pp = None  # invalid paths are dropped, not repaired; listed in the manifest
        on = norm(ov)
        tier = "dense_dna" if len(on) >= 300 and (vc >= 10 or lang in INDIAN7) else "dense"
        recs.append({
            "id": t, "title": title, "original_title": ot,
            "year": int(rd[:4]) if rd and rd[:4].isdigit() else None,
            "release_date": rd or None, "original_language": lang,
            "genre_ids": gen.get(t, []), "runtime": rt if rt else None,
            "director_names": [n for _, n in dirs.get(t, [])[:2]], "poster_path": pp,
            "overview": on, "overview_raw_differs": on != (ov or ""), "overview_len": len(on),
            "text_md5": hashlib.md5(on.encode("utf-8")).hexdigest(),
            "tier": tier, "vote_count": vc, "in_pool": True,
            "sample_reason": sample[t], "stratum": "/".join(strata(t)),
            "snapshot_date": fp["snapshot"], "build_id": build_id, "builder_git_sha": head,
        })

    import pyarrow as pa, pyarrow.parquet as pq
    schema = pa.schema([
        ("id", pa.int64()), ("title", pa.string()), ("original_title", pa.string()), ("year", pa.int16()),
        ("release_date", pa.string()), ("original_language", pa.string()), ("genre_ids", pa.list_(pa.int16())),
        ("runtime", pa.int16()), ("director_names", pa.list_(pa.string())), ("poster_path", pa.string()), ("overview", pa.string()),
        ("overview_raw_differs", pa.bool_()), ("overview_len", pa.int32()), ("text_md5", pa.string()),
        ("tier", pa.string()), ("vote_count", pa.int32()), ("in_pool", pa.bool_()), ("sample_reason", pa.string()),
        ("stratum", pa.string()), ("snapshot_date", pa.string()), ("build_id", pa.string()),
        ("builder_git_sha", pa.string())])
    out.mkdir(parents=True, exist_ok=True)
    pq.write_table(pa.Table.from_pylist(recs, schema=schema), out / "corpus.parquet")

    info = {r["id"]: r for r in recs}
    tl = {t: (ti, l, rd) for t, ti, l, rd in W.execute(
        f"select tmdb_id, title, original_language, substr(release_date,1,4) from src.movies where tmdb_id in ({q})")}
    rawov = dict(W.execute(f"select tmdb_id, coalesce(overview,'') from src.movies where tmdb_id in ({q})"))
    md5 = {t: hashlib.md5(norm(o).encode()).hexdigest() for t, o in rawov.items()}
    # remake_group: connected component over remake + remake_candidate edges (id = smallest member), so 09 can
    # treat chain members as mutual positives (EVAL §1 rules 2-3). Empty for other relations.
    parent = {}
    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for p in pairs:
        if p["relation"] in ("remake", "remake_candidate"):
            ra, rb = find(p["a"]), find(p["b"])
            parent[max(ra, rb)] = min(ra, rb)
    with open(out / "pairs.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["a", "b", "relation", "tags", "source_ref", "a_title", "a_lang", "a_year", "b_title", "b_lang",
                    "b_year", "a_in_pool", "b_in_pool", "a_in_sample", "b_in_sample", "both_in_sample",
                    "same_overview", "remake_group", "overview_copy", "overview_ratio"])
        for p in sorted(pairs, key=lambda p: (p["relation"], p["a"], p["b"])):
            A, B = p["a"], p["b"]
            ta, tb = tl.get(A, (None,) * 3), tl.get(B, (None,) * 3)
            oc, orat = overview_copy(rawov.get(A), rawov.get(B))
            grp = find(A) if p["relation"] in ("remake", "remake_candidate") else ""
            w.writerow([A, B, p["relation"], p["tags"], p["source_ref"], *ta, *tb, int(A in pool), int(B in pool),
                        int(A in info), int(B in info), int(A in info and B in info),
                        int(md5.get(A) is not None and md5.get(A) == md5.get(B)), grp,
                        oc, "" if orat is None else f"{orat:.4f}"])
    (out / "genres.json").write_text(json.dumps(genres, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    pool_n = len(pool)
    lang_pool = {l: sum(v for s, v in pool_strata.items() if s[0] == l) for l in INDIAN7 + ["other"]}
    lang_samp = {l: sum(1 for r in recs if r["stratum"].split("/")[0] == l) for l in INDIAN7 + ["other"]}
    manifest = {
        "build_id": build_id, "builder_git_sha": head, "dirty_worktree": dirty, "script_sha256": script_sha,
        "seed": a.seed, "n": a.n, "source": fp, "source_path": str(db), "work_db": str(work), "pool_size": pool_n,
        "hash_order": "sha256(f'{seed}:{tmdb_id}')[:8] big-endian, ascending",
        "sample_reason_counts": {k: sum(1 for v in sample.values() if v == k)
                                 for k in ("pilot", "eval_pair", "indian_pair", "fill")},
        "strata": [{"stratum": "/".join(s), "pool": pool_strata[s], "pool_share": round(pool_strata[s] / pool_n, 5),
                    "forced": forced_strata.get(s, 0), "fill": need.get(s, 0),
                    "sample": forced_strata.get(s, 0) + need.get(s, 0),
                    "sample_share": round((forced_strata.get(s, 0) + need.get(s, 0)) / a.n, 5)}
                   for s in sorted(pool_strata)],
        "language": {l: {"pool": lang_pool[l], "pool_share": round(lang_pool[l] / pool_n, 5), "sample": lang_samp[l],
                         "sample_share": round(lang_samp[l] / a.n, 5)} for l in lang_pool},
        "pair_members_not_in_pool": excluded,
        "poster_path": {"pattern": POSTER_RE.pattern, "with_poster": sum(r["poster_path"] is not None for r in recs),
                        "null": sum(r["poster_path"] is None for r in recs), "invalid_dropped": bad_posters,
                        "url_template": "https://image.tmdb.org/t/p/{size}{poster_path}", "rehosted": False},
        "files": {}}
    for f in ("corpus.parquet", "pairs.csv", "genres.json"):
        b = (out / f).read_bytes()
        manifest["files"][f] = {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: manifest[k] for k in ("build_id", "pool_size", "sample_reason_counts")}, indent=1))


if __name__ == "__main__":
    main()
