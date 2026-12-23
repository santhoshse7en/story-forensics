"""Retrieval-quality regression: proof-s50000 (snapshot 2026-12-15) vs proof-s50000-2026-12-22 (snapshot 2026-12-22).

SAMPLE-ONLY, NOT sfb-v1. Reads both slices' corpora and 03 outputs; writes nothing outside results/ here.
Usage (from this directory):  HF_HUB_OFFLINE=1 python snapshot_regression.py [--skip-model]
Needs, per slice: data/corpus/<slice>/{corpus.parquet,pairs.csv}, data/retrieval/<slice>/{neighbours.parquet,bm25/},
experiments/retrieval/p1s/results/pairs_ranks_<slice>.csv (pairs_check.py --no-inst), the Qwen3 doc cache.
Sections: pairs (P@10, R@10, NDCG@10, paired bootstrap), negatives, cross-language pairs, author-made cross-language
queries (Qwen3 query side, needs the local model; --skip-model skips), BM25 expected tops, latency (Python, both
builds interleaved), list overlap (Jaccard, RBO; NOT a quality metric). Writes results/*.csv and results/summary.json.
"""
import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "experiments" / "retrieval" / "p1s"))
sys.path.insert(0, str(REPO / "experiments" / "retrieval" / "p1"))
from p1s_lib import BM25, CACHE_EMBED, EMBED_CFG, LEX_MIN_CHARS, QWEN_TASK, fp, gpu_lock, tokenize  # noqa: E402

OLD, NEW = "proof-s50000", "proof-s50000-2026-12-22"
SLICES = (OLD, NEW)
RES = HERE / "results"
RES.mkdir(exist_ok=True)
SEED = 20261222
ap = argparse.ArgumentParser()
ap.add_argument("--skip-model", action="store_true")
ap.add_argument("--boot", type=int, default=10000)
A = ap.parse_args()
OUT = {"note": "sample-only, NOT sfb-v1", "old": OLD, "new": NEW}


def corpus(s):
    return pd.read_parquet(REPO / "data" / "corpus" / s / "corpus.parquet",
                           columns=["id", "title", "overview", "text_md5", "in_pool", "original_language"])


C = {s: corpus(s) for s in SLICES}
NB = {s: pd.read_parquet(REPO / "data" / "retrieval" / s / "neighbours.parquet") for s in SLICES}
LISTS = {s: {int(k): g.sort_values("rank").neighbour_id.astype(int).tolist() for k, g in NB[s].groupby("tmdb_id")}
         for s in SLICES}
POOL = {s: set(C[s].id[C[s].in_pool].astype(int)) for s in SLICES}

# ---------------- 1. pairs: same pairs in both, both members in pool in both ----------------
P = {s: pd.read_csv(REPO / "data" / "corpus" / s / "pairs.csv") for s in SLICES}
assert P[OLD][["a", "b", "relation"]].equals(P[NEW][["a", "b", "relation"]]), "pair sets differ"
pairs = P[NEW].copy()
both = pairs.a.isin(POOL[OLD] & POOL[NEW]) & pairs.b.isin(POOL[OLD] & POOL[NEW])
copied = (pairs.same_overview != 0) | pairs.overview_copy.notna()
OUT["pairs"] = dict(total=len(pairs), both_in_pool_both_builds=int(both.sum()), rule6_copied_excluded=int((both & copied).sum()))
pairs = pairs[both & ~copied].reset_index(drop=True)
RK = {}
for s in SLICES:
    r = pd.read_csv(REPO / "experiments" / "retrieval" / "p1s" / "results" / f"pairs_ranks_{s}.csv")
    RK[s] = {(int(a), int(b), m): (f, v) for a, b, m, f, v in zip(r.a, r.b, r.method, r.fwd, r.rev)}


def rank(s, q, p, method="fused_bidir"):
    """rank of p in q's list (full fused ranking from pairs_check.py), inf if absent."""
    if (q, p, method) in RK[s]: x = RK[s][(q, p, method)][0]
    else: x = RK[s][(p, q, method)][1]
    return float(x) if x == x and x is not None else math.inf


# shipped lists must agree with pairs_check ranks (<= 50)
for s in SLICES:
    for a, b in zip(pairs.a, pairs.b):
        for q, p in ((a, b), (b, a)):
            r = rank(s, q, p); L = LISTS[s][q]
            assert (L.index(p) + 1 if p in L else math.inf) == (r if r <= 50 else math.inf), (s, q, p, r)

REL = {"strict (remake, validated by 01)": {"remake"},
       "lenient (remake + remake_candidate + same_source)": {"remake", "remake_candidate", "same_source"}}


def query_metrics(rels, method="fused_bidir"):
    sub = pairs[pairs.relation.isin(rels)]
    q2p = {}
    for a, b in zip(sub.a, sub.b):
        q2p.setdefault(int(a), set()).add(int(b)); q2p.setdefault(int(b), set()).add(int(a))
    rows = []
    for q, ps in sorted(q2p.items()):
        d = {"query": q, "n_rel": len(ps)}
        for s in SLICES:
            rr = [rank(s, q, p, method) for p in ps]
            h = [r for r in rr if r <= 10]
            idcg = sum(1 / math.log2(i + 1) for i in range(1, min(len(ps), 10) + 1))
            d[f"P10_{s}"] = len(h) / 10; d[f"R10_{s}"] = len(h) / len(ps)
            d[f"NDCG10_{s}"] = sum(1 / math.log2(r + 1) for r in h) / idcg
        rows.append(d)
    return pd.DataFrame(rows)


def boot_ci(diff, n=A.boot):
    rng = np.random.default_rng(SEED)
    m = diff[rng.integers(0, len(diff), (n, len(diff)))].mean(1)
    return float(np.quantile(m, 0.025)), float(np.quantile(m, 0.975))


OUT["metrics"] = []
for name, rels in REL.items():
    for method in ("fused_bidir", "dense", "bm25"):
        Q = query_metrics(rels, method)
        Q.to_csv(RES / f"query_metrics_{method}_{name.split()[0]}.csv", index=False)
        for met in ("P10", "R10", "NDCG10"):
            o, n = Q[f"{met}_{OLD}"].to_numpy(), Q[f"{met}_{NEW}"].to_numpy()
            d = n - o
            lo, hi = boot_ci(d)
            OUT["metrics"].append(dict(relevance=name, method=method, metric=met, queries=len(Q), old=round(o.mean(), 4),
                                       new=round(n.mean(), 4), diff=round(d.mean(), 4), ci95=[round(lo, 4), round(hi, 4)],
                                       better=int((d > 0).sum()), worse=int((d < 0).sum()), same=int((d == 0).sum())))

# per-pair rank changes (fused, both directions)
chg = []
for p in pairs.itertuples():
    row = dict(a=p.a, a_title=p.a_title, b=p.b, b_title=p.b_title, relation=p.relation)
    for s in SLICES:
        row[f"fwd_{s}"] = rank(s, p.a, p.b); row[f"rev_{s}"] = rank(s, p.b, p.a)
    chg.append(row)
CH = pd.DataFrame(chg)
CH.to_csv(RES / "pair_ranks_old_new.csv", index=False)
OUT["pair_rank_changes"] = {}
for rel, g in CH.groupby("relation"):
    d = {}
    for s in SLICES:
        e = np.minimum(g[f"fwd_{s}"], g[f"rev_{s}"])
        d[s] = dict(n=len(g), fwd_top10=int((g[f"fwd_{s}"] <= 10).sum()), fwd_k50=int((g[f"fwd_{s}"] <= 50).sum()),
                    either_top10=int((e <= 10).sum()), either_k50=int((e <= 50).sum()))
    d["fwd_rank_changed"] = int(((CH.relation == rel) & (CH[f"fwd_{OLD}"] != CH[f"fwd_{NEW}"])).sum())
    OUT["pair_rank_changes"][rel] = d

# ---------------- 2. negatives (a hit is bad) ----------------
neg = CH[CH.relation == "negative"]
OUT["negatives"] = neg[["a_title", "b_title", f"fwd_{OLD}", f"rev_{OLD}", f"fwd_{NEW}", f"rev_{NEW}"]].replace(
    math.inf, None).to_dict("records")

# ---------------- 3. cross-language pairs (Indian language on at least one side, languages differ) ----------------
IND = {"hi", "ta", "te", "ml", "kn", "bn", "mr", "si"}
xl = pairs[(pairs.a_lang != pairs.b_lang) & (pairs.a_lang.isin(IND) | pairs.b_lang.isin(IND))]
xr = CH.merge(xl[["a", "b", "a_lang", "b_lang"]], on=["a", "b"])
xr.to_csv(RES / "crosslang_pairs_old_new.csv", index=False)
OUT["crosslang_pairs"] = {}
for rel, g in xr.groupby("relation"):
    OUT["crosslang_pairs"][rel] = {s: dict(n=len(g), either_top10=int((np.minimum(g[f"fwd_{s}"], g[f"rev_{s}"]) <= 10).sum()),
                                           either_k50=int((np.minimum(g[f"fwd_{s}"], g[f"rev_{s}"]) <= 50).sum()))
                                   for s in SLICES}
    OUT["crosslang_pairs"][rel]["ranks_changed"] = int(((g[f"fwd_{OLD}"] != g[f"fwd_{NEW}"]) | (g[f"rev_{OLD}"] != g[f"rev_{NEW}"])).sum())


# ---------------- 4. author-made cross-language queries (P1, Qwen3 query side) ----------------
def pool_vecs(s):
    D = CACHE_EMBED / fp(EMBED_CFG)[:12]
    ci, cm = np.load(D / "tmdb_ids.npy"), np.load(D / "text_md5.npy")
    V = np.concatenate([np.load(c) for c in sorted(D.glob("vec_*.npy"))])[:len(ci)]
    row = {(int(i), str(m)): k for k, (i, m) in enumerate(zip(ci, cm))}
    p = C[s][C[s].in_pool].sort_values("id")
    return p.id.to_numpy(), V[[row[(int(i), m)] for i, m in zip(p.id, p.text_md5)]]


if not A.skip_model:
    from crosslang_queries import QUERIES
    fam = {}
    for a, b, r in zip(P[NEW].a, P[NEW].b, P[NEW].relation):
        if r in REL["lenient (remake + remake_candidate + same_source)"]:
            fam.setdefault(int(a), {int(a)}).add(int(b)); fam.setdefault(int(b), {int(b)}).add(int(a))
    from sentence_transformers import SentenceTransformer
    texts = [q[3] for q in QUERIES]
    with gpu_lock("03-snapshot-regression"):
        model = SentenceTransformer(EMBED_CFG["model"], device="mps", revision=EMBED_CFG["revision"])
        Qp = model.encode(texts, normalize_embeddings=True, convert_to_numpy=True).astype(np.float32)
        Qi = model.encode(texts, prompt=f"Instruct: {QWEN_TASK}\nQuery:", normalize_embeddings=True,
                          convert_to_numpy=True).astype(np.float32)
        del model
    rows = []
    for s in SLICES:
        ids, V = pool_vecs(s)
        for side, Qm in (("plain", Qp), ("inst", Qi)):
            S_ = (Qm / np.linalg.norm(Qm, axis=1, keepdims=True)) @ V.T
            for i, (t, l, k, _) in enumerate(QUERIES):
                sc = S_[i]
                rk = lambda x: (int((sc > sc[np.flatnonzero(ids == x)[0]]).sum()) + 1) if x in POOL[s] else None
                fr = [r for r in (rk(x) for x in fam.get(t, {t})) if r]
                rows.append(dict(slice=s, side=side, target=t, lang=l, kind=k, in_pool=t in POOL[s], rank=rk(t),
                                 fam_rank=min(fr) if fr else None, top10=[int(x) for x in ids[np.argsort(-sc, kind="stable")[:10]]]))
    XQ = pd.DataFrame(rows)
    XQ.to_csv(RES / "crosslang_queries_old_new.csv", index=False)
    OUT["crosslang_queries"] = []
    for (side, l, k), g in XQ.groupby(["side", "lang", "kind"]):
        d = dict(side=side, lang=l, kind=k)
        for s in SLICES:
            h = g[g.slice == s]
            d[s] = dict(n=len(h), target_top1=int((h["rank"] == 1).sum()), target_top10=int((h["rank"] <= 10).sum()),
                        ranks=h["rank"].tolist(), fam_ranks=h.fam_rank.tolist())
        OUT["crosslang_queries"].append(d)
    tt = XQ.pivot_table(index=["side", "target", "lang", "kind"], columns="slice", values="top10", aggfunc="first")
    OUT["crosslang_queries_top10_identical"] = int(sum(a == b for a, b in zip(tt[OLD], tt[NEW]))), len(tt)


# ---------------- 5. BM25: in-memory reader from the intermediate files (same code for both builds) ----------------
class Reader:
    def __init__(self, d):
        self.ix = json.loads((d / "index.json").read_text())
        docs = pd.read_parquet(d / "docs.parquet"); post = pd.read_parquet(d / "postings.parquet")
        self.ids = docs.tmdb_id.to_numpy(np.int64); dl = docs.doc_length.to_numpy(float)
        N, avg, k1, b = self.ix["N"], self.ix["avgdl"], self.ix["k1"], self.ix["b"]
        self.norm = k1 * (1 - b + b * dl / avg); self.k1 = k1; self.N = N
        t = post.term.to_numpy(); cut = np.flatnonzero(t[1:] != t[:-1]) + 1
        starts = np.r_[0, cut]; ends = np.r_[cut, len(t)]
        dd, tf = post.doc.to_numpy(np.int64), post.tf.to_numpy(float)
        self.post = {t[s]: (dd[s:e], tf[s:e]) for s, e in zip(starts, ends)}

    def search(self, q, k=50):
        sc = np.zeros(self.N)
        for w in sorted(set(tokenize(q))):
            if w not in self.post: continue
            d, tf = self.post[w]; df = len(d)
            sc[d] += math.log(1 + (self.N - df + 0.5) / (df + 0.5)) * tf * (self.k1 + 1) / (tf + self.norm[d])
        nz = np.flatnonzero(sc > 0)
        o = nz[np.lexsort((self.ids[nz], -sc[nz]))]
        return self.ids[o[:k]], self.ids[o], sc


t0 = time.perf_counter()
RD = {}
for s in SLICES:
    t = time.perf_counter(); RD[s] = Reader(REPO / "data" / "retrieval" / s / "bm25"); OUT.setdefault("bm25_load_s", {})[s] = round(time.perf_counter() - t, 2)
GOLD = {s: json.loads((REPO / "experiments" / "retrieval" / "p1s" / "golden" / f"bm25_{s.replace('-', '_')}.json").read_text())
        for s in SLICES}
# reader == golden (top-5 ids) on both builds
for s in SLICES:
    for q in GOLD[s]["queries"]:
        assert RD[s].search(q["query"], 5)[0].tolist() == [t["tmdb_id"] for t in q["top5"]], (s, q["query"])
# expected tops: author-chosen targets that are in both samples (not labelled ground truth beyond "this is the film")
EXPECT = [("a great white shark terrorises a small beach town", [578]),
          ("a man with short-term memory loss hunts the killer of his wife", [77, 69636]),
          ("Mafia don's son takes over the family crime business", [238]),
          ("Poor farmers hire seven warriors, paying them only with food, to protect their village from bandits.", [346]),
          ("A newly married couple moves into an old family mansion believed to be haunted, despite the family's objections, and strange supernatural events begin.", [84368]),
          ("A gifted but short-tempered surgeon destroys himself with alcohol and drugs after his girlfriend is taken away from him.", [473234])]
OUT["bm25_expected"] = []
for q, tg in EXPECT:
    d = dict(query=q[:60], targets=tg)
    for s in SLICES:
        _, allids, _ = RD[s].search(q, 10)
        pos = {int(x): i + 1 for i, x in enumerate(allids)}
        d[s] = {int(t): pos.get(t) for t in tg}
    OUT["bm25_expected"].append(d)
OUT["bm25_golden_top5"] = []
for qo, qn in zip(GOLD[OLD]["queries"], GOLD[NEW]["queries"]):
    assert qo["query"] == qn["query"]
    a, b = [t["tmdb_id"] for t in qo["top5"]], [t["tmdb_id"] for t in qn["top5"]]
    OUT["bm25_golden_top5"].append(dict(query=qo["query"][:50], same_order=a == b, overlap=len(set(a) & set(b)),
                                        n_scored_old=qo["n_scored"], n_scored_new=qn["n_scored"]))

# ---------------- 6. latency (Python, same machine, builds interleaved) ----------------
rng = np.random.default_rng(SEED)
common = C[OLD][["id", "overview", "text_md5"]].merge(C[NEW][["id", "text_md5"]], on=["id", "text_md5"])
common = common[common.overview.str.len() >= LEX_MIN_CHARS]
qs = [q["query"] for q in GOLD[OLD]["queries"]] + [" ".join(o.split()[:12]) for o in
                                                      common.overview.iloc[rng.choice(len(common), 490, replace=False)]]
lat = {s: [] for s in SLICES}
for rep in range(5):
    for s in (SLICES if rep % 2 == 0 else SLICES[::-1]):
        for q in qs:
            t = time.perf_counter(); RD[s].search(q, 50); lat[s].append(time.perf_counter() - t)
nbt = {s: [] for s in SLICES}; nbl = {s: [] for s in SLICES}
for rep in range(5):
    for s in (SLICES if rep % 2 == 0 else SLICES[::-1]):
        t = time.perf_counter(); df = pd.read_parquet(REPO / "data" / "retrieval" / s / "neighbours.parquet")
        nbt[s].append(time.perf_counter() - t)
        ti = df.tmdb_id.to_numpy(); nid = df.neighbour_id.to_numpy()
        look = rng.choice(np.unique(ti), 1000, replace=False)
        for f in look:
            t = time.perf_counter(); i = np.searchsorted(ti, f); _ = nid[i:i + 50].tolist(); nbl[s].append(time.perf_counter() - t)
OUT["latency"] = {s: dict(bm25_queries=len(qs), bm25_runs=len(lat[s]), bm25_median_ms=round(1e3 * np.median(lat[s]), 3),
                          bm25_p95_ms=round(1e3 * np.quantile(lat[s], 0.95), 3),
                          nb_parquet_load_median_ms=round(1e3 * np.median(nbt[s]), 1),
                          nb_lookup_median_us=round(1e6 * np.median(nbl[s]), 2),
                          nb_lookup_p95_us=round(1e6 * np.quantile(nbl[s], 0.95), 2)) for s in SLICES}


# ---------------- 7. list overlap (NOT a quality metric) ----------------
def rbo(a, b, p=0.9):
    """RBO_ext (Webber et al. 2010, eq. 32) for two equal-length lists (k = 50)."""
    k = len(a); sa, sb = set(), set(); x = 0; s = 0.0
    for d in range(1, k + 1):
        x += (a[d - 1] in sb) + (b[d - 1] in sa) + (a[d - 1] == b[d - 1])
        sa.add(a[d - 1]); sb.add(b[d - 1])
        s += x / d * p ** d
    return (1 - p) / p * s + (x / k) * p ** k


assert math.isclose(rbo(list(range(50)), list(range(50))), 1.0) and rbo(list(range(50)), list(range(50, 100))) == 0.0
assert rbo([1, 2, 3], [2, 1, 3]) < 1.0 and math.isclose(rbo([1, 2, 3], [2, 1, 3]), rbo([2, 1, 3], [1, 2, 3]))
cm = C[OLD][["id", "text_md5"]].merge(C[NEW][["id", "text_md5"]], on="id", suffixes=("_o", "_n"))
same_text = dict(zip(cm.id.astype(int), cm.text_md5_o == cm.text_md5_n))
ov = []
for f in sorted(set(LISTS[OLD]) & set(LISTS[NEW])):
    a, b = LISTS[OLD][f], LISTS[NEW][f]
    ov.append(dict(id=f, own_text_same=same_text[f], identical=a == b, jacc50=len(set(a) & set(b)) / len(set(a) | set(b)),
                   jacc10=len(set(a[:10]) & set(b[:10])) / len(set(a[:10]) | set(b[:10])), rbo09=rbo(a, b),
                   top1_same=a[0] == b[0],
                   swapped_in=len(set(b) - set(a)), new_cands_in=len(set(b) - POOL[OLD])))
OV = pd.DataFrame(ov)
OV.to_csv(RES / "list_overlap.csv", index=False)
qq = [0.01, 0.05, 0.1, 0.25, 0.5, 0.75]


def dist(x):
    return dict(mean=round(float(x.mean()), 4), **{f"q{int(q * 100):02d}": round(float(x.quantile(q)), 4) for q in qq},
                min=round(float(x.min()), 4))


OUT["overlap"] = dict(films_both=len(OV), only_old=len(set(LISTS[OLD]) - set(LISTS[NEW])),
                      only_new=len(set(LISTS[NEW]) - set(LISTS[OLD])), identical_lists=int(OV.identical.sum()),
                      top1_same=int(OV.top1_same.sum()), own_text_changed=int((~OV.own_text_same).sum()),
                      lists_with_new_candidate=int((OV.new_cands_in > 0).sum()),
                      set50_identical=int((OV.jacc50 == 1).sum()), set10_identical=int((OV.jacc10 == 1).sum()),
                      jacc50=dist(OV.jacc50), jacc10=dist(OV.jacc10), rbo09=dist(OV.rbo09),
                      rbo09_own_text_changed=dist(OV.rbo09[~OV.own_text_same]) if (~OV.own_text_same).any() else None)
OUT["total_s"] = round(time.perf_counter() - t0, 1)
(RES / "summary.json").write_text(json.dumps(OUT, indent=1, default=lambda o: None if o is None else str(o)) + "\n")
print(json.dumps(OUT, indent=1, default=str))
