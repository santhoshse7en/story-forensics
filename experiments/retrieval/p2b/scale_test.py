"""S5 scale test for s5_blocked: time and peak memory at N films, to project the full pool.

Usage (repo root): PYTHONDONTWRITEBYTECODE=1 python experiments/retrieval/p2b/scale_test.py --n 100000 [--snapshot 2026-12-15]
BM25 side: REAL pool overviews (pool_texts.py extract, read-only source), a deterministic hash subset when n < pool.
Dense side: SYNTHETIC vectors (the real Qwen3 doc vectors in the cache, each repeated with Gaussian noise and
re-normalised; dim 1024, float32). Dense timing depends on N and dim, not on content; tie counts are not realistic.
The fused lists are therefore NOT meaningful neighbours; only time and memory are measured.
Writes experiments/retrieval/p2b/results/scale_<n>.json.
"""
import argparse
import hashlib
import json
import os
import resource
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "experiments/retrieval/p1s"))
import s5_blocked as S  # noqa: E402
from p1s_lib import CACHE_EMBED, DEPTH, EMBED_CFG, NB_K, fp  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--n", type=int, required=True)
ap.add_argument("--snapshot", default="2026-12-15")
ap.add_argument("--dense-block", type=int, default=1024)
ap.add_argument("--bm25-block", type=int, default=256)
ap.add_argument("--bm25-workers", type=int, default=6)
ap.add_argument("--dense-workers", type=int, default=2)
ap.add_argument("--fuse-block", type=int, default=1024)
ap.add_argument("--phase", default="all", choices=["all", "bm25", "dense", "fuse"],
                help="bm25/dense save their lists; fuse loads them (per-phase memory)")
ap.add_argument("--sigma", type=float, default=0.02, help="per-dimension noise added to real unit vectors")
a = ap.parse_args()
log = lambda m: print(time.strftime("%H:%M:%S"), m, file=sys.stderr, flush=True)  # noqa: E731
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9, 2)  # noqa: E731

T = pd.read_parquet(ROOT / "data/retrieval/p2b-scale" / a.snapshot / "pool_texts.parquet")
if a.n < len(T):
    h = np.array([int(hashlib.sha256(f"p2b-scale:{i}".encode()).hexdigest()[:12], 16) for i in T.id])
    T = T.iloc[np.sort(np.argsort(h, kind="stable")[:a.n])]
assert a.n <= len(T), f"only {len(T)} real pool texts"
T = T.sort_values("id").reset_index(drop=True)
ids = T.id.to_numpy()

D = CACHE_EMBED / fp(EMBED_CFG)[:12]
base = np.concatenate([np.load(c) for c in sorted(D.glob("vec_*.npy"))])
rng = np.random.default_rng(0)
E = np.empty((a.n, base.shape[1]), np.float32)
for s in range(0, a.n, 65536):
    m = min(65536, a.n - s)
    X = base[(s + np.arange(m)) % len(base)] + rng.normal(0, a.sigma, (m, base.shape[1])).astype(np.float32)
    E[s:s + m] = X / np.linalg.norm(X, axis=1, keepdims=True)
del base
rec = dict(n=a.n, snapshot=a.snapshot, bm25="real pool overviews", dense=f"SYNTHETIC: real vectors + N(0,{a.sigma}) noise",
           depth=DEPTH, k=NB_K, blocks=dict(dense=a.dense_block, bm25=a.bm25_block, fuse=a.fuse_block),
           workers=dict(bm25=a.bm25_workers, dense=a.dense_workers),
           threads=dict(torch=__import__("torch").get_num_threads(), cpus=os.cpu_count()),
           loadavg_start=[round(x, 2) for x in os.getloadavg()], rss_after_load_gb=rss())
LD = ROOT / "data/retrieval/p2b-scale" / a.snapshot
rec["phase"] = a.phase
t0 = time.time()
if a.phase in ("all", "bm25"):
    t = time.time(); Lb = S.bm25_lists(ids, T.overview.tolist(), DEPTH, a.bm25_block, log, a.bm25_workers)
    rec["bm25_lists_s"] = round(time.time() - t, 1); rec["rss_after_bm25_gb"] = rss()
    rec["bm25_list_len_mean"] = round(float((Lb >= 0).sum(1).mean()), 1)
    if a.phase == "bm25": np.save(LD / f"lists_{a.n}_bm25.npy", Lb)
if a.phase in ("all", "dense"):
    t = time.time(); Ld = S.dense_lists(E, DEPTH, a.dense_block, log, a.dense_workers)
    rec["dense_lists_s"] = round(time.time() - t, 1); rec["rss_after_dense_gb"] = rss()
    if a.phase == "dense": np.save(LD / f"lists_{a.n}_dense_SYNTHETIC.npy", Ld)
if a.phase in ("all", "fuse"):
    if a.phase == "fuse":
        del E
        Lb, Ld = np.load(LD / f"lists_{a.n}_bm25.npy"), np.load(LD / f"lists_{a.n}_dense_SYNTHETIC.npy")
        rec["rss_after_list_load_gb"] = rss()
    t = time.time()
    rows = S.fuse_lists(Lb, Ld, NB_K, a.fuse_block, log)
    rec["fuse_s"] = round(time.time() - t, 1)
    rec["rows"] = int(len(rows[0])); rec["min_list_len"] = int(np.bincount(rows[0], minlength=a.n).min())
rec["total_s"] = round(time.time() - t0, 1)
rec["peak_rss_gb"] = rss()
rec["loadavg_end"] = [round(x, 2) for x in os.getloadavg()]
out = Path(__file__).resolve().parent / "results"
out.mkdir(exist_ok=True)
(out / f"scale_{a.n}{'' if a.phase == 'all' else '_' + a.phase}.json").write_text(json.dumps(rec, indent=1) + "\n")
print(json.dumps(rec))
