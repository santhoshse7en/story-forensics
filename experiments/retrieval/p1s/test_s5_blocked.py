"""Unit tests: s5_blocked (lists + list fusion) against the reference matrix code in p1s_lib (rank_matrix, fuse_bidir).

Usage: python test_s5_blocked.py   (no data files needed; random toy corpora with forced ties, duplicates, short rows)
"""
import numpy as np

import s5_blocked as S
from p1s_lib import BM25, fuse_bidir, rank_matrix

WORDS = "shark beach town killer wife memory loss girl hitman zombie virus city ghost house brothers birth mafia".split()


def lists_to_R(L, n):
    R = np.full((n, n), np.inf)
    for i, row in enumerate(L):
        for r, j in enumerate(row):
            if j >= 0: R[i, j] = r + 1
    return R


def ref_dense(E, ids, depth):
    C = E @ E.T
    np.fill_diagonal(C, -np.inf)
    return rank_matrix(C, ids, depth)


def ref_bm25(ids, texts, depth):
    ix = BM25(list(ids), texts)
    M = np.stack([ix.scores(t) for t in texts])
    np.fill_diagonal(M, -np.inf); M[M == 0] = -np.inf
    return rank_matrix(M, ids, depth)


def case(seed, n, depth, k, dup_frac, block):
    rng = np.random.default_rng(seed)
    ids = np.sort(rng.choice(10 ** 6, n, replace=False))
    base = rng.normal(size=(n, 8)).astype(np.float32)
    dup = rng.random(n) < dup_frac                              # exact duplicate vectors -> tied cosines
    base[dup] = base[rng.integers(0, n, dup.sum())]
    q = np.round(base, 1)                                       # coarse values -> many exact ties
    E = (q / np.linalg.norm(q, axis=1, keepdims=True)).astype(np.float32)
    texts = [" ".join(rng.choice(WORDS, rng.integers(1, 6))) for _ in range(n)]
    for i in np.flatnonzero(rng.random(n) < dup_frac): texts[i] = texts[rng.integers(0, n)]  # duplicate texts
    texts[0] = "qqqq zzzz"                                      # shares no term: empty BM25 row
    Ld = S.dense_lists(E, depth, bs=block)
    Lb = S.bm25_lists(ids, texts, depth, bs=block)
    Rd, Rb = ref_dense(E, ids, depth), ref_bm25(ids, texts, depth)
    assert (lists_to_R(Ld, n) == Rd).all(), ("dense", seed)
    assert (lists_to_R(Lb, n) == Rb).all(), ("bm25", seed)
    ref = fuse_bidir(Rb, Rd, ids, k)
    i, rk, j, F, u8, src = S.fuse_lists(Lb, Ld, k, block=max(2, block // 2))
    got = list(zip(i.tolist(), rk.tolist(), j.tolist(), F.tolist(), u8.tolist(), src.tolist()))
    assert got == [tuple(r) for r in ref], ("fusion", seed)     # exact, floats included
    return len(ref)


if __name__ == "__main__":
    n_rows = 0
    for seed, (n, depth, k, dup, block) in enumerate([(40, 7, 3, 0.3, 16), (60, 10, 5, 0.5, 7), (25, 30, 4, 0.2, 64),
                                                       (80, 12, 6, 0.0, 33), (50, 5, 5, 0.6, 50), (3, 7, 2, 0.0, 1)]):
        n_rows += case(seed, n, depth, k, dup, block)
    # topk_ordered: boundary tie falls back to the exact order (value desc, column asc)
    X = np.array([[1.0, 3.0, 2.0, 2.0, 2.0, -np.inf], [-np.inf, -np.inf, 0.5, -np.inf, -np.inf, -np.inf]])
    assert S.topk_ordered(X, 3).tolist() == [[1, 2, 3], [2, -1, -1]]
    print("test_s5_blocked ok:", n_rows, "fused rows compared exactly over 6 toy corpora")
