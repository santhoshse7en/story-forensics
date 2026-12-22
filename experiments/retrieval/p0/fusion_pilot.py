"""P0 apples-to-apples on ONE pool: MiniLM (existing vectors, exhaustive) vs FTS5 BM25 vs RRF fusion (k=60).

Pool = the FTS5 pool built by bm25_fts5_feasibility.py (415,865 films). Each run gets top-1000 per method.
Needs the scratch FTS file from bm25_fts5_feasibility.py (argv[1]). Read-only on cinematic-universe.
"""
import sqlite3
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fts_query import query  # noqa: E402
from metrics import summary  # noqa: E402
from pilot_pairs import NEGATIVES, POSITIVES  # noqa: E402

CU = Path("/Users/santhosh.kumar/Documents/GitHub_Personal/cinematic-universe/data")
K, RRF_K = 1000, 60
fts = sqlite3.connect(sys.argv[1])
pool = np.array([r for (r,) in fts.execute("SELECT rowid FROM f")], np.int64)
ov = dict(fts.execute("SELECT rowid, overview FROM f"))

cat = pd.read_parquet(CU / "catalog.parquet", columns=["tmdb_id", "kind"])
ids = np.load(CU / "story_embed/tmdb_ids.npy", mmap_mode="r")
assert np.array_equal(np.asarray(ids), cat["tmdb_id"].to_numpy())
film = (cat["kind"] == "film").to_numpy()
row_of = {int(t): r for r, t in zip(np.flatnonzero(film), cat["tmdb_id"].to_numpy()[film])}
rows = np.array([row_of.get(int(t), -1) for t in pool])
print(f"pool {len(pool):,}; with a MiniLM vector in catalog: {(rows >= 0).sum():,}")
keep = rows >= 0
pool_e, rows_e = pool[keep], rows[keep]
emb = np.load(CU / "story_embed/emb.npy", mmap_mode="r")
E = np.asarray(emb[np.sort(rows_e)], dtype=np.float32)
order = np.argsort(rows_e); pool_e, rows_e = pool_e[order], rows_e[order]


def dense(a):
    q = np.asarray(emb[row_of[a]], dtype=np.float32)
    s = E @ q
    s[pool_e == a] = -9
    top = np.argpartition(-s, K)[:K]
    return [int(x) for x in pool_e[top[np.argsort(-s[top])]]]


def bm25(a):
    res = [r for (r,) in fts.execute("SELECT rowid FROM f WHERE f MATCH ? ORDER BY bm25(f) LIMIT ?", (query(ov[a]), K + 1))]
    return [r for r in res if r != a][:K]


def rrf(*lists):
    sc = {}
    for l in lists:
        for i, d in enumerate(l): sc[d] = sc.get(d, 0) + 1 / (RRF_K + i + 1)
    return [d for d, _ in sorted(sc.items(), key=lambda x: -x[1])][:K]


rk = lambda l, b: l.index(b) + 1 if b in l else None
res = {m: {"fwd": [], "rev": []} for m in ("minilm_pool", "bm25", "rrf")}
for a, b, lab in POSITIVES:
    for d, (q, t) in (("fwd", (a, b)), ("rev", (b, a))):
        if q not in ov or t not in ov or q not in row_of:
            for m in res: res[m][d].append(None)
            print("skip", lab, d); continue
        dl, bl = dense(q), bm25(q)
        fl = rrf(dl, bl)
        for m, l in (("minilm_pool", dl), ("bm25", bl), ("rrf", fl)): res[m][d].append(rk(l, t))
    print(f"{lab:80s} " + " ".join(f"{m}={res[m]['fwd'][-1]}/{res[m]['rev'][-1]}" for m in res))
for m in res:
    for d in ("fwd", "rev"):
        print(m, d, {k: round(v, 3) for k, v in summary(res[m][d]).items()})
    best = [min([x for x in p if x is not None], default=None) for p in zip(res[m]["fwd"], res[m]["rev"])]
    print(m, "either", {k: round(v, 3) for k, v in summary(best).items()})
print("NEGATIVES rank of B for query A (top-1000) minilm_pool / bm25 / rrf:")
for a, b, lab in NEGATIVES:
    dl, bl = dense(a), bm25(a)
    print(f"  {lab}: {rk(dl, b)} / {rk(bl, b)} / {rk(rrf(dl, bl), b)}")
