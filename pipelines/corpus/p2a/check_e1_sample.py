"""Self-check for the proof-s50000 E1 sample (02). Exits non-zero on any failed check.
Usage: PYTHONDONTWRITEBYTECODE=1 python -I pipelines/corpus/p2a/check_e1_sample.py [out_dir] [work_db] [base_dir]
Recomputes E1 and the strata from the source (read-only) instead of trusting the manifest.
"""
import csv, hashlib, json, os, sqlite3, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
from select_e1_sample import DEFAULT_DB, E1_WHERE, decade, norm, ov_band, poster_ok, ro_uri, year_of  # noqa: E402
import pyarrow.parquet as pq

out = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / "data/corpus/proof-s50000")
work = Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "data/work/pool_flags.db")
base = Path(sys.argv[3] if len(sys.argv) > 3 else ROOT / "data/corpus/proof-s5000")
TOL = 0.002  # 0.2 percentage points per marginal level

fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not ok:
        fails.append(name)

man = json.loads((out / "manifest.json").read_text())
t = pq.read_table(out / "corpus.parquet").to_pylist()
ids = [r["id"] for r in t]
check("row count == n == 50,000", len(t) == man["n"] == 50000, f"{len(t)}")
check("ids unique", len(set(ids)) == len(ids))
check("sorted by id", ids == sorted(ids))
b = pq.read_table(base / "corpus.parquet").to_pylist()
check("contains every proof-s5000 film", {r["id"] for r in b} <= set(ids), f"{len({r['id'] for r in b} - set(ids))} missing")
bt = {r["id"]: r["text_md5"] for r in b}
check("proof-s5000 films keep their text_md5 (Qwen3 cache reuse)", all(bt[r["id"]] == r["text_md5"] for r in t if r["id"] in bt))
check("in_s5000 flag correct", all(r["in_s5000"] == (r["id"] in bt) for r in t))

W = sqlite3.connect(ro_uri(work), uri=True)
W.execute(f"ATTACH '{ro_uri(DEFAULT_DB)}' AS src")
e1 = {}
for tid, lang, rd, ov, pp, pr in W.execute(
        "select m.tmdb_id, m.original_language, m.release_date, m.overview, nullif(m.poster_path,''), f.primary_reason "
        f"from src.movies m join fr f using(tmdb_id) where {E1_WHERE}"):
    e1[tid] = (lang, pr, pp, ov_band(len(norm(ov))), decade(year_of(rd)))
check("E1 size 1,219,849", len(e1) == 1219849 == man["e1_size"], f"{len(e1)}")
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
check("provenance filled", all(r["snapshot_date"] == "2026-12-15" and r["build_id"] == man["build_id"]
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
check("pairs.csv: same pairs and relations as proof-s5000", [(p["a"], p["b"], p["relation"], p["overview_copy"])
      for p in pairs] == [(p["a"], p["b"], p["relation"], p["overview_copy"]) for p in bpairs])
check("pairs.csv: in_sample flags for 50K", all(int(p["a_in_sample"]) == (int(p["a"]) in S) and
      int(p["b_in_sample"]) == (int(p["b"]) in S) and int(p["both_in_sample"]) == (int(p["a"]) in S and int(p["b"]) in S)
      for p in pairs))
members = {int(p[x]) for p in pairs for x in ("a", "b")}
check("every pair member in E1 is in the sample", members & set(e1) <= S, f"{sorted((members & set(e1)) - S)[:5]}")

st = os.stat(DEFAULT_DB)
check("source DB size and mtime unchanged", (st.st_size, int(st.st_mtime)) == (man["source"]["size"], man["source"]["mtime"]))
for f, v in man["files"].items():
    check(f"{f} sha256 matches manifest", hashlib.sha256((out / f).read_bytes()).hexdigest() == v["sha256"])
print("FAILED: " + ", ".join(fails) if fails else "ALL PASS")
sys.exit(1 if fails else 0)
