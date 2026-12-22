"""Ranks for agent 01's influence cases (I1-I3) and hard negatives (N1-N10) from docs/research/cinema/P1_EVAL_PAIRS.md.

The films are appended (in memory only) to the P1 candidate set; only the appended films are embedded. Same methods
as evaluate.py: bm25, minilm, mpnet, qwen3 (bf16, symmetric), qwen3_inst, rrf_bm25+qwen3_inst. Both directions.
Usage: HF_HUB_OFFLINE=1 python extra_pairs.py. Writes results/extra_pairs.csv.
"""
import sqlite3

import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer

from common import DATA, MODELS, QWEN_TASK, RES, rank_of, src
from fts_query import query as fts_query

PAIRS = [("I1", 238, 29971), ("I2", 238, 20968), ("I3", 77, 69636), ("N1", 13939, 98), ("N2", 2501, 861),
         ("N3", 278, 10734), ("N4", 9772, 225574), ("N5", 597, 551), ("N6", 1366, 14163), ("N7", 984, 70590),
         ("N8", 578, 9360), ("N9", 10330, 372058), ("N10", 138843, 107937)]
cand = pd.read_parquet(DATA / "candidates.parquet")
need = sorted({x for _, a, b in PAIRS for x in (a, b)} - set(cand.tmdb_id))
extra = pd.read_sql_query(f"SELECT tmdb_id, overview FROM movies WHERE tmdb_id IN ({','.join(map(str, need))})", src())
assert len(extra) == len(need), "missing films"
ids = np.concatenate([cand.tmdb_id.to_numpy(), extra.tmdb_id.to_numpy()])
pos = {int(t): i for i, t in enumerate(ids)}
ov = dict(zip(cand.tmdb_id, cand.overview)) | dict(zip(extra.tmdb_id, extra.overview))
fts = sqlite3.connect(":memory:")
fts.execute("CREATE VIRTUAL TABLE f USING fts5(overview, tokenize='porter unicode61 remove_diacritics 2')")
fts.executemany("INSERT INTO f(rowid, overview) VALUES (?, ?)", ov.items())
D, Q = {}, {}
for m in ("minilm", "mpnet", "qwen3"):
    model = SentenceTransformer(MODELS[m][0], device="mps", revision=MODELS[m][1])
    if m == "qwen3": model.max_seq_length = 512
    D[m] = np.vstack([np.load(DATA / f"emb_{m}.npy"),
                      model.encode(extra.overview.tolist(), normalize_embeddings=True)])
    D[m] /= np.linalg.norm(D[m], axis=1, keepdims=True)
    if m == "qwen3":
        qi = sorted({x for _, a, b in PAIRS for x in (a, b)})
        Q = dict(zip(qi, model.encode([ov[x] for x in qi], prompt=f"Instruct: {QWEN_TASK}\nQuery:", normalize_embeddings=True)))
        Q = {k: v / np.linalg.norm(v) for k, v in Q.items()}
    del model


def dense(v, q):
    s = D["qwen3"] @ Q[q] if v == "qwen3_inst" else D[v] @ D[v][pos[q]]
    s[pos[q]] = -np.inf
    return s


rows = []
for lab, a, b in PAIRS:
    for d, (q, t) in (("fwd", (a, b)), ("rev", (b, a))):
        bl = [r for (r,) in fts.execute("SELECT rowid FROM f WHERE f MATCH ? ORDER BY bm25(f) LIMIT 1001", (fts_query(ov[q]),)) if r != q][:1000]
        r = dict(id=lab, dir=d, query=q, target=t, bm25=rank_of(bl, t))
        for v in ("minilm", "mpnet", "qwen3", "qwen3_inst"):
            s = dense(v, q); r[v] = int((s > s[pos[t]]).sum()) + 1
            if v == "qwen3_inst":
                top = np.argpartition(-s, 1000)[:1000]; dl = [int(x) for x in ids[top[np.argsort(-s[top])]]]
                sc = {}
                for lst in (dl, bl):
                    for i, x in enumerate(lst): sc[x] = sc.get(x, 0) + 1 / (61 + i)
                r["rrf_bm25+qwen3_inst"] = rank_of([x for x, _ in sorted(sc.items(), key=lambda z: -z[1])], t)
        rows.append(r)
df = pd.DataFrame(rows)
df.to_csv(RES / "extra_pairs.csv", index=False)
print(f"candidate set for this run: {len(ids):,} films ({len(need)} appended)")
print(df.to_string(index=False))
