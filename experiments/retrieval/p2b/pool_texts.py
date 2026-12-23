"""Read-only extract of the full comparison pool's document texts (279,624 films) for S5 scale tests and the
full-pool embedding plan. NOT a corpus build (that is 02's job); no vectors are computed here.

Usage (repo root): PYTHONDONTWRITEBYTECODE=1 python experiments/retrieval/p2b/pool_texts.py [--db <cinematic.sqlite>]
Default --db is the 2026-12-15 snapshot (cinematic.previous.sqlite since 2026-12-23), the snapshot of all proof samples.
Pool ids: 02's work db data/work/pool_flags-<snapshot>.db, primary_reason = 'in_pool' (pipelines/corpus/p1/pool_flags.sql),
opened read-only after 02's own fingerprint check against the source. Overviews: source movies table, read-only,
normalised with 02's norm() (the function that made corpus.overview / text_md5).
Writes data/retrieval/p2b-scale/<snapshot>/pool_texts.parquet (id, overview, text_md5) and prints cache-coverage counts:
rows already in the Qwen3 doc cache (same id + MD5) and rows reusable from P1's data/p1 vectors.
"""
import argparse
import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "pipelines/corpus/p1s"))
sys.path.insert(0, str(ROOT / "experiments/retrieval/p1s"))
import select_sample as S2  # noqa: E402  (02's code, imported read-only for norm() and the fingerprint check)
from p1s_lib import CACHE_EMBED, EMBED_CFG, P1_DATA, fp  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--db", default=str(Path(S2.DEFAULT_DB).with_name("cinematic.previous.sqlite")))
db = ap.parse_args().db
snap = S2.source_meta(db)["snapshot"]
work = S2.default_work(db)
ok, detail = S2.check_flags_fp(work, db)
assert ok, f"pool flag db does not match the source: {detail}"
con = sqlite3.connect(S2.ro_uri(work), uri=True)
con.execute(f"attach '{S2.ro_uri(db)}' as src")
rows = con.execute("select m.tmdb_id, m.overview from fr join src.movies m using(tmdb_id) "
                   "where fr.primary_reason = 'in_pool' order by m.tmdb_id").fetchall()
con.close()
ov = [S2.norm(o) for _, o in rows]
df = pd.DataFrame({"id": np.array([t for t, _ in rows], np.int64), "overview": ov,
                   "text_md5": [hashlib.md5(o.encode("utf-8")).hexdigest() for o in ov]})
assert df.id.is_unique
out = ROOT / "data/retrieval/p2b-scale" / snap
out.mkdir(parents=True, exist_ok=True)
df.to_parquet(out / "pool_texts.parquet", index=False)

D = CACHE_EMBED / fp(EMBED_CFG)[:12]
have = set(zip(np.load(D / "tmdb_ids.npy").tolist(), np.load(D / "text_md5.npy").tolist()))
key = list(zip(df.id.tolist(), df.text_md5.tolist()))
in_cache = sum(k in have for k in key)
cand = pd.read_parquet(P1_DATA / "candidates.parquet", columns=["tmdb_id", "overview"])
p1 = set(zip(cand.tmdb_id.tolist(), [hashlib.md5(t.encode("utf-8")).hexdigest() for t in cand.overview]))
p1_only = sum((k in p1) and (k not in have) for k in key)
s50 = pd.read_parquet(ROOT / "data/corpus/proof-s50000/corpus.parquet", columns=["id", "text_md5", "in_pool"])
s50 = s50[s50.in_pool]
m = s50.merge(df, on="id", how="left", suffixes=("_c", "_x"))
rec = dict(snapshot=snap, source=db, pool=len(df), cache_rows=len(have), pool_in_cache=in_cache, reusable_from_p1=p1_only,
           to_embed=len(df) - in_cache - p1_only, s50000_pool_in_extract=int(m.text_md5_x.notna().sum()),
           s50000_md5_equal=int((m.text_md5_c == m.text_md5_x).sum()),
           normalised_lt_150=int((df.overview.str.len() < 150).sum()), overview_chars_mean=round(float(df.overview.str.len().mean()), 1),
           overview_chars_p50=int(df.overview.str.len().median()), overview_chars_max=int(df.overview.str.len().max()),
           work_db=str(work.relative_to(ROOT)), flags_fp_check=detail)
(out / "pool_texts.json").write_text(json.dumps(rec, indent=1) + "\n")
print(json.dumps(rec))
