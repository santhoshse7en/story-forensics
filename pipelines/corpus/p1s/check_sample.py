"""Self-check for the proof-slice sample (02). Exits non-zero on any failed check.
Usage: PYTHONDONTWRITEBYTECODE=1 python -I pipelines/corpus/p1s/check_sample.py [out_dir] [work_db]
           [--db <cinematic.sqlite>] [--snapshot YYYY-MM-DD]
The source is --db, else the manifest's source_path, else the default path; its _meta snapshot must equal the
manifest's (and --snapshot). proof-s5000 is a 2026-12-15 build: --db ../cinematic-universe/data/tmdb/cinematic.previous.sqlite
The work db defaults to data/work/pool_flags-<snapshot>.db and its fingerprint must match the source.
"""
import argparse, csv, hashlib, json, os, sqlite3, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from select_sample import (DEFAULT_DB, check_flags_fp, default_work, overview_copy, ro_uri, source_fp,  # noqa: E402
                           source_meta)
ap = argparse.ArgumentParser()
ap.add_argument("out", nargs="?", default=str(ROOT / "data/corpus/proof-s5000"))
ap.add_argument("work", nargs="?", default=None)
ap.add_argument("--db", default=None)
ap.add_argument("--snapshot", default=None)
A = ap.parse_args()
out = Path(A.out)
import pyarrow.parquet as pq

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

W = sqlite3.connect(ro_uri(work), uri=True)
pool = {r[0] for r in W.execute("select tmdb_id from fr where primary_reason='in_pool'")}
check("pool size recomputed = manifest (279,624 on 2026-12-15)", len(pool) == man["pool_size"], f"{len(pool)}")
check("every sample film in pool", set(ids) <= pool, f"{len(set(ids) - pool)} outside")

reasons = {}
for r in t:
    reasons[r["sample_reason"]] = reasons.get(r["sample_reason"], 0) + 1
check("sample_reason counts match manifest", reasons == {k: v for k, v in man["sample_reason_counts"].items() if v},
      json.dumps(reasons))
check("text_md5 = md5(overview)", all(hashlib.md5(r["overview"].encode()).hexdigest() == r["text_md5"] for r in t))
short = [r["id"] for r in t if r["overview_len"] < 150]
check("normalised overview >= 150 chars", not short, f"{len(short)} below: {short[:10]}")
check("overview_len = len(overview)", all(len(r["overview"]) == r["overview_len"] for r in t))
check("director_names <= 2", all(len(r["director_names"]) <= 2 for r in t))
check("provenance columns filled; snapshot_date = source _meta", all(r["snapshot_date"] == snap and r["build_id"] == man["build_id"]
                                       and len(r["builder_git_sha"]) == 40 for r in t))
check("tier in {dense_dna, dense}", {r["tier"] for r in t} <= {"dense_dna", "dense"})

import re
PR = re.compile(man["poster_path"]["pattern"])
pp = [r["poster_path"] for r in t]
bad = [x for x in pp if x is not None and not (PR.match(x) and "://" not in x and not re.search(r"\s", x))]
check("poster_path null or /<name>.<img ext>, no URL/whitespace", not bad, f"{len(bad)} bad: {bad[:3]}")
check("poster_path counts match manifest", (sum(x is not None for x in pp), sum(x is None for x in pp))
      == (man["poster_path"]["with_poster"], man["poster_path"]["null"]),
      f"{sum(x is not None for x in pp)} with, {sum(x is None for x in pp)} null")
check("no invalid poster paths dropped", not man["poster_path"]["invalid_dropped"],
      f"{len(man['poster_path']['invalid_dropped'])}")
src = sqlite3.connect(ro_uri(DB), uri=True)
srcpp = dict(src.execute(f"select tmdb_id, nullif(poster_path,'') from movies where tmdb_id in ({','.join(map(str, ids))})"))
check("poster_path equals source", all(srcpp.get(r["id"]) == r["poster_path"] for r in t))

sample = set(ids)
with open(out / "pairs.csv", encoding="utf-8") as fh:
    pairs = list(csv.DictReader(fh))
missing = [(p["a"], p["b"]) for p in pairs for x in ("a", "b")
           if int(p[x]) in pool and int(p[x]) not in sample]
check("every in-pool pair member is in the sample", not missing, f"{missing[:5]}")
flag_ok = all(int(p["both_in_sample"]) == (int(p["a"]) in sample and int(p["b"]) in sample) for p in pairs)
check("both_in_sample flag consistent", flag_ok)
src2 = src
pm = sorted({int(p[x]) for p in pairs for x in ("a", "b")})
rov = dict(src2.execute(f"select tmdb_id, coalesce(overview,'') from movies where tmdb_id in ({','.join(map(str, pm))})"))
oc_bad = []
for p in pairs:
    tag, r = overview_copy(rov.get(int(p["a"])), rov.get(int(p["b"])))
    if (p["overview_copy"], p["overview_ratio"]) != (tag, "" if r is None else f"{r:.4f}") \
            or int(p["same_overview"]) != (tag == "identical") or tag not in ("", "identical", "near_identical"):
        oc_bad.append((p["a"], p["b"]))
check("overview_copy/ratio recomputed (EVAL rule 6) and same_overview == identical", not oc_bad, f"{oc_bad[:5]}")
oc = {k: sum(p["overview_copy"] == k for p in pairs) for k in ("identical", "near_identical")}
check("rule 6 known pairs: X31 identical, 11239-4380 near", any(p["a"] == "369865" and p["b"] == "496635"
      and p["overview_copy"] == "identical" for p in pairs) and any(p["a"] == "11239" and p["b"] == "4380"
      and p["overview_copy"] == "near_identical" for p in pairs), json.dumps(oc))
excl = {e["tmdb_id"] for e in man["pair_members_not_in_pool"]}
members = {int(p[x]) for p in pairs for x in ("a", "b")}
check("excluded list = pair members outside pool", excl == members - pool, f"{len(excl)}")

for l, v in man["language"].items():
    if l != "other":
        check(f"lang {l} sample share >= pool share", v["sample_share"] >= v["pool_share"],
              f"{v['sample']} ({v['sample_share']:.4f}) vs {v['pool_share']:.4f}")
ng_pool = sum(s["pool"] for s in man["strata"] if s["stratum"].endswith("no_genre")) / man["pool_size"]
ng_samp = sum(1 for r in t if not r["genre_ids"]) / len(t)
check("genre-less share within 1 point of pool", abs(ng_pool - ng_samp) < 0.01, f"pool {ng_pool:.4f} sample {ng_samp:.4f}")

g = json.loads((out / "genres.json").read_text())
check("19 genres", len(g) == 19, f"{len(g)}")
check("all sample genre ids in lookup", {x for r in t for x in r["genre_ids"]} <= {int(k) for k in g})

db = man["source"]
st = os.stat(DB)
check("source DB size and mtime unchanged", (st.st_size, int(st.st_mtime)) == (db["size"], db["mtime"]))
for f, v in man["files"].items():
    check(f"{f} sha256 matches manifest", hashlib.sha256((out / f).read_bytes()).hexdigest() == v["sha256"])
print("FAILED: " + ", ".join(fails) if fails else "ALL PASS")
sys.exit(1 if fails else 0)
