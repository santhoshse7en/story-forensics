"""Quick check of 02's evaluation pairs on the 5,000-film proof slice. NOT a benchmark and NOT comparable with sfb-v1.

Usage: python pairs_check.py  (needs S3 doc + inst caches; rebuilds the S5 matrices in memory)
For each pair with both_in_sample = 1: rank of b in a's list (fwd) and of a in b's list (rev), per method.
Shipped method = "fused_bidir" (rrf-60-bidir, what neighbours.parquet holds; checked against the file).
Comparison methods: bm25, dense (symmetric Qwen3), dense_inst (instruction query side), rrf_fwd (forward-only RRF of
bm25 + dense), rrf_inst_fwd (forward-only RRF of bm25 + dense_inst), fused_bidir_inst (bidir with dense_inst).
X31 (same_overview = 1) is reported separately and excluded from the relation tables.
Writes results/pairs_ranks.csv and results/pairs_summary.csv.
"""
import numpy as np
import pandas as pd

from p1s_lib import CORPUS, INDEX, rrf
from s5_neighbours import build

HERE = __import__("pathlib").Path(__file__).resolve().parent
M = build(with_inst=True)
ids = M["ids"]
pos = {int(t): i for i, t in enumerate(ids)}


def scores_from(*Rs, bidir):
    s = sum(rrf(R) for R in Rs)
    F = s + s.T if bidir else s
    np.fill_diagonal(F, 0.0)
    return F


def inv(R):  # rank matrices as scores (higher is better), 0 where absent
    X = np.where(np.isfinite(R), 1.0 / R, 0.0); np.fill_diagonal(X, 0.0); return X


SC = {"bm25": inv(M["R_bm25"]), "dense": inv(M["R_dense"]), "dense_inst": inv(M["R_inst"]),
      "rrf_fwd": scores_from(M["R_bm25"], M["R_dense"], bidir=False),
      "rrf_inst_fwd": scores_from(M["R_bm25"], M["R_inst"], bidir=False),
      "fused_bidir": scores_from(M["R_bm25"], M["R_dense"], bidir=True),
      "fused_bidir_inst": scores_from(M["R_bm25"], M["R_inst"], bidir=True)}


def rank(X, i, j):
    """1-based rank of j in row i (score desc, tmdb_id asc), None if score <= 0."""
    r, v = X[i], X[i, j]
    if v <= 0: return None
    return int((r > v).sum() + ((r == v) & (ids < ids[j])).sum() + 1)


pairs = pd.read_csv(CORPUS / "pairs.csv")
pairs = pairs[pairs.both_in_sample == 1].copy()
rows = []
for p in pairs.itertuples():
    i, j = pos[p.a], pos[p.b]
    for m, X in SC.items():
        rows.append(dict(a=p.a, b=p.b, relation=p.relation, same_overview=p.same_overview, method=m,
                         fwd=rank(X, i, j), rev=rank(X, j, i)))
R = pd.DataFrame(rows)
R.to_csv(HERE / "results" / "pairs_ranks.csv", index=False)

# the shipped lists must agree with the matrix ranks
nb = pd.read_parquet(INDEX / "neighbours.parquet")
lk = {(a, b): r for a, b, r in zip(nb.tmdb_id.astype(int), nb.neighbour_id.astype(int), nb["rank"].astype(int))}
fb = R[R.method == "fused_bidir"]
for a, b, f, r in zip(fb.a, fb.b, fb.fwd, fb.rev):
    assert lk.get((a, b)) == (f if f is not None and f == f and f <= 50 else None), (a, b, f, lk.get((a, b)))
    assert lk.get((b, a)) == (r if r is not None and r == r and r <= 50 else None), (b, a, r)


def hits(s, k):
    return int((s.fillna(10 ** 9) <= k).sum())


out = []
for (m, rel), g in R.groupby(["method", R.relation.where(R.same_overview == 0, "X31_same_overview")]):
    out.append(dict(method=m, relation=rel, n=len(g), fwd_top10=hits(g.fwd, 10), fwd_k50=hits(g.fwd, 50),
                    rev_top10=hits(g.rev, 10), rev_k50=hits(g.rev, 50),
                    either_top10=hits(np.minimum(g.fwd.fillna(1e9), g.rev.fillna(1e9)), 10),
                    either_k50=hits(np.minimum(g.fwd.fillna(1e9), g.rev.fillna(1e9)), 50)))
S = pd.DataFrame(out)
S.to_csv(HERE / "results" / "pairs_summary.csv", index=False)
pd.set_option("display.width", 200); pd.set_option("display.max_rows", 200)
print(S.to_string(index=False))
