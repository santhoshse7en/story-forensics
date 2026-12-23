"""S5 (scalable): k = 50 "rrf-60-bidir" neighbour lists without N x N matrices. Same output as s5_neighbours.py.

Usage: [SF_SLICE=proof-s50000] python s5_blocked.py [--out neighbours.parquet] [--keep-lists] [--dense-block 1024]
                                                   [--bm25-block 256]
                                                   [--bm25-workers 6] [--dense-workers 2]

Why: s5_neighbours.py builds three dense N x N float64 matrices (O(N^2) memory; 6.4 GB at 11,485 films, ~3.8 TB at
279,624). This version keeps only what the fusion reads: each film's top-DEPTH (1,000) list per method.

Method (definitions are p1s_lib's; nothing about the ranking changes):
1. Dense: blocked E[block] @ E.T in float32 (the same BLAS call per element as the full product; Measured bit-identical
   on Accelerate, see equivalence check), self set to -inf, per-row top-DEPTH by (cosine desc, tmdb_id asc).
2. BM25: scores for a block of query films = sparse product Q[block] (binary doc-term, term ids in sorted term order)
   @ W (term-doc BM25 weights). Only docs sharing a term get a score; that is exactly the original candidate set
   (score > 0). Per-posting weights use the scorer's expression and summation runs in sorted-term order, so scores are
   the same float64 values as BM25.scores(). Per-row top-DEPTH by (score desc, tmdb_id asc).
3. Top-DEPTH selection: torch.topk picks a candidate set; rows with a tie at the DEPTH boundary fall back to an exact
   numpy lexsort over all tied candidates. Rows are then ordered by (score desc, index asc); index order = tmdb_id order.
4. Fusion: for a block of rows a, gather forward entries (a's lists) and reverse entries (lists that contain a, via a
   transposed index), compute s(a->b), s(b->a), F = s(a->b) + s(b->a) with the same float operations as fuse_bidir,
   and keep the top NB_K by (F desc, tmdb_id asc). src bits as in fuse_bidir.
Memory is O(N * DEPTH), time O(N^2 * dim) for dense plus O(sum_w df_w^2) for BM25 (same work as the original, minus the
dense matrices and the Python per-posting loop).

Writes <INDEX>/<out> (default neighbours_blocked.parquet, so the reference file is not overwritten) and
<INDEX>/<out stem>.json; with --keep-lists also lists_bm25.npy / lists_dense.npy (N x DEPTH int32 row indices, -1 pad).
"""
import argparse
import json
import math
import resource
import sys
import threading
import time

import numpy as np

from p1s_lib import BM25, DEPTH, NB_K, RRF_K, tokenize  # noqa: F401  (tokenize: same tokenizer through BM25)


def peak_rss_gb():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9, 2)  # macOS: bytes


# ---------------- top-DEPTH selection with the reference tie order ----------------
def topk_ordered(X, depth):
    """X: (m, N) float array, -inf = not a candidate. Returns (m, depth) int32 column indices ordered by
    (X desc, column asc), -1 padded where a row has fewer than depth finite entries. Exact under ties."""
    import torch
    m, n = X.shape
    d = min(depth, n)
    Xt = torch.from_numpy(X)
    vals, idx = torch.topk(Xt, d, dim=1, largest=True, sorted=False)
    thr = vals.min(dim=1).values
    n_ge = (Xt >= thr[:, None]).sum(dim=1)                    # > d only if there is a tie at the boundary
    # order the d picks: by column asc, then stable by value desc => (value desc, column asc)
    idx_s, p = torch.sort(idx, dim=1)
    v = vals.gather(1, p)
    _, p2 = torch.sort(v, dim=1, descending=True, stable=True)
    out = idx_s.gather(1, p2).numpy().astype(np.int32)
    vs = v.gather(1, p2).numpy()
    for r in np.flatnonzero((n_ge > d).numpy() & np.isfinite(thr.numpy())):  # exact fallback for boundary ties
        row = X[r]
        cand = np.flatnonzero(row >= thr[r].item())
        out[r] = cand[np.lexsort((cand, -row[cand]))][:d]
        vs[r] = row[out[r]]
    out[~np.isfinite(vs)] = -1                                # non-candidates (-inf) are not ranked
    if d < depth:
        out = np.concatenate([out, np.full((m, depth - d), -1, np.int32)], axis=1)
    return out


# ---------------- method lists ----------------
def _run_blocks(N, bs, workers, fn, L, log, name):
    """Run fn(s) -> (m, depth) for every block start s, in a thread pool (BLAS, scipy sparsetools and torch release
    the GIL); results land in L[s:s+m]. Block results do not depend on the worker count."""
    from concurrent.futures import ThreadPoolExecutor
    starts = list(range(0, N, bs))
    with ThreadPoolExecutor(max(1, workers)) as ex:
        for s, res in zip(starts, ex.map(fn, starts)):
            L[s:s + len(res)] = res
            if log and (s // bs) % 20 == 0: log(f"{name} {s + len(res)}/{N}")


def dense_lists(E, depth=DEPTH, bs=1024, log=None, workers=2):
    """E: (N, dim) float32, L2-normalised, rows in tmdb_id order. Returns (N, depth) int32."""
    N = len(E)
    L = np.empty((N, depth), np.int32)

    tls = threading.local()                                    # one reused output buffer per worker thread

    def block(s):
        m = min(bs, N - s)
        if getattr(tls, "buf", None) is None: tls.buf = np.empty((bs, N), np.float32)
        X = np.matmul(E[s:s + m], E.T, out=tls.buf[:m])        # float32, same as the full E @ E.T
        X[np.arange(m), s + np.arange(m)] = -np.inf
        return topk_ordered(X, depth)
    _run_blocks(N, bs, workers, block, L, log, "dense")
    return L


def bm25_weights(ix):
    """Term-doc weight matrix (T x N, CSR, rows = terms in sorted order) and binary doc-term matrix (N x T, CSR,
    sorted indices). Weight = the per-posting term of BM25.scores(), same float operations."""
    import scipy.sparse as sp
    terms = sorted(ix.post)                                    # ASCII [a-z0-9] only: str order = byte order
    df = np.array([len(ix.post[w]) for w in terms], np.int64)
    ptr = np.concatenate([[0], np.cumsum(df)])
    doc = np.empty(ptr[-1], np.int32); tf = np.empty(ptr[-1], np.float64); idf = np.empty(ptr[-1], np.float64)
    for t, w in enumerate(terms):
        p = ix.post[w]
        doc[ptr[t]:ptr[t + 1]] = [i for i, _ in p]
        tf[ptr[t]:ptr[t + 1]] = [c for _, c in p]
        idf[ptr[t]:ptr[t + 1]] = ix.idf(w)                     # math.log, as the scorer
    dl = ix.dl[doc]
    k1, b, avgdl = ix.k1, ix.b, ix.avgdl
    w = idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl))   # same expression and order as BM25.scores
    W = sp.csr_matrix((w, doc, ptr), shape=(len(terms), ix.N))
    Q = sp.csr_matrix((np.ones(len(doc)), doc, ptr), shape=(len(terms), ix.N)).T.tocsr()
    Q.sort_indices()                                           # term order inside each row = summation order
    return W, Q


def bm25_lists(ids, texts, depth=DEPTH, bs=256, log=None, workers=6):
    """Top-depth BM25 neighbours per film (query = the film's overview, as s5_neighbours). Returns (N, depth) int32."""
    import torch
    ix = BM25(list(ids), list(texts))
    assert (ix.ids == np.asarray(ids)).all(), "ids must be sorted ascending"
    W, Q = bm25_weights(ix)
    N = ix.N
    del ix
    L = np.empty((N, depth), np.int32)

    tls = threading.local()

    def block(s):
        Sb = Q[s:s + bs] @ W                                   # scipy SMMP: sums in Q's (sorted) column order
        m = Sb.shape[0]
        if getattr(tls, "buf", None) is None: tls.buf = np.empty((bs, N), np.float64)
        X = tls.buf[:m]
        X.fill(0.0)
        Sb.toarray(out=X)                                      # 0.0 + score = score exactly
        Xt = torch.from_numpy(X)
        Xt.masked_fill_(Xt == 0, -np.inf)                      # docs sharing no term are not candidates
        X[np.arange(m), s + np.arange(m)] = -np.inf
        return topk_ordered(X, depth)
    _run_blocks(N, bs, workers, block, L, log, "bm25")
    return L


# ---------------- fusion rrf-60-bidir from lists ----------------
def reverse_index(L):
    """Transpose of the lists: for each target t, the sources b with t in b's list, and t's 1-based rank there.
    Returns (ptr, src, rank) in CSR form (scipy's O(nnz) counting transpose; sources ascending)."""
    import scipy.sparse as sp
    N, depth = L.shape
    valid = L >= 0
    ptr = np.concatenate([[0], np.cumsum(valid.sum(1))])
    rank = np.broadcast_to(np.arange(1, depth + 1, dtype=np.int16), L.shape)[valid]
    A = sp.csr_matrix((rank, L[valid], ptr), shape=(N, N))
    T = A.T.tocsr()
    return T.indptr, T.indices.astype(np.int32, copy=False), T.data


def _rrf(R):
    return np.where(np.isfinite(R), 1.0 / (RRF_K + R), 0.0)   # same expression as p1s_lib.rrf


def _topk_groups(ptr, val, k):
    """Top-k entries per row; rows are contiguous runs ptr[r]:ptr[r+1] with columns ascending inside a run.
    Order (val desc, column asc), val > 0 only. Returns (m, k) entry positions, -1 padded."""
    m = len(ptr) - 1
    cnt = np.diff(ptr)
    u = np.repeat(np.arange(m), cnt)
    pos = np.arange(ptr[-1]) - ptr[u]
    P = np.full((m, max(int(cnt.max()), 1)), -np.inf)
    P[u, pos] = np.where(val > 0, val, -np.inf)
    sel = topk_ordered(P, k).astype(np.int64)                 # position asc = column asc inside a row
    return np.where(sel >= 0, ptr[:-1, None] + sel, -1)


def fuse_lists(Lb, Ld, k=NB_K, block=1024, log=None):
    """rrf-60-bidir from top-DEPTH lists. Returns arrays (i, rank, j, F, u8, src) like fuse_bidir rows."""
    N = len(Lb)
    revb, revd = reverse_index(Lb), reverse_index(Ld)
    out = []
    for s in range(0, N, block):
        e = min(N, s + block)
        parts = []                                             # (local row, col, method slot, rank)
        for slot, L in ((0, Lb), (1, Ld)):                     # forward: rank of b in a's list
            Lk = L[s:e]
            r, c = np.nonzero(Lk >= 0)
            parts.append((r, Lk[r, c], slot, c + 1))
        for slot, (ptr, src, rank) in ((2, revb), (3, revd)):  # reverse: rank of a in b's list
            cnt = np.diff(ptr[s:e + 1])
            r = np.repeat(np.arange(e - s), cnt)
            parts.append((r, src[ptr[s]:ptr[e]], slot, rank[ptr[s]:ptr[e]].astype(np.int64)))
        key = np.concatenate([p[0].astype(np.int64) * N + p[1] for p in parts])
        uk, inv = np.unique(key, return_inverse=True)
        R = np.full((4, len(uk)), np.inf)
        o = 0
        for r, c, slot, rk in parts:
            R[slot, inv[o:o + len(r)]] = rk
            o += len(r)
        rb_f, rd_f, rb_r, rd_r = R
        s_f = _rrf(rb_f) + _rrf(rd_f)                          # s(a->b): bm25 term + dense term
        s_r = _rrf(rb_r) + _rrf(rd_r)                          # s(b->a)
        F = s_f + s_r
        u = uk // N; col = uk % N
        ptr = np.concatenate([[0], np.cumsum(np.bincount(u, minlength=e - s))])
        topm = _topk_groups(ptr, F, k)                         # (m, k) entry positions
        fwdm = _topk_groups(ptr, s_f, k)
        in_fwd = ((topm[:, :, None] == fwdm[:, None, :]) & (fwdm[:, None, :] >= 0)).any(-1)
        ok = topm >= 0
        top = topm[ok]
        ut = np.nonzero(ok)[0]
        rk = np.nonzero(ok)[1] + 1
        topF = F[topm[:, 0]][ut]
        u8 = np.rint(255 * F[top] / topF).astype(np.int64)
        src_bits = ((np.minimum(rb_f, rb_r)[top] <= k).astype(np.int64)
                    | (np.minimum(rd_f, rd_r)[top] <= k).astype(np.int64) << 1
                    | (~in_fwd[ok]).astype(np.int64) << 2)
        out.append((ut + s, rk, col[top], F[top], u8, src_bits))
        if log: log(f"fuse {e}/{N}")
    return tuple(np.concatenate(x) for x in zip(*out))


def build_lists(ids, texts, E, depth=DEPTH, dense_block=1024, bm25_block=256, log=None, bm25_workers=6,
                dense_workers=2):
    t = {}
    t0 = time.time(); Lb = bm25_lists(ids, texts, depth, bm25_block, log, bm25_workers)
    t["bm25_lists_s"] = round(time.time() - t0, 1)
    t["rss_after_bm25_gb"] = peak_rss_gb()
    t0 = time.time(); Ld = dense_lists(E, depth, dense_block, log, dense_workers)
    t["dense_lists_s"] = round(time.time() - t0, 1)
    t["rss_after_dense_gb"] = peak_rss_gb()
    return Lb, Ld, t


def to_frame(ids, rows):
    import pandas as pd
    i, rk, j, F, u8, src = rows
    return pd.DataFrame({"tmdb_id": ids[i].astype("uint32"), "rank": rk.astype("uint8"),
                         "neighbour_id": ids[j].astype("uint32"), "score": np.round(F, 10),
                         "score_u8": u8.astype("uint8"), "src": src.astype("uint8")})


if __name__ == "__main__":
    from p1s_lib import EMBED_CFG, INDEX, load_corpus
    from s5_neighbours import load_vecs, nb_fingerprint
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="neighbours_blocked.parquet")
    ap.add_argument("--keep-lists", action="store_true")
    ap.add_argument("--dense-block", type=int, default=1024)
    ap.add_argument("--bm25-block", type=int, default=256)
    ap.add_argument("--bm25-workers", type=int, default=6)
    ap.add_argument("--dense-workers", type=int, default=2)
    ap.add_argument("--fuse-block", type=int, default=1024)
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()
    log = (lambda m: print(m, file=sys.stderr, flush=True)) if a.v else None
    t0 = time.time()
    corp = load_corpus(["id", "overview", "text_md5"], "pool").sort_values("id")
    ids = corp.id.to_numpy()
    E = load_vecs(EMBED_CFG, ids, corp.text_md5.tolist())
    Lb, Ld, timing = build_lists(ids, corp.overview.tolist(), E, DEPTH, a.dense_block, a.bm25_block, log,
                                 a.bm25_workers, a.dense_workers)
    t = time.time()
    nb = to_frame(ids, fuse_lists(Lb, Ld, NB_K, a.fuse_block, log))
    timing["fuse_s"] = round(time.time() - t, 1)
    INDEX.mkdir(parents=True, exist_ok=True)
    nb.to_parquet(INDEX / a.out, index=False)
    if a.keep_lists:
        np.save(INDEX / "lists_bm25.npy", Lb); np.save(INDEX / "lists_dense.npy", Ld)
    nfp, cfg = nb_fingerprint()
    per = nb.groupby("tmdb_id").size()
    info = dict(nb_fp=nfp[:12], params=cfg, builder="s5_blocked", films=len(ids), lists=int(per.size),
                list_len_min=int(per.min()), rows=len(nb),
                src_counts={str(k): int(v) for k, v in nb.src.value_counts().sort_index().items()},
                timing=timing, total_s=round(time.time() - t0, 1), peak_rss_gb=peak_rss_gb())
    (INDEX / (a.out.rsplit(".", 1)[0] + ".json")).write_text(json.dumps(info, indent=1) + "\n")
    print(json.dumps(info))
