"""Pair check from top-DEPTH lists (scales to the full pool). NOT a benchmark and NOT comparable with sfb-v1.

Usage: [SF_SLICE=...] python pairs_check_lists.py [--compare]
Needs <INDEX>/lists_bm25.npy and lists_dense.npy (s5_blocked.py --keep-lists) or rebuilds them in memory.
Methods: bm25, dense, rrf_fwd, fused_bidir, with the same rank definitions as pairs_check.py (rank in the row by score
desc, tmdb_id asc; None where the score is 0; bm25/dense ranks only within DEPTH). No instruction-side methods.
--compare: assert the ranks equal pairs_check.py's CSV for these four methods (where that CSV exists).
Writes results/pairs_ranks_lists_<slice>.csv and results/pairs_summary_lists_<slice>.csv.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

import s5_blocked as S
from p1s_lib import CORPUS, EMBED_CFG, INDEX, SLICE, load_corpus

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--compare", action="store_true")
a = ap.parse_args()

corp = load_corpus(["id", "overview", "text_md5"], "pool").sort_values("id")
ids = corp.id.to_numpy()
if (INDEX / "lists_bm25.npy").exists():
    Lb, Ld = np.load(INDEX / "lists_bm25.npy"), np.load(INDEX / "lists_dense.npy")
    assert len(Lb) == len(ids)
else:
    from s5_neighbours import load_vecs
    Lb, Ld, _ = S.build_lists(ids, corp.overview.tolist(), load_vecs(EMBED_CFG, ids, corp.text_md5.tolist()))
revb, revd = S.reverse_index(Lb), S.reverse_index(Ld)
pos = {int(t): i for i, t in enumerate(ids)}


def row_scores(i):
    """s(i->.) and F(i, .) over every b with a nonzero score; same float operations as fuse_bidir."""
    R = {}
    def put(js, ranks, slot):
        for j, r in zip(js.tolist(), ranks.tolist()):
            R.setdefault(j, [np.inf] * 4)[slot] = float(r)
    for slot, L in ((0, Lb), (1, Ld)):
        ok = L[i] >= 0
        put(L[i][ok], np.flatnonzero(ok) + 1, slot)
    for slot, (ptr, src, rank) in ((2, revb), (3, revd)):
        put(src[ptr[i]:ptr[i + 1]], rank[ptr[i]:ptr[i + 1]], slot)
    js = np.fromiter(R, np.int64, len(R))
    M = np.array([R[j] for j in js.tolist()]).reshape(-1, 4).T
    s_f = S._rrf(M[0]) + S._rrf(M[1]); s_r = S._rrf(M[2]) + S._rrf(M[3])
    return js, s_f, s_f + s_r


def rank_of(js, v, j):
    """1-based rank of j (score desc, index asc = tmdb_id asc); None if j has no positive score."""
    hit = np.flatnonzero(js == j)
    if not len(hit) or v[hit[0]] <= 0: return None
    x = v[hit[0]]
    return int((v > x).sum() + ((v == x) & (js < j)).sum() + 1)


def list_rank(L, i, j):
    h = np.flatnonzero(L[i] == j)
    return int(h[0] + 1) if len(h) else None


pairs = pd.read_csv(CORPUS / "pairs.csv")
pairs = pairs[(pairs.both_in_sample == 1) & pairs.a.isin(set(pos)) & pairs.b.isin(set(pos))]
rows = []
for p in pairs.itertuples():
    i, j = pos[p.a], pos[p.b]
    ri, rj = row_scores(i), row_scores(j)
    for m, f in (("bm25", lambda x, y, _: list_rank(Lb, x, y)), ("dense", lambda x, y, _: list_rank(Ld, x, y)),
                 ("rrf_fwd", lambda x, y, r: rank_of(r[0], r[1], y)), ("fused_bidir", lambda x, y, r: rank_of(r[0], r[2], y))):
        rows.append(dict(a=p.a, b=p.b, relation=p.relation, same_overview=p.same_overview,
                         overview_copy=getattr(p, "overview_copy", None), method=m, fwd=f(i, j, ri), rev=f(j, i, rj)))
R = pd.DataFrame(rows)
R.to_csv(HERE / "results" / f"pairs_ranks_lists_{SLICE}.csv", index=False)

if a.compare:
    ref = pd.read_csv(HERE / "results" / ("pairs_ranks.csv" if SLICE == "proof-s5000" else f"pairs_ranks_{SLICE}.csv"))
    ref = ref[ref.method.isin(["bm25", "dense", "rrf_fwd", "fused_bidir"])]
    k = ["a", "b", "method"]
    m = ref[k + ["fwd", "rev"]].merge(R[k + ["fwd", "rev"]], on=k, how="outer", suffixes=("_ref", "_new"))
    eq = lambda x, y: (x.isna() & y.isna()) | (x == y)
    bad = m[~(eq(m.fwd_ref, m.fwd_new.astype(float)) & eq(m.rev_ref, m.rev_new.astype(float)))]
    print(f"compare with pairs_check.py: {len(m)} rows, {len(bad)} differ")
    assert len(bad) == 0, bad.head()


def hits(s, k):
    return int((s.astype(float).fillna(10 ** 9) <= k).sum())


copied = (R.same_overview != 0) | R.overview_copy.notna()
out = []
for (m, rel), g in R.groupby(["method", R.relation.where(~copied, "copied_overview_rule6")]):
    either = np.minimum(g.fwd.astype(float).fillna(1e9), g.rev.astype(float).fillna(1e9))
    out.append(dict(method=m, relation=rel, n=len(g), fwd_top10=hits(g.fwd, 10), fwd_k50=hits(g.fwd, 50),
                    rev_top10=hits(g.rev, 10), rev_k50=hits(g.rev, 50), either_top10=hits(either, 10),
                    either_k50=hits(either, 50)))
Sm = pd.DataFrame(out)
Sm.to_csv(HERE / "results" / f"pairs_summary_lists_{SLICE}.csv", index=False)
print(Sm[Sm.method == "fused_bidir"].to_string(index=False))
