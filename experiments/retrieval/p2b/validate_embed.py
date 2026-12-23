"""Validate the Qwen3 doc-side cache for one slice (after s3_embed.py). Read-only unless --reembed is given.

Usage (repo root): SF_SLICE=<slice> PYTHONDONTWRITEBYTECODE=1 python experiments/retrieval/p2b/validate_embed.py
                   [--reembed 256]   (re-encodes a random sample on MPS: needs HF_HUB_OFFLINE=1 and the GPU lock)
Checks: every pool (tmdb_id, text_md5) has exactly one cache row; no duplicate keys in the cache; all values finite;
L2 norms within 1e-3 of 1; rows reused from P1 equal the P1 vectors exactly (cosine 1.0, float32 bit-equal);
no two different texts share a vector (exact duplicate rows reported); optional re-encode drift (cosine min/median).
Prints one JSON line; exit 1 on a failed check.
"""
import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "experiments/retrieval/p1s"))
from p1s_lib import CACHE_EMBED, EMBED_CFG, P1_DATA, SLICE, cache_load, fp, gpu_lock, load_corpus, md5  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--reembed", type=int, default=0)
a = ap.parse_args()
D = CACHE_EMBED / fp(EMBED_CFG)[:12]
corp = load_corpus(["id", "overview", "text_md5"], "pool")
have, V = cache_load(D)
ids, ms = np.load(D / "tmdb_ids.npy"), np.load(D / "text_md5.npy")
rows = np.array([have.get((int(i), m), -1) for i, m in zip(corp.id, corp.text_md5)])
P = V[rows[rows >= 0]]
nrm = np.linalg.norm(P, axis=1)
rec = dict(slice=SLICE, pool=len(corp), cache_rows=len(V), missing=int((rows < 0).sum()),
           duplicate_cache_keys=len(ids) - len(have), nonfinite=int((~np.isfinite(P)).sum()),
           norm_max_dev=float(abs(nrm - 1).max()) if len(P) else None)
# exact duplicate vectors among pool rows with different texts (would mean a mix-up)
_, inv, cnt = np.unique(P.view(np.dtype((np.void, P.dtype.itemsize * P.shape[1]))).ravel(), return_inverse=True,
                        return_counts=True)
dup_groups = np.flatnonzero(cnt > 1)
pm = corp.text_md5.to_numpy()[rows >= 0]
rec["dup_vector_groups"] = int(len(dup_groups))
rec["dup_vectors_with_different_text"] = int(sum(len(set(pm[inv == g])) > 1 for g in dup_groups))
# P1 reuse equality (same id + same text MD5 -> the cached row must be the P1 vector, bit-equal)
cand = pd.read_parquet(P1_DATA / "candidates.parquet", columns=["tmdb_id", "overview"])
E1 = np.load(P1_DATA / "emb_qwen3.npy", mmap_mode="r")
cand["row"] = np.arange(len(cand)); cand["md5"] = [md5(t) for t in cand.overview]
m = corp.merge(cand, left_on=["id", "text_md5"], right_on=["tmdb_id", "md5"])
if len(m):
    A = V[[have[(int(i), h)] for i, h in zip(m.id, m.text_md5)]]
    B = np.asarray(E1[m.row.to_numpy()])
    rec["p1_rows_checked"] = len(m); rec["p1_bit_equal"] = int((A == B).all(1).sum())
    rec["p1_cos_min"] = float((A * B).sum(1).min())
if a.reembed:
    assert os.environ.get("HF_HUB_OFFLINE") == "1", "run with HF_HUB_OFFLINE=1 (no downloads)"
    from sentence_transformers import SentenceTransformer
    s = corp[rows >= 0].sample(n=min(a.reembed, int((rows >= 0).sum())), random_state=0)
    with gpu_lock("03-validate-embed"):
        model = SentenceTransformer(EMBED_CFG["model"], device="mps", revision=EMBED_CFG["revision"])
        model.max_seq_length = EMBED_CFG["max_seq_length"]
        X = model.encode(s.overview.tolist(), batch_size=32, normalize_embeddings=True, convert_to_numpy=True)
    X = X.astype(np.float32); X /= np.linalg.norm(X, axis=1, keepdims=True)
    C = (X * V[[have[(int(i), h)] for i, h in zip(s.id, s.text_md5)]]).sum(1)
    rec["reembed"] = dict(n=len(s), cos_min=round(float(C.min()), 6), cos_median=round(float(np.median(C)), 6))
ok = (rec["missing"] == 0 and rec["duplicate_cache_keys"] == 0 and rec["nonfinite"] == 0
      and (rec["norm_max_dev"] or 0) < 1e-3 and rec["dup_vectors_with_different_text"] == 0
      and rec.get("p1_bit_equal", 0) == rec.get("p1_rows_checked", 0)
      and (not a.reembed or rec["reembed"]["cos_min"] >= 0.999))
rec["ok"] = bool(ok)
print(json.dumps(rec))
sys.exit(0 if ok else 1)
