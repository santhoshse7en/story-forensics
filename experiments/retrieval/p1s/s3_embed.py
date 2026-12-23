"""S3: Qwen3-Embedding-0.6B vectors for the proof-slice corpus, with an item cache keyed by (tmdb_id, text_md5).

Usage: HF_HUB_OFFLINE=1 python s3_embed.py [--side doc|inst] [--limit N]
  doc  = document side, overview only, no prompt (what neighbours use; same setup as P1 data/p1/emb_qwen3.npy).
  inst = the same overview with the P1 task instruction (query side), for comparison only.
Cache: data/cache/embed/<fp12>/{vec_NNNNN.npy, tmdb_ids.npy, text_md5.npy, meta.json} (backend.md 1.4).
Cache I/O and crash repair: p1s_lib cache_* functions; one writer per cache dir (.writer.lock).
Rows of vec_* chunks, concatenated in chunk order, align with tmdb_ids.npy / text_md5.npy. Vectors are float32, L2 = 1.
Reuse order: (1) rows already in this cache, (2) for the doc side only, P1 vectors (read only) whose tmdb_id and MD5
of the exact input string match, (3) embed the rest on MPS under data/runs/gpu.lock.
Also re-embeds up to 256 reused P1 rows to measure batch-composition drift (reported, not stored).
Appends a JSON line to results/s3_runs.jsonl.
"""
import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd

from p1s_lib import (CACHE_EMBED, EMBED_CFG, EMBED_CFG_INST, HERE, P1_DATA, SLICE, cache_append, cache_load,
                     cache_repair, cache_writer_lock, fp, gpu_lock, load_corpus, md5)

ap = argparse.ArgumentParser()
ap.add_argument("--side", default="doc", choices=["doc", "inst"])
ap.add_argument("--batch", type=int, default=32)
ap.add_argument("--limit", type=int, default=None, help="embed at most this many new films (pilot); no completeness check")
a = ap.parse_args()
assert os.environ.get("HF_HUB_OFFLINE") == "1", "run with HF_HUB_OFFLINE=1 (no downloads)"

cfg = EMBED_CFG if a.side == "doc" else EMBED_CFG_INST
efp = fp(cfg)
D = CACHE_EMBED / efp[:12]
D.mkdir(parents=True, exist_ok=True)
corp = load_corpus(["id", "overview", "text_md5"], "pool")  # pool films only (in_pool)
assert all(md5(t) == m for t, m in zip(corp.overview, corp.text_md5)), "text_md5 does not match overview"


def load_cache():
    return cache_load(D)


def save_chunk(ids, ms, V):
    cache_append(D, ids, ms, V)


_lock = cache_writer_lock(D)
_lock.__enter__()  # held until the process exits: one writer per cache directory (released by the OS on any exit)
repair = cache_repair(D)
if repair: print(repair)
(D / "meta.json").write_text(json.dumps(dict(cfg, embed_fp=efp), indent=1, sort_keys=True) + "\n")
have, _ = load_cache()
need = corp[[(int(i), m) not in have for i, m in zip(corp.id, corp.text_md5)]]
rec = dict(slice=SLICE, side=a.side, embed_fp=efp[:12], corpus=len(corp), already_cached=len(corp) - len(need),
           repair=repair)

reused = pd.DataFrame()
if a.side == "doc" and len(need):
    cand = pd.read_parquet(P1_DATA / "candidates.parquet", columns=["tmdb_id", "overview"])
    E1 = np.load(P1_DATA / "emb_qwen3.npy", mmap_mode="r")
    assert len(E1) == len(cand)
    cand["row"] = np.arange(len(cand)); cand["md5"] = [md5(t) for t in cand.overview]
    m = need.merge(cand[["tmdb_id", "md5", "row"]], left_on=["id", "text_md5"], right_on=["tmdb_id", "md5"])
    rec["p1_same_id"] = int(need.id.isin(cand.tmdb_id).sum())
    rec["p1_reused"] = len(m)
    if len(m):
        save_chunk(m.id.to_numpy(), m.text_md5.to_numpy(), np.asarray(E1[m.row.to_numpy()]))
        reused = m
    need = need[~need.id.isin(m.id)]
if a.limit is not None: need = need.iloc[:a.limit]
rec["new"] = len(need)

if len(need) or len(reused):
    import torch
    from sentence_transformers import SentenceTransformer
    with gpu_lock():
        t0 = time.time()
        model = SentenceTransformer(cfg["model"], device="mps", revision=cfg["revision"])
        model.max_seq_length = cfg["max_seq_length"]
        assert str(next(model.parameters()).dtype) == "torch.bfloat16", next(model.parameters()).dtype
        rec["load_s"] = round(time.time() - t0, 1)
        kw = {"prompt": cfg["prompt"]} if cfg["prompt"] else {}

        def enc(texts):
            V = model.encode(texts, batch_size=a.batch, normalize_embeddings=True, convert_to_numpy=True, **kw)
            V = V.astype(np.float32)
            return V / np.linalg.norm(V, axis=1, keepdims=True)  # re-normalise in fp32, as P1 embed.py

        if len(need):
            t1 = time.time()
            CH = 1024
            for s in range(0, len(need), CH):  # one chunk per 1,024 films: a crash loses at most one chunk
                part = need.iloc[s:s + CH]
                Vc = enc(part.overview.tolist())
                assert np.isfinite(Vc).all() and abs(np.linalg.norm(Vc, axis=1) - 1).max() < 1e-3, "bad vectors"
                save_chunk(part.id.to_numpy(), part.text_md5.to_numpy(), Vc)
                done = s + len(part); el = time.time() - t1
                print(f"{time.strftime('%H:%M:%S')} {done}/{len(need)} films, {done / el:.1f}/s, "
                      f"eta {(len(need) - done) / (done / el) / 60:.1f} min", file=sys.stderr, flush=True)
            t = time.time() - t1
            rec.update(encode_s=round(t, 1), docs_per_s=round(len(need) / t, 1))
        if len(reused):  # drift check: same text, different batch neighbours
            chk = reused.iloc[:256]
            V2 = enc(chk.overview.tolist())
            cos = (V2 * np.asarray(E1[chk.row.to_numpy()])).sum(1)
            rec["reuse_drift_check"] = dict(n=len(chk), cos_min=round(float(cos.min()), 5),
                                            cos_median=round(float(np.median(cos)), 5))
        rec["peak_mps_driver_gb"] = round(torch.mps.driver_allocated_memory() / 1e9, 2)

have, V = load_cache()
rec["cache_rows"] = len(have)
missing = sum((int(i), m) not in have for i, m in zip(corp.id, corp.text_md5))
rec["missing"] = missing
assert missing == 0 or a.limit is not None, "cache incomplete"
n = np.linalg.norm(V, axis=1); assert np.isfinite(V).all() and abs(n - 1).max() < 1e-3
with open(HERE / "results" / "s3_runs.jsonl", "a") as f: f.write(json.dumps(rec) + "\n")
print(json.dumps(rec))
