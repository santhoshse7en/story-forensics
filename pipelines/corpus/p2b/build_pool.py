"""P2B (02): the whole comparison pool as a corpus slice, for the full-pool embedding run (03) and sfb-v1 (09).

Usage (repo root; Python with pyarrow):
  PYTHONDONTWRITEBYTECODE=1 python -I pipelines/corpus/p2b/build_pool.py [--db <cinematic.sqlite>] [--base <sample dir>]
Writes data/corpus/pool-<snapshot>/{corpus.parquet, pairs.csv, genres.json, manifest.json}; refuses to overwrite.

Films: every film with primary_reason = 'in_pool' (p1/pool_flags.sql), plus the evaluation-pair members outside the pool
that the base sample holds (in_pool = false, never embedded). Records, schema and normalisation are those of
p2a/select_e1_sample.py. pairs.csv is the base sample's, which must be from the same snapshot; only the *_in_sample
columns are recomputed. The source DB is only ever opened with mode=ro; the pool flags must match it.
"""
import argparse, csv, hashlib, io, json, sqlite3, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE.parent / "p2a"), str(HERE.parent / "p1s")]
from select_e1_sample import decade, fetch_records, ov_band, schema, year_of  # noqa: E402
from select_sample import DEFAULT_DB, check_flags_fp, default_work, git_info, norm, ro_uri, source_meta  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--base", default=None, help="default data/corpus/proof-s50000-<snapshot>")
    a = ap.parse_args()
    snap = source_meta(a.db)["snapshot"]
    base = Path(a.base) if a.base else ROOT / f"data/corpus/proof-s50000-{snap}"
    out = ROOT / f"data/corpus/pool-{snap}"
    if out.exists():
        raise SystemExit(f"{out} exists")
    work = default_work(a.db)
    ok, detail = check_flags_fp(work, a.db)
    if not ok:
        raise SystemExit(f"pool flags do not match the source: {detail}")
    bman = json.loads((base / "manifest.json").read_text())
    if bman["source"]["snapshot"] != snap:
        raise SystemExit(f"base sample is from {bman['source']['snapshot']}, not {snap}")
    pairs_raw = (base / "pairs.csv").read_bytes()
    if hashlib.sha256(pairs_raw).hexdigest() != bman["files"]["pairs.csv"]["sha256"]:
        raise SystemExit("base pairs.csv differs from its manifest")
    rd = csv.DictReader(io.StringIO(pairs_raw.decode("utf-8"), newline=""))
    cols, pairs = rd.fieldnames, list(rd)
    members = {int(p[x]) for p in pairs for x in "ab"}

    import pyarrow as pa, pyarrow.parquet as pq
    in_base = set(pq.read_table(base / "corpus.parquet", columns=["id"])["id"].to_pylist())
    W = sqlite3.connect(ro_uri(work), uri=True)
    W.execute(f"ATTACH '{ro_uri(a.db)}' AS src")
    meta = {}
    for t, lang, rdate, ov, pr in W.execute("select m.tmdb_id, m.original_language, m.release_date, m.overview, f.primary_reason "
                                            "from src.movies m join fr f using(tmdb_id)"):
        if pr == "in_pool" or (t in members and t in in_base):
            meta[t] = dict(in_pool=pr == "in_pool", primary_reason=pr, ov_band=ov_band(len(norm(ov))), decade=decade(year_of(rdate)), lang=lang)
    head, dirty = git_info()
    script = hashlib.sha256(b"".join(p.read_bytes() for p in (Path(__file__), HERE.parent / "p2a/select_e1_sample.py",
                                                              HERE.parent / "p1s/select_sample.py"))).hexdigest()
    fp = bman["source"]
    h8 = hashlib.sha256(json.dumps({"source": fp, "git": head, "script": script, "base": bman["build_id"]}, sort_keys=True).encode()).hexdigest()[:8]
    build_id = f"{snap}-{h8}-pool" + ("-dirty" if dirty else "")
    recs, bad = fetch_records(W, sorted(meta), meta, lambda t, m: {
        "sample_reason": "pool" if m["in_pool"] else "pair_nonpool", "stratum": "", "snapshot_date": snap, "build_id": build_id,
        "builder_git_sha": head, "primary_reason": m["primary_reason"], "in_s5000": None, "ov_band": m["ov_band"],
        "decade": m["decade"], "lang_group": m["lang"]})
    n_pool = W.execute("select count(*) from fr where primary_reason='in_pool'").fetchone()[0]
    assert len(recs) == len(meta) and sum(r["in_pool"] for r in recs) == n_pool, "film count differs from the pool flags"
    out.mkdir(parents=True)
    pq.write_table(pa.Table.from_pylist(recs, schema=schema()), out / "corpus.parquet")
    buf = io.StringIO(newline="")
    w = csv.DictWriter(buf, fieldnames=cols, lineterminator="\r\n")
    w.writeheader()
    for p in pairs:
        A, B = int(p["a"]) in meta, int(p["b"]) in meta
        w.writerow({**p, "a_in_sample": int(A), "b_in_sample": int(B), "both_in_sample": int(A and B)})
    (out / "pairs.csv").write_bytes(buf.getvalue().encode("utf-8"))
    (out / "genres.json").write_bytes((base / "genres.json").read_bytes())
    man = {"build_id": build_id, "builder_git_sha": head, "dirty_worktree": dirty, "script_sha256": script, "n": len(recs), "pool_size": n_pool,
           "pair_nonpool": sorted(t for t, m in meta.items() if not m["in_pool"]), "source": fp, "source_path": str(a.db), "work_db": str(work),
           "base": {"build_id": bman["build_id"], "dir": base.name}, "invalid_posters": bad, "files": {}}
    for f in ("corpus.parquet", "pairs.csv", "genres.json"):
        b = (out / f).read_bytes()
        man["files"][f] = {"bytes": len(b), "sha256": hashlib.sha256(b).hexdigest()}
    (out / "manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps({k: man[k] for k in ("build_id", "n", "pool_size")}), "nonpool pair films", len(man["pair_nonpool"]))


if __name__ == "__main__":
    main()
