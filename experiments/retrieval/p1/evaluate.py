"""P1 pilot evaluation over the candidate set (20k pool sample + all pilot films). NOT a benchmark (n = 27 pairs).

Methods: BM25 (FTS5, overview only, P0 query builder), dense (minilm, mpnet, qwen3 symmetric doc-doc, qwen3_inst with
the task instruction on the query side), Qwen3 MRL truncation (first d dims, renormalised), quantisation (int8
per-dim, binary sign/hamming, binary docs with float query), and RRF fusion (k = 60) of BM25 with each dense method.
Dense ranks are exact over all candidates (self excluded). BM25 / RRF ranks are within their top-1000 lists.
Writes results/pilot_per_pair.csv, results/pilot_summary.csv, results/negatives.csv, results/cosine_stats.csv,
and data/p1/lists.pkl (top-1000 lists for the reranker).
"""
import pickle
import sqlite3
import time

import numpy as np
import pandas as pd

from common import DATA, NEGATIVES, POSITIVES, RES, mrr, rank_of, recall_at
from fts_query import query as fts_query

K, RRF_K = 1000, 60
cand = pd.read_parquet(DATA / "candidates.parquet")
ids = cand.tmdb_id.to_numpy()
pos = {int(t): i for i, t in enumerate(ids)}
ov = dict(zip(cand.tmdb_id, cand.overview))

# ---------- BM25 ----------
fts = sqlite3.connect(":memory:")
fts.execute("CREATE VIRTUAL TABLE f USING fts5(overview, tokenize='porter unicode61 remove_diacritics 2')")
fts.executemany("INSERT INTO f(rowid, overview) VALUES (?, ?)", zip(cand.tmdb_id.tolist(), cand.overview.tolist()))
fts.execute("INSERT INTO f(f) VALUES ('optimize')")


def bm25(a):
    res = [r for (r,) in fts.execute("SELECT rowid FROM f WHERE f MATCH ? ORDER BY bm25(f) LIMIT ?", (fts_query(ov[a]), K + 1))]
    return [r for r in res if r != a][:K]


# ---------- dense variants ----------
def norm(X):
    return X / np.linalg.norm(X, axis=1, keepdims=True)


E = {m: np.load(DATA / f"emb_{m}.npy") for m in ("minilm", "mpnet", "qwen3")}
E["qwen3_fp16w"] = np.load(DATA / "emb_qwen3_fp16.npy")
qids = np.load(DATA / "qemb_qwen3_ids.npy")
QI = dict(zip(qids.tolist(), np.load(DATA / "qemb_qwen3.npy")))


def int8_dequant(X):  # per-dimension min/max calibration over the corpus, 256 levels
    lo, hi = X.min(0), X.max(0)
    q = np.round((X - lo) / (hi - lo) * 255).astype(np.uint8)
    return q.astype(np.float32) / 255 * (hi - lo) + lo


variants = {}  # name -> (doc matrix, query function, kind)
for m in ("minilm", "mpnet", "qwen3", "qwen3_fp16w"):
    variants[m] = (E[m], (lambda a, M=E[m]: M[pos[a]]), "dot")
Q3 = E["qwen3"]
variants["qwen3_inst"] = (Q3, lambda a: QI[a], "dot")
for d in (512, 256, 128, 64):
    Dd = norm(Q3[:, :d])
    variants[f"qwen3_d{d}"] = (Dd, (lambda a, M=Dd: M[pos[a]]), "dot")
    variants[f"qwen3_inst_d{d}"] = (Dd, (lambda a, d=d: QI[a][:d] / np.linalg.norm(QI[a][:d])), "dot")
for d in (1024, 256):
    Dd = norm(Q3[:, :d])
    D8 = int8_dequant(Dd)
    variants[f"qwen3_inst_d{d}_int8"] = (D8, (lambda a, d=d: QI[a][:d] / np.linalg.norm(QI[a][:d])), "dot")
    B = np.where(Dd > 0, 1.0, -1.0).astype(np.float32)  # binary: +-1; dot of +-1 vectors = d - 2*hamming
    variants[f"qwen3_d{d}_bin_hamming"] = (B, (lambda a, M=B: M[pos[a]]), "dot")
    variants[f"qwen3_inst_d{d}_bin_asym"] = (B, (lambda a, d=d: QI[a][:d] / np.linalg.norm(QI[a][:d])), "dot")
M8 = int8_dequant(E["minilm"])
variants["minilm_int8"] = (M8, lambda a: E["minilm"][pos[a]], "dot")


def dense_rank(v, a, b):
    D, qf, _ = variants[v]
    s = D @ qf(a)
    s[pos[a]] = -np.inf
    tb = s[pos[b]]
    # ties (binary hamming) are broken pessimistically: count >= minus the target itself
    return int((s > tb).sum()) + 1 if not v.endswith("hamming") else int((s >= tb).sum()), s


def topk(s):
    top = np.argpartition(-s, K)[:K]
    return [int(x) for x in ids[top[np.argsort(-s[top])]]]


def rrf(*lists):
    sc = {}
    for lst in lists:
        for i, d in enumerate(lst): sc[d] = sc.get(d, 0) + 1 / (RRF_K + i + 1)
    return [d for d, _ in sorted(sc.items(), key=lambda x: -x[1])][:K]


FUSE = ["minilm", "mpnet", "qwen3", "qwen3_inst", "qwen3_inst_d256", "qwen3_inst_d256_int8"]
rows, lists = [], {}
t0 = time.time()
lat = {"bm25": [], "dense_qwen3_1024": []}
for pi, (a, b, lab) in enumerate(POSITIVES):
    for d, (q, t) in (("fwd", (a, b)), ("rev", (b, a))):
        t1 = time.perf_counter(); bl = bm25(q); lat["bm25"].append(time.perf_counter() - t1)
        rows.append(dict(pair=pi + 1, label=lab, dir=d, query=q, target=t, method="bm25", rank=rank_of(bl, t)))
        lists[(q, "bm25")] = bl
        for v in variants:
            t1 = time.perf_counter()
            r, s = dense_rank(v, q, t)
            if v == "qwen3": lat["dense_qwen3_1024"].append(time.perf_counter() - t1)
            rows.append(dict(pair=pi + 1, label=lab, dir=d, query=q, target=t, method=v, rank=r,
                             cos=float(variants[v][0][pos[t]] @ variants[v][1](q))))
            if v in FUSE:
                dl = topk(s); lists[(q, v)] = dl
                fl = rrf(dl, bl); lists[(q, f"rrf_bm25+{v}")] = fl
                rows.append(dict(pair=pi + 1, label=lab, dir=d, query=q, target=t, method=f"rrf_bm25+{v}", rank=rank_of(fl, t)))
df = pd.DataFrame(rows)
df.to_csv(RES / "pilot_per_pair.csv", index=False)
pickle.dump(lists, open(DATA / "lists.pkl", "wb"))


def summ(r):
    r = [None if pd.isna(x) else int(x) for x in r]
    return {"n": len(r), "R@1": recall_at(r, 1), "R@10": recall_at(r, 10), "R@50": recall_at(r, 50),
            "R@100": recall_at(r, 100), "MRR": mrr(r)}


out = []
for m, g in df.groupby("method", sort=False):
    for d in ("fwd", "rev"):
        out.append(dict(method=m, dir=d, **summ(g[g.dir == d]["rank"])))
    both = g.groupby("pair")["rank"].min()
    out.append(dict(method=m, dir="either", **summ(both)))
    out.append(dict(method=m, dir="all54", **summ(g["rank"])))
S = pd.DataFrame(out).round(3)
S.to_csv(RES / "pilot_summary.csv", index=False)

# ---------- negatives ----------
neg = []
for a, b, lab in NEGATIVES:
    bl = bm25(a)
    row = dict(label=lab, a=a, b=b, bm25=rank_of(bl, b))
    for v in ("minilm", "mpnet", "qwen3", "qwen3_inst"):
        r, s = dense_rank(v, a, b)
        row[v] = r; row[f"{v}_cos"] = round(float(variants[v][0][pos[b]] @ variants[v][1](a)), 3)
        if v in ("minilm", "qwen3_inst"): row[f"rrf_bm25+{v}"] = rank_of(rrf(topk(s), bl), b)
    for v in FUSE:  # store negative-query lists so rerank.py can test them
        _, s = dense_rank(v, a, b); lists[(a, f"rrf_bm25+{v}")] = rrf(topk(s), bl)
    neg.append(row)
pickle.dump(lists, open(DATA / "lists.pkl", "wb"))
N = pd.DataFrame(neg)
N.to_csv(RES / "negatives.csv", index=False)

# ---------- cosine separation: positives vs negatives vs each query's 10th / 100th neighbour ----------
cs = []
for v in ("minilm", "mpnet", "qwen3", "qwen3_inst"):
    p = df[(df.method == v)]["cos"]
    n = N[f"{v}_cos"]
    k10, k100 = [], []
    for a, b, _ in POSITIVES:
        _, s = dense_rank(v, a, b); ss = np.sort(s)[::-1]; k10.append(ss[9]); k100.append(ss[99])
    cs.append(dict(method=v, pos_min=p.min(), pos_median=p.median(), pos_max=p.max(), neg_min=n.min(), neg_max=n.max(),
                   q_10th_nn_median=float(np.median(k10)), q_100th_nn_median=float(np.median(k100)),
                   pos_below_neg_max=int((p < n.max()).sum())))
C = pd.DataFrame(cs).round(3)
C.to_csv(RES / "cosine_stats.csv", index=False)

pd.set_option("display.width", 250); pd.set_option("display.max_rows", 400)
print(S[S.dir.isin(["fwd", "rev", "either"])].to_string(index=False))
print(N.to_string(index=False)); print(C.to_string(index=False))
print({k: f"median {np.median(v) * 1000:.1f} ms" for k, v in lat.items()}, f"total {time.time() - t0:.0f}s")
