"""P2A (02): gzip-9 bytes per film record for the proof-s50000 corpus, in 07's film-record JSON format.

Uses 07's exporter functions unchanged (src/storyforensics/export: film_record, dumps, gz), so the numbers are for
the exact record shape 07 writes (overview cut to 600 chars, poster path, tier, text-hash prefix).
Variants: full record; record without "x" (overview); {"id","t","y"}.
Packings: (a) one JSON array of all records; (b) consecutive chunks of --chunk records in id order (596 ~ 1,219,849
films / 2,048 shards, ADR 0005's full-scale shard size). Also re-measures ADR 0005's 1/61 E1 sample
(tmdb_id % 61 = 7) with the same code, as a calibration of the ADR figures.

Usage: PYTHONDONTWRITEBYTECODE=1 python -I pipelines/corpus/p2a/measure_records.py [--corpus data/corpus/proof-s50000]
"""
import argparse, json, sqlite3, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(HERE))
from storyforensics.export.build import film_record, poster_re  # noqa: E402
from storyforensics.export.jsonfmt import dumps, gz  # noqa: E402


def variants(rec):
    no_x = {k: v for k, v in rec.items() if k != "x"}
    small = {k: rec[k] for k in ("id", "t", "y") if k in rec}
    return {"full": rec, "no_overview": no_x, "id_title_year": small}


def measure(recs, chunk):
    out = {}
    vs = [variants(r) for r in recs]
    n = len(recs)
    for name in ("full", "no_overview", "id_title_year"):
        objs = [v[name] for v in vs]
        whole = len(gz(dumps(objs)))
        raw = len(dumps(objs))
        chunks = [len(gz(dumps(objs[i:i + chunk]))) for i in range(0, n, chunk)]
        out[name] = {"n": n, "raw_B_per_film": round(raw / n, 1), "gz9_one_array_B_per_film": round(whole / n, 1),
                     f"gz9_chunks_of_{chunk}_B_per_film": round(sum(chunks) / n, 1), "chunks": len(chunks)}
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--corpus", default=str(ROOT / "data/corpus/proof-s50000"))
    ap.add_argument("--chunk", type=int, default=596)
    ap.add_argument("--no-calibration", action="store_true")
    ap.add_argument("--db", default=None, help="source for the calibration sample (default: the default source)")
    a = ap.parse_args()
    import pyarrow.parquet as pq
    p_re = poster_re(ROOT)
    rows = sorted(pq.read_table(Path(a.corpus) / "corpus.parquet").to_pylist(), key=lambda r: r["id"])
    res = {"proof_s50000": measure([film_record(r, p_re)[0] for r in rows], a.chunk)}
    pool = [r for r in rows if r["in_pool"]]
    res["proof_s50000_pool_only"] = measure([film_record(r, p_re)[0] for r in pool], a.chunk)
    res["proof_s50000_nonpool_only"] = measure([film_record(r, p_re)[0] for r in rows if not r["in_pool"]], a.chunk)

    if not a.no_calibration:
        from select_e1_sample import DEFAULT_DB, E1_WHERE, build_flags, default_work, fetch_records, ro_uri
        db = Path(a.db or DEFAULT_DB).resolve()
        work = default_work(db)
        build_flags(db, work, False)  # reuses the snapshot-keyed flag db if its fingerprint matches
        W = sqlite3.connect(ro_uri(work), uri=True)
        W.execute(f"ATTACH '{ro_uri(db)}' AS src")
        meta = {t: {"in_pool": pr == "in_pool", "primary_reason": pr} for t, pr in W.execute(
            f"select m.tmdb_id, f.primary_reason from src.movies m join fr f using(tmdb_id) "
            f"where {E1_WHERE} and m.tmdb_id % 61 = 7")}
        recs, _ = fetch_records(W, sorted(meta), meta, lambda t, m: {})
        res["e1_mod61_eq7"] = measure([film_record(r, p_re)[0] for r in recs], a.chunk)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
