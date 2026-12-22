"""Embed the P1 candidate overviews with one model on MPS; record throughput and peak memory.

Usage: HF_HUB_OFFLINE=1 python embed.py <minilm|mpnet|qwen3> [--dtype auto|fp32|fp16] [--limit N]
--dtype auto loads the checkpoint's own dtype: fp32 for minilm/mpnet, bfloat16 for qwen3 (config torch_dtype).
Writes data/p1/emb_<model>[_fp16].npy (float32, L2-normalised, row order = candidates.parquet) and, for qwen3,
data/p1/qemb_qwen3.npy: the gold films' overviews encoded with the task instruction (query side).
Appends a JSON line with timings to results/embed_runs.jsonl. Text = overview only (no title, genres or keywords).
"""
import argparse
import json
import resource
import time

import numpy as np
import pandas as pd
import torch
from sentence_transformers import SentenceTransformer

from common import DATA, MODELS, QWEN_TASK, RES

ap = argparse.ArgumentParser()
ap.add_argument("model", choices=list(MODELS))
ap.add_argument("--dtype", default="auto", choices=["auto", "fp32", "fp16"])
ap.add_argument("--limit", type=int, default=0, help="throughput-only run on the first N docs (no file written)")
ap.add_argument("--batch", type=int, default=32)
a = ap.parse_args()

cand = pd.read_parquet(DATA / "candidates.parquet")
texts = cand.overview.tolist()
if a.limit: texts = texts[:a.limit]
hf, rev = MODELS[a.model]
kw = {"auto": {}, "fp32": {"dtype": torch.float32}, "fp16": {"dtype": torch.float16}}[a.dtype]
t0 = time.time()
m = SentenceTransformer(hf, device="mps", revision=rev, model_kwargs=kw)
if a.model == "qwen3": m.max_seq_length = 512
t_load = time.time() - t0
tok_len = np.array([len(x) for x in m.tokenizer(texts, add_special_tokens=True)["input_ids"]])
peak_mps = 0
out = []
torch.mps.empty_cache()
t1 = time.time()
CH = 1024
for i in range(0, len(texts), CH):
    out.append(m.encode(texts[i:i + CH], batch_size=a.batch, normalize_embeddings=True, convert_to_numpy=True))
    peak_mps = max(peak_mps, torch.mps.driver_allocated_memory())
t_enc = time.time() - t1
E = np.concatenate(out).astype(np.float32)
E /= np.linalg.norm(E, axis=1, keepdims=True)  # re-normalise in fp32 (bf16 output norms are off by up to 0.4%)
rec = dict(model=a.model, hf=hf, revision=rev, dtype=a.dtype, dtype_actual=str(next(m.parameters()).dtype), n=len(texts), dim=int(E.shape[1]), batch=a.batch,
           max_seq_length=m.max_seq_length, truncated=int((tok_len > m.max_seq_length).sum()),
           tokens_median=int(np.median(tok_len)), tokens_p99=int(np.percentile(tok_len, 99)),
           load_s=round(t_load, 1), encode_s=round(t_enc, 1), docs_per_s=round(len(texts) / t_enc, 1),
           peak_mps_driver_gb=round(peak_mps / 1e9, 2), peak_rss_gb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9, 2))
if not a.limit:
    suffix = {"auto": "", "fp32": "_fp32", "fp16": "_fp16"}[a.dtype]
    np.save(DATA / f"emb_{a.model}{suffix}.npy", E)
    if a.model == "qwen3":
        g = cand[cand.is_gold]
        Q = m.encode(g.overview.tolist(), prompt=f"Instruct: {QWEN_TASK}\nQuery:", batch_size=a.batch,
                     normalize_embeddings=True, convert_to_numpy=True)
        Q = Q.astype(np.float32); Q /= np.linalg.norm(Q, axis=1, keepdims=True)
        np.save(DATA / f"qemb_qwen3{suffix}.npy", Q)
        np.save(DATA / "qemb_qwen3_ids.npy", g.tmdb_id.to_numpy())
with open(RES / "embed_runs.jsonl", "a") as f: f.write(json.dumps(rec) + "\n")
print(json.dumps(rec))
