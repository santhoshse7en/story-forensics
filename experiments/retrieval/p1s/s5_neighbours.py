"""S5: k = 50 neighbour lists among the proof-slice films, fusion rrf-60-bidir (definition in p1s_lib.fuse_bidir).

Usage: python s5_neighbours.py
Inputs: corpus, the S3 doc-side cache (symmetric Qwen3 cosine), the S4 tokenizer/scorer (rebuilt in memory, same code).
Writes data/index/proof-s5000/neighbours.parquet: tmdb_id, rank (1..50), neighbour_id, score (fused F, float64),
score_u8 (round(255 * F / F of rank 1)), src (bit0 BM25, bit1 dense, bit2 reverse-only, bit3 reranked = 0);
and data/index/proof-s5000/neighbours.json (nb_fp and parameters). No reranker.
"""
import json
import time

import numpy as np
import pandas as pd

from p1s_lib import (BM25, CACHE_EMBED, DEPTH, EMBED_CFG, EMBED_CFG_INST, INDEX, NB_K, RRF_K, TOKENIZER_VERSION,
                     fp, fuse_bidir, load_corpus, rank_matrix)


def load_vecs(cfg, ids, md5s):
    """Cache rows for (tmdb_id, text_md5) pairs, in the given order. Keyed on BOTH: the cache is shared across slices
    and snapshots, so one tmdb_id can have several rows (one per overview text). Keying on tmdb_id alone picked
    whichever row came last (bug found in P2B after a 2026-12-22-snapshot run appended changed texts)."""
    D = CACHE_EMBED / fp(cfg)[:12]
    ci, cm = np.load(D / "tmdb_ids.npy"), np.load(D / "text_md5.npy")
    V = np.concatenate([np.load(c) for c in sorted(D.glob("vec_*.npy"))])
    assert len(V) == len(ci) == len(cm)
    row = {(int(i), str(m)): k for k, (i, m) in enumerate(zip(ci, cm))}
    return V[[row[(int(i), str(m))] for i, m in zip(ids, md5s)]]


def build(with_inst=False):
    """Score and rank matrices in sorted-tmdb_id order. Returns dict of arrays."""
    corp = load_corpus(["id", "overview", "text_md5"], "pool").sort_values("id")  # neighbours among pool films;
    # BM25 statistics (N, df, avgdl) come from the pool films only, as in P1S
    ids = corp.id.to_numpy()
    out = {"ids": ids, "timing": {}}
    t = time.time()
    ix = BM25(ids.tolist(), corp.overview.tolist())
    assert (ix.ids == ids).all()
    S = np.stack([ix.scores(t_) for t_ in corp.overview])
    del ix
    np.fill_diagonal(S, -np.inf); S[S == 0] = -np.inf  # docs sharing no term are not BM25 candidates
    out["timing"]["bm25_scores_s"] = round(time.time() - t, 1)
    t = time.time()
    out["R_bm25"] = rank_matrix(S, ids)
    del S
    E = load_vecs(EMBED_CFG, ids, corp.text_md5.tolist())
    C = E @ E.T
    np.fill_diagonal(C, -np.inf)
    out["R_dense"] = rank_matrix(C, ids)
    del C
    if with_inst:
        Q = load_vecs(EMBED_CFG_INST, ids, corp.text_md5.tolist())
        CI = Q @ E.T  # instruction query side vs plain document side (P1 "qwen3_inst")
        np.fill_diagonal(CI, -np.inf)
        out["R_inst"] = rank_matrix(CI, ids)
    out["timing"]["rank_s"] = round(time.time() - t, 1)
    return out


def nb_fingerprint():
    cfg = {"embed_fp": fp(EMBED_CFG), "bm25_tokenizer": TOKENIZER_VERSION, "fusion": "rrf-60-bidir", "rrf_k": RRF_K,
           "depth": DEPTH, "k": NB_K, "dense": "symmetric cosine, doc side both ends", "rerank_fp": None}
    return fp(cfg), cfg


if __name__ == "__main__":
    t0 = time.time()
    M = build()
    ids = M["ids"]
    t = time.time()
    rows = fuse_bidir(M["R_bm25"], M["R_dense"], ids)
    M["timing"]["fuse_s"] = round(time.time() - t, 1)
    df = pd.DataFrame(rows, columns=["i", "rank", "j", "score", "score_u8", "src"])
    nb = pd.DataFrame({"tmdb_id": ids[df.i].astype("uint32"), "rank": df["rank"].astype("uint8"),
                       "neighbour_id": ids[df.j].astype("uint32"), "score": df.score.round(10),
                       "score_u8": df.score_u8.astype("uint8"), "src": df.src.astype("uint8")})
    INDEX.mkdir(parents=True, exist_ok=True)
    nb.to_parquet(INDEX / "neighbours.parquet", index=False)
    nfp, cfg = nb_fingerprint()
    per = nb.groupby("tmdb_id").size()
    info = dict(nb_fp=nfp[:12], params=cfg, films=len(ids), lists=int(per.size), list_len_min=int(per.min()),
                rows=len(nb), src_counts={str(k): int(v) for k, v in nb.src.value_counts().sort_index().items()},
                timing=M["timing"], total_s=round(time.time() - t0, 1))
    (INDEX / "neighbours.json").write_text(json.dumps(info, indent=1) + "\n")
    print(json.dumps(info))
