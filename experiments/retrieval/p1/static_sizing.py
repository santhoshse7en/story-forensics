"""Measure static-hosting asset sizes on the P1 candidate set (20,059 films) and the pilot effect of each option.

1. Precomputed top-k neighbour lists (k = 20/50/100): raw binary (uint32 id + uint8 score), gzip, JSON+gzip.
2. Browser BM25 inverted index (term-partitioned shards): size, growth on 5k/10k/20k subsets, shards touched and
   bytes fetched per query for the 54 pilot queries, and pilot ranks with df pruning / query-term caps.
3. Dense vectors: bytes per film by dim x dtype; IVF (k-means) partitions: pilot target found vs nprobe, ANN recall@10
   against exhaustive search, bytes fetched per query.
4. Per-film display metadata (title, year, lang) size.
Writes results/static_sizing.json. Small artefacts only; nothing written outside data/p1 and results/.
"""
import gzip
import json
import math
import re
import time
import zlib
from collections import Counter, defaultdict

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans

from common import DATA, NEGATIVES, POSITIVES, RES, mrr, rank_of, recall_at
from fts_query import STOP

POOL_N = 287278  # measured pool size (build_candidates.py)
cand = pd.read_parquet(DATA / "candidates.parquet")
ids = cand.tmdb_id.to_numpy()
N = len(ids)
pos = {int(t): i for i, t in enumerate(ids)}
out = {"N_sample": N, "POOL_N": POOL_N}
gz = lambda b: len(gzip.compress(b, 9))


# ---------------- 1. neighbour lists ----------------
E = np.load(DATA / "emb_qwen3.npy")
S = E @ E.T
np.fill_diagonal(S, -np.inf)
nb = {}
for k in (20, 50, 100):
    top = np.argpartition(-S, k, axis=1)[:, :k]
    order = np.take_along_axis(S, top, 1).argsort(1)[:, ::-1]
    top = np.take_along_axis(top, order, 1)
    sc = np.take_along_axis(S, top, 1)
    nid = ids[top].astype(np.uint32)
    q8 = np.clip(np.round(sc * 255), 0, 255).astype(np.uint8)  # cosine in [0,1] -> 1 byte
    raw, gzt, js = 0, 0, 0
    for s0 in range(0, N, 1000):  # shards of 1000 query films
        blob = nid[s0:s0 + 1000].tobytes() + q8[s0:s0 + 1000].tobytes()
        raw += len(blob); gzt += gz(blob)
        js += gz(json.dumps({int(ids[i]): [[int(a), round(float(b), 3)] for a, b in zip(nid[i], sc[i])]
                             for i in range(s0, min(N, s0 + 1000))}).encode())
    nb[k] = dict(raw_B_per_film=raw / N, gzip_B_per_film=round(gzt / N, 1), json_gzip_B_per_film=round(js / N, 1),
                 pool_raw_MB=round(raw / N * POOL_N / 1e6, 1), pool_gzip_MB=round(gzt / N * POOL_N / 1e6, 1),
                 pool_json_gzip_MB=round(js / N * POOL_N / 1e6, 1), shard_1000_films_gzip_KB=round(gzt / math.ceil(N / 1000) / 1e3, 1))
out["neighbours"] = nb
del S

# ---------------- 2. browser BM25 ----------------
TOK = re.compile(r"[a-z0-9]+")


def toks(t):
    return [w for w in TOK.findall(t.lower()) if len(w) >= 3 and w not in STOP]


docs = [toks(t) for t in cand.overview]


def varint(n):
    b = bytearray()
    while True:
        x = n & 0x7F; n >>= 7
        if n: b.append(x | 0x80)
        else: b.append(x); return bytes(b)


def build(doc_idx):
    post = defaultdict(list)
    for i in doc_idx:
        for w, c in Counter(docs[i]).items(): post[w].append((i, min(c, 255)))
    return post


def encode_term(w, pl):
    b = bytearray(w.encode() + b"\0" + varint(len(pl)))
    prev = 0
    for i, c in pl: b += varint(i - prev) + bytes([c]); prev = i
    return bytes(b)


growth = {}
for n in (5000, 10000, N):
    sub = range(n)
    p = build(sub)
    tot = sum(len(encode_term(w, pl)) for w, pl in p.items())
    growth[n] = dict(terms=len(p), postings=sum(len(v) for v in p.values()), postings_bytes=tot,
                     B_per_doc=round(tot / n, 1), hapax=sum(1 for v in p.values() if len(v) == 1))
out["bm25_growth"] = growth
post = build(range(N))
enc = {w: encode_term(w, pl) for w, pl in post.items()}
dl = np.array([len(d) for d in docs]); avgdl = dl.mean()
df = {w: len(pl) for w, pl in post.items()}
side_B = N * (4 + 2)  # tmdb_id uint32 + doc length uint16 per doc


def shard_of(w, S_):
    return zlib.crc32(w.encode()) % S_


queries = []
for a, b, _ in POSITIVES:
    queries += [(a, b), (b, a)]
shard_res = {}
for S_ in (64, 256, 1024, 4096):
    sizes = np.zeros(S_)
    gsz = np.zeros(S_)
    by = defaultdict(list)
    for w, e in enc.items(): by[shard_of(w, S_)].append(e)
    for s, lst in by.items():
        blob = b"".join(lst); sizes[s] = len(blob); gsz[s] = gz(blob)
    fetched, touched = [], []
    for q, _ in queries:
        ts = {shard_of(w, S_) for w in set(toks(cand.overview[pos[q]])) if w in df}
        touched.append(len(ts)); fetched.append(gsz[list(ts)].sum())
    shard_res[S_] = dict(total_raw_MB=round(sizes.sum() / 1e6, 2), total_gzip_MB=round(gsz.sum() / 1e6, 2),
                         shard_gzip_KB_median=round(float(np.median(gsz)) / 1e3, 1),
                         shards_touched_median=int(np.median(touched)),
                         fetched_gzip_KB_median=round(float(np.median(fetched)) / 1e3, 1),
                         fetched_gzip_KB_p90=round(float(np.percentile(fetched, 90)) / 1e3, 1))
out["bm25_shards_20k"] = shard_res
q_terms = [len(set(toks(cand.overview[pos[q]]))) for q, _ in queries]
term_only = [sum(gz(enc[w]) for w in set(toks(cand.overview[pos[q]])) if w in enc) for q, _ in queries]
out["bm25_query_terms_median"] = int(np.median(q_terms))
out["bm25_query_postings_gzip_KB_median_lower_bound"] = round(float(np.median(term_only)) / 1e3, 1)
out["bm25_side_arrays_KB"] = round(side_B / 1e3, 1)


def bm25_rank(q, t, max_df_frac=1.0, cap_terms=None, k1=1.2, b=0.75):
    qt = [w for w in set(toks(cand.overview[pos[q]])) if w in df and df[w] <= max_df_frac * N]
    if cap_terms: qt = sorted(qt, key=lambda w: df[w])[:cap_terms]  # keep rarest (highest idf) terms
    sc = np.zeros(N)
    for w in qt:
        idf = math.log(1 + (N - df[w] + 0.5) / (df[w] + 0.5))
        ii = np.array([i for i, _ in post[w]]); tf = np.array([c for _, c in post[w]], float)
        sc[ii] += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl[ii] / avgdl))
    sc[pos[q]] = -1
    if sc[pos[t]] <= 0: return None, qt
    return int((sc > sc[pos[t]]).sum()) + 1, qt


variants = {"full": {}, "df<=5%": dict(max_df_frac=0.05), "df<=1%": dict(max_df_frac=0.01),
            "rarest12": dict(cap_terms=12), "rarest8": dict(cap_terms=8)}
bm = {}
S_ref = 1024
by = defaultdict(int)
for w, e in enc.items(): by[shard_of(w, S_ref)] += gz(e)
for name, kw in variants.items():
    ranks, fetched, nterms = [], [], []
    for q, t in queries:
        r, qt = bm25_rank(q, t, **kw)
        ranks.append(r); nterms.append(len(qt)); fetched.append(sum(by[s] for s in {shard_of(w, S_ref) for w in qt}))
    fwd, rev = ranks[0::2], ranks[1::2]
    either = [min([x for x in p if x], default=None) for p in zip(fwd, rev)]
    pruned_bytes = sum(gz(e) for w, e in enc.items() if ("max_df_frac" not in kw or df[w] <= kw["max_df_frac"] * N))
    bm[name] = dict(R10_fwd=round(recall_at(fwd, 10), 3), R10_rev=round(recall_at(rev, 10), 3),
                    R10_either=round(recall_at(either, 10), 3), R50_either=round(recall_at(either, 50), 3),
                    MRR_either=round(mrr(either), 3), terms_median=int(np.median(nterms)),
                    fetched_gzip_KB_median_S1024=round(float(np.median(fetched)) / 1e3, 1),
                    index_postings_gzip_MB=round(pruned_bytes / 1e6, 2))
out["bm25_variants_pilot"] = bm

# ---------------- 3. dense ----------------
dense = {}
for d in (1024, 512, 256, 128):
    dense[d] = {"fp32": d * 4, "fp16": d * 2, "int8": d, "binary": d // 8}
out["dense_B_per_film"] = dense
out["dense_pool_MB"] = {d: {k: round(v * POOL_N / 1e6, 1) for k, v in x.items()} for d, x in dense.items()}
Q = dict(zip(np.load(DATA / "qemb_qwen3_ids.npy").tolist(), np.load(DATA / "qemb_qwen3.npy")))
rng = np.random.default_rng(0)
rand_q = rng.choice(N, 300, replace=False)
ivf = {}
for d in (256, 1024):
    D = E[:, :d] / np.linalg.norm(E[:, :d], axis=1, keepdims=True)
    for nlist in (64, 256):
        t0 = time.time()
        km = KMeans(nlist, n_init=1, max_iter=25, random_state=0).fit(D)
        C = km.cluster_centers_ / np.linalg.norm(km.cluster_centers_, axis=1, keepdims=True)
        lab = km.labels_
        psize = np.bincount(lab, minlength=nlist)
        res = {"build_s": round(time.time() - t0, 1), "partition_size_min_med_max": [int(psize.min()), int(np.median(psize)), int(psize.max())]}
        for npb in (1, 4, 8, 16, 32):
            if npb > nlist: continue
            found, rec = 0, []
            for a, b, _ in POSITIVES:
                for q, t in ((a, b), (b, a)):
                    qv = Q[q][:d] / np.linalg.norm(Q[q][:d])
                    probe = np.argsort(-(C @ qv))[:npb]
                    found += lab[pos[t]] in probe
            for i in rand_q:
                qv = D[i]; s = D @ qv; s[i] = -9
                ex = set(np.argpartition(-s, 10)[:10].tolist())
                probe = np.argsort(-(C @ qv))[:npb]
                mask = np.isin(lab, probe); s2 = np.where(mask, s, -9)
                ap = set(np.argpartition(-s2, 10)[:10].tolist())
                rec.append(len(ex & ap) / 10)
            res[f"nprobe{npb}"] = dict(pilot_target_in_probed=f"{found}/54", ann_recall10=round(float(np.mean(rec)), 3),
                                       frac_scanned=round(npb / nlist, 4))
        ivf[f"d{d}_nlist{nlist}"] = res
out["ivf"] = ivf

# ---------------- 4. display metadata ----------------
meta = [{"i": int(r.tmdb_id), "t": r.title, "y": r.year, "l": r.lang} for r in cand.itertuples()]
mb = json.dumps(meta, ensure_ascii=False, separators=(",", ":")).encode()
ovb = json.dumps(dict(zip(cand.tmdb_id.astype(str), cand.overview)), ensure_ascii=False).encode()
out["metadata"] = dict(title_year_lang_json_gzip_B_per_film=round(gz(mb) / N, 1),
                       pool_MB=round(gz(mb) / N * POOL_N / 1e6, 1),
                       overview_json_gzip_B_per_film=round(gz(ovb) / N, 1),
                       overview_pool_MB=round(gz(ovb) / N * POOL_N / 1e6, 1))
(RES / "static_sizing.json").write_text(json.dumps(out, indent=1, default=str))
print(json.dumps(out, indent=1, default=str))
