"""Cross-language test: Hindi / Tamil (author-made) queries against the English candidate overviews.

Usage: HF_HUB_OFFLINE=1 python crosslang.py. Reports the rank of the target film and of the best "family" member
(target or any pilot partner of it, e.g. its remakes) for BM25, minilm, mpnet, qwen3 (no instruction) and qwen3_inst.
Writes results/crosslang.csv.
"""
import sqlite3

import numpy as np
import pandas as pd
from sentence_transformers import SentenceTransformer

from common import DATA, MODELS, POSITIVES, QWEN_TASK, RES, rank_of
from crosslang_queries import QUERIES
from fts_query import query as fts_query

cand = pd.read_parquet(DATA / "candidates.parquet")
ids = cand.tmdb_id.to_numpy()
fam = {}
for a, b, _ in POSITIVES:
    fam.setdefault(a, {a}).add(b); fam.setdefault(b, {b}).add(a)
texts = [q[3] for q in QUERIES]
fts = sqlite3.connect(":memory:")
fts.execute("CREATE VIRTUAL TABLE f USING fts5(overview, tokenize='porter unicode61 remove_diacritics 2')")
fts.executemany("INSERT INTO f(rowid, overview) VALUES (?, ?)", zip(cand.tmdb_id.tolist(), cand.overview.tolist()))
rows = [dict(target=t, lang=l, kind=k) for t, l, k, _ in QUERIES]
for i, txt in enumerate(texts):
    q = fts_query(txt)
    lst = [r for (r,) in fts.execute("SELECT rowid FROM f WHERE f MATCH ? ORDER BY bm25(f) LIMIT 1000", (q,))] if q else []
    t = QUERIES[i][0]
    rows[i]["bm25"] = rank_of(lst, t)
    rows[i]["bm25_fam"] = min([r for r in (rank_of(lst, x) for x in fam.get(t, {t})) if r], default=None)
for m, pr in (("minilm", None), ("mpnet", None), ("qwen3", None), ("qwen3_inst", f"Instruct: {QWEN_TASK}\nQuery:")):
    hf, rev = MODELS["qwen3" if m.startswith("qwen3") else m]
    model = SentenceTransformer(hf, device="mps", revision=rev)
    Q = model.encode(texts, prompt=pr, normalize_embeddings=True, convert_to_numpy=True) if pr else \
        model.encode(texts, normalize_embeddings=True, convert_to_numpy=True)
    D = np.load(DATA / f"emb_{'qwen3' if m.startswith('qwen3') else m}.npy")
    Q = Q / np.linalg.norm(Q, axis=1, keepdims=True)
    S = Q @ D.T
    for i, (t, l, k, _) in enumerate(QUERIES):
        s = S[i]
        rk = lambda x: int((s > s[np.flatnonzero(ids == x)[0]]).sum()) + 1
        rows[i][m] = rk(t)
        rows[i][f"{m}_fam"] = min(rk(x) for x in fam.get(t, {t}))
    del model
df = pd.DataFrame(rows)
df.insert(1, "title", df.target.map(dict(zip(cand.tmdb_id, cand.title))))
df.to_csv(RES / "crosslang.csv", index=False)
pd.set_option("display.width", 250)
print(df.to_string(index=False))
for g, sub in df.groupby(["lang", "kind"]):
    print(g, {m: f"R@10 {(sub[m] <= 10).mean():.2f} median {sub[m].median():.0f}" for m in ("minilm", "mpnet", "qwen3", "qwen3_inst")})
