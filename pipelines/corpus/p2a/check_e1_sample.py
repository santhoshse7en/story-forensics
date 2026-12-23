"""Self-check for an E1 sample (proof-s50000, proof-s50000-<snapshot>) (02). Exits non-zero on any failed check.
Usage: PYTHONDONTWRITEBYTECODE=1 python -I pipelines/corpus/p2a/check_e1_sample.py [out_dir] [work_db] [base_dir]
           [--db <cinematic.sqlite>] [--snapshot YYYY-MM-DD]
Recomputes E1 and the strata from the source (read-only) instead of trusting the manifest. The source is --db, else
the manifest's source_path, else the default path; its _meta snapshot must equal the manifest's (and --snapshot if
given). The work db defaults to data/work/pool_flags-<snapshot>.db and its fingerprint must match the source.
Old proof-s50000 (2026-12-15): --db ../cinematic-universe/data/tmdb/cinematic.previous.sqlite
"""
import argparse, csv, hashlib, json, os, sqlite3, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
from select_e1_sample import DEFAULT_DB, E1_WHERE, decade, norm, ov_band, poster_ok, ro_uri, year_of  # noqa: E402
from select_sample import check_flags_fp, default_work, overview_copy, source_fp, source_meta  # noqa: E402
import pyarrow.parquet as pq

ap = argparse.ArgumentParser()
ap.add_argument("out", nargs="?", default=str(ROOT / "data/corpus/proof-s50000"))
ap.add_argument("work", nargs="?", default=None)
ap.add_argument("base", nargs="?", default=str(ROOT / "data/corpus/proof-s5000"))
ap.add_argument("--db", default=None)
ap.add_argument("--snapshot", default=None)
A = ap.parse_args()
out, base = Path(A.out), Path(A.base)
TOL = 0.002  # 0.2 percentage points per marginal level
man = json.loads((out / "manifest.json").read_text())
DB = Path(A.db or man.get("source_path") or DEFAULT_DB)
work = Path(A.work) if A.work else default_work(DB)
snap = source_meta(DB)["snapshot"]
fails = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not ok:
        fails.append(name)

check("source _meta snapshot = manifest snapshot (= --snapshot)", snap == man["source"]["snapshot"]
      and (A.snapshot is None or A.snapshot == snap), f"{DB.name}: {snap} vs manifest {man['source']['snapshot']}")
check("source fingerprint (_meta, size, mtime) = manifest", {k: v for k, v in man["source"].items()
      if k != "sql_sha256"} == source_fp(DB), DB.name)
if fails:
    sys.exit(f"FAILED: {', '.join(fails)} (wrong source? pass --db <the snapshot this corpus was built from>)")
check("work db exists", work.exists(), str(work))
check("work db fingerprint = source (no mixed snapshots)", *(check_flags_fp(work, DB) if work.exists() else (False, "")))
if fails:
    sys.exit(f"FAILED: {', '.join(fails)}")
t = pq.read_table(out / "corpus.parquet").to_pylist()

ids = [r["id"] for r in t]
check("row count == n", len(t) == man["n"], f"{len(t)}")
check("ids unique", len(set(ids)) == len(ids))
check("sorted by id", ids == sorted(ids))
b = pq.read_table(base / "corpus.parquet").to_pylist()
bt = {r["id"]: r["text_md5"] for r in b}
same_snap = man["base"].get("snapshot", man["source"]["snapshot"]) == snap
changed = sorted(r["id"] for r in t if r["id"] in bt and bt[r["id"]] != r["text_md5"])
if same_snap:
    check("proof-s5000 films keep their text_md5 (Qwen3 cache reuse)", not changed, f"{len(changed)} changed")
else:
    check("base films with a changed text_md5 = manifest list (newer snapshot)",
          changed == man["base"]["text_md5_changed"], f"{len(changed)} changed")
check("in_s5000 flag correct", all(r["in_s5000"] == (r["id"] in bt) for r in t))

W = sqlite3.connect(ro_uri(work), uri=True)
W.execute(f"ATTACH '{ro_uri(DB)}' AS src")
e1 = {}
for tid, lang, rd, ov, pp, pr in W.execute(
        "select m.tmdb_id, m.original_language, m.release_date, m.overview, nullif(m.poster_path,''), f.primary_reason "
        f"from src.movies m join fr f using(tmdb_id) where {E1_WHERE}"):
    e1[tid] = (lang, pr, pp, ov_band(len(norm(ov))), decade(year_of(rd)))
check("contains every proof-s5000 film that is in E1", set(bt) & set(e1) <= set(ids),
      f"{len(set(bt) & set(e1) - set(ids))} missing")
check("dropped base films = base films outside E1 (= manifest)", sorted(set(bt) - set(e1)) ==
      man["base"].get("dropped_not_in_e1", []) and (not same_snap or not (set(bt) - set(e1))), f"{len(set(bt) - set(e1))}")
check("E1 size recomputed = manifest", len(e1) == man["e1_size"], f"{len(e1)}")
check("every sample film in E1", set(ids) <= set(e1), f"{len(set(ids) - set(e1))} outside")
check("in_pool / primary_reason equal source flags", all(r["primary_reason"] == e1[r["id"]][1]
      and r["in_pool"] == (e1[r["id"]][1] == "in_pool") for r in t))
check("poster_path equals source", all(r["poster_path"] == e1[r["id"]][2] for r in t))
check("poster_path null or valid", all(poster_ok(r["poster_path"]) for r in t))
check("ov_band and decade recomputed", all((r["ov_band"], r["decade"]) == e1[r["id"]][3:] for r in t))
check("text_md5 = md5(overview)", all(hashlib.md5(r["overview"].encode()).hexdigest() == r["text_md5"] for r in t))
check("overview_len = len(overview)", all(len(r["overview"]) == r["overview_len"] for r in t))
check("pool films: overview >= 150", all(r["overview_len"] >= 150 for r in t if r["in_pool"]))
check("tier rule", all((r["tier"] in ("dense", "dense_dna")) == r["in_pool"] and
      (r["tier"] != "lexical" or (40 <= r["overview_len"] < 150)) for r in t))
check("director_names <= 2", all(len(r["director_names"]) <= 2 for r in t))
check("provenance filled; snapshot_date = source _meta", all(r["snapshot_date"] == snap and r["build_id"] == man["build_id"]
                               and len(r["builder_git_sha"]) == 40 for r in t))
lc = {}
for v in e1.values():
    lc[v[0]] = lc.get(v[0], 0) + 1
top = [l for l, _ in sorted(lc.items(), key=lambda kv: (-kv[1], kv[0]))[:10]]
check("top-10 languages recomputed", top == man["top_languages"], ",".join(top))
check("lang_group consistent", all(r["lang_group"] == (r["original_language"] if r["original_language"] in top
                                                       else "other") for r in t))

# marginals recomputed from source vs sample
def share(vals):
    d = {}
    for v in vals:
        d[v] = d.get(v, 0) + 1
    return {k: v / len(vals) for k, v in d.items()}
PL = lambda b: "pool" if b else "nonpool"
PS = lambda b: "poster" if b else "no_poster"
dims = {"pool": (lambda v: PL(v[1] == "in_pool"), lambda r: PL(r["in_pool"])),
        "poster": (lambda v: PS(v[2] is not None), lambda r: PS(r["poster_path"] is not None)),
        "ov_band": (lambda v: v[3], lambda r: r["ov_band"]), "decade": (lambda v: v[4], lambda r: r["decade"]),
        "lang_group": (lambda v: v[0] if v[0] in top else "other", lambda r: r["lang_group"])}
for name, (fe, fs) in dims.items():
    se, ss = share([fe(v) for v in e1.values()]), share([fs(r) for r in t])
    worst = max(abs(se.get(k, 0) - ss.get(k, 0)) for k in set(se) | set(ss))
    check(f"marginal {name}: every level within {TOL * 100:.1f} pt of E1", worst <= TOL, f"max {worst * 100:.3f} pt")
    check(f"manifest marginal {name} = recomputed", all(abs(m["sample_share"] - ss.get(m["level"], 0)) < 1e-5 and
          abs(m["e1_share"] - se.get(m["level"], 0)) < 1e-5 for m in man["marginals"][name])
          and {m["level"] for m in man["marginals"][name]} >= set(se))

with open(out / "pairs.csv", encoding="utf-8") as fh:
    pairs = list(csv.DictReader(fh))
with open(base / "pairs.csv", encoding="utf-8") as fh:
    bpairs = list(csv.DictReader(fh))
S = set(ids)
KEEP = ("a", "b", "relation", "tags", "source_ref", "remake_group")
check("pairs.csv: same pairs, relations, tags, groups as proof-s5000", [tuple(p[k] for k in KEEP) for p in pairs]
      == [tuple(p[k] for k in KEEP) for p in bpairs])
if same_snap:
    check("pairs.csv: source columns equal proof-s5000 (same snapshot)", all(
        {k: v for k, v in p.items() if not k.endswith("_in_sample")} ==
        {k: v for k, v in q.items() if not k.endswith("_in_sample")} for p, q in zip(pairs, bpairs)))
pm = sorted({int(p[x]) for p in pairs for x in ("a", "b")})
rov = dict(W.execute(f"select tmdb_id, coalesce(overview,'') from src.movies where tmdb_id in ({','.join(map(str, pm))})"))
pin = {x for (x,) in W.execute(f"select tmdb_id from fr where primary_reason='in_pool' and tmdb_id in ({','.join(map(str, pm))})")}
oc_bad = []
for p in pairs:
    tag, r = overview_copy(rov.get(int(p["a"])), rov.get(int(p["b"])))
    if (p["overview_copy"], p["overview_ratio"]) != (tag, "" if r is None else f"{r:.4f}") \
            or int(p["same_overview"]) != (tag == "identical") \
            or (int(p["a_in_pool"]), int(p["b_in_pool"])) != (int(int(p["a"]) in pin), int(int(p["b"]) in pin)):
        oc_bad.append((p["a"], p["b"]))
check("pairs.csv: in_pool, overview_copy/ratio, same_overview recomputed from source", not oc_bad, f"{oc_bad[:5]}")
check("pairs.csv: in_sample flags for 50K", all(int(p["a_in_sample"]) == (int(p["a"]) in S) and
      int(p["b_in_sample"]) == (int(p["b"]) in S) and int(p["both_in_sample"]) == (int(p["a"]) in S and int(p["b"]) in S)
      for p in pairs))
members = {int(p[x]) for p in pairs for x in ("a", "b")}
check("every pair member in E1 is in the sample", members & set(e1) <= S, f"{sorted((members & set(e1)) - S)[:5]}")

st = os.stat(DB)
check("source DB size and mtime unchanged", (st.st_size, int(st.st_mtime)) == (man["source"]["size"], man["source"]["mtime"]))
for f, v in man["files"].items():
    check(f"{f} sha256 matches manifest", hashlib.sha256((out / f).read_bytes()).hexdigest() == v["sha256"])
print("FAILED: " + ", ".join(fails) if fails else "ALL PASS")
sys.exit(1 if fails else 0)
