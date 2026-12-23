"""Self-test for the S3-S5 code and outputs. Run after s3/s4/s5: [SF_SLICE=proof-s50000] python selftest.py
SF_NB_FILE=neighbours_blocked.parquet checks the s5_blocked.py output instead of neighbours.parquet."""
import json
import math
import os

import numpy as np
import pandas as pd

from p1s_lib import (CACHE_EMBED, EMBED_CFG, EMBED_CFG_INST, GOLDEN_BM25, HERE, INDEX, NB_K, SLICE, fp, fuse_bidir,
                     load_corpus, md5,
                     rank_matrix, tokenize)

# ---- unit: tokenizer ----
assert tokenize("The man's DOG ran to 1999 Paris!") == ["man", "dog", "ran", "1999", "paris"]
assert tokenize("Café") == tokenize("Café") == ["caf"]          # NFC first
assert tokenize("Kelvin") == ["kelvin"]                              # NFC maps the Kelvin sign to K
assert tokenize("हिंदी ab abc") == ["abc"]
G = json.loads((HERE / "golden" / "tokenizer_v1.json").read_text())
for c in G["cases"]: assert tokenize(c["input"]) == c["expected"], c["name"]

# ---- unit: fusion on a toy case (3 films) ----
ids = np.array([10, 20, 30])
Rb = np.array([[np.inf, 1, 2], [1, np.inf, np.inf], [2, 1, np.inf]])
Rd = np.array([[np.inf, 2, 1], [2, np.inf, 1], [1, 2, np.inf]])
rows = fuse_bidir(Rb, Rd, ids, k=2)
F01 = 2 * (1 / 61 + 1 / 62) + 0  # s(0->1) = 1/61 + 1/62; s(1->0) = 1/61 + 1/62
assert math.isclose([r for r in rows if r[0] == 0 and r[2] == 1][0][3], F01)
assert all(r[0] != r[2] for r in rows) and [r[1] for r in rows if r[0] == 0] == [1, 2]
R = rank_matrix(np.array([[-np.inf, 1.0, 1.0], [0.5, -np.inf, -np.inf], [0.1, 0.2, -np.inf]]), ids, depth=2)
assert R[0].tolist() == [np.inf, 1, 2] and R[1].tolist() == [1, np.inf, np.inf]  # tie broken by tmdb_id

# ---- S3 cache ----
corp = load_corpus(["id", "overview", "text_md5"], "pool")
lex = load_corpus(["id", "overview"], "lexical")
# instruction-side vectors exist for proof-s5000 only (comparison; not needed by S5)
for cfg in (EMBED_CFG, EMBED_CFG_INST) if SLICE == "proof-s5000" else (EMBED_CFG,):
    D = CACHE_EMBED / fp(cfg)[:12]
    meta = json.loads((D / "meta.json").read_text()); assert meta["embed_fp"] == fp(cfg)
    have = set(zip(np.load(D / "tmdb_ids.npy").tolist(), np.load(D / "text_md5.npy").tolist()))
    assert set(zip(corp.id.tolist(), corp.text_md5.tolist())) <= have
    V = np.concatenate([np.load(c) for c in sorted(D.glob("vec_*.npy"))])
    assert V.shape == (len(have), 1024) and abs(np.linalg.norm(V, axis=1) - 1).max() < 1e-3
assert all(md5(t) == m for t, m in zip(corp.overview, corp.text_md5))

# ---- S4: intermediate files alone reproduce the golden BM25 results ----
for sub, want in (("bm25_pool", corp), ("bm25", lex)) if SLICE != "proof-s5000" else (("bm25", lex),):
    Bp = INDEX / sub; ixp = json.loads((Bp / "index.json").read_text()); dp = pd.read_parquet(Bp / "docs.parquet")
    assert dp.tmdb_id.tolist() == sorted(want.id.tolist()) and ixp["N"] == len(want), sub
    assert pd.read_parquet(Bp / "terms.parquet").df.sum() == ixp["postings"], sub
B = INDEX / "bm25"
ix = json.loads((B / "index.json").read_text())
docs = pd.read_parquet(B / "docs.parquet"); terms = pd.read_parquet(B / "terms.parquet")
post = pd.read_parquet(B / "postings.parquet")
assert docs.tmdb_id.is_monotonic_increasing and len(docs) == ix["N"] == len(lex)
assert math.isclose(docs.doc_length.astype(int).mean(), ix["avgdl"])
assert terms.term.tolist() == sorted(terms.term, key=str.encode) and len(post) == terms.df.sum() == ix["postings"]
assert (post.groupby("term").size().reindex(terms.term).to_numpy() == terms.df.to_numpy()).all()
dl = docs.doc_length.to_numpy(float); N, avgdl, k1, b = ix["N"], ix["avgdl"], ix["k1"], ix["b"]
byterm = {t: g for t, g in post.groupby("term")}
gold = json.loads(GOLDEN_BM25.read_text())
for q in gold["queries"]:
    sc = np.zeros(N)
    for w in sorted(set(tokenize(q["query"]))):
        if w not in byterm: continue
        g = byterm[w]; df = len(g); d = g.doc.to_numpy(); tf = g.tf.to_numpy(float)
        sc[d] += math.log(1 + (N - df + 0.5) / (df + 0.5)) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl[d] / avgdl))
    nz = np.nonzero(sc > 0)[0]
    o = nz[np.lexsort((docs.tmdb_id.to_numpy()[nz], -sc[nz]))][:5]
    assert [int(docs.tmdb_id[i]) for i in o] == [t["tmdb_id"] for t in q["top5"]], q["query"]
    assert all(abs(sc[i] - t["score"]) < 1e-6 for i, t in zip(o, q["top5"]))
    assert not q["tie_at_5"]

# ---- S5 neighbours ----
nb = pd.read_parquet(INDEX / os.environ.get("SF_NB_FILE", "neighbours.parquet"))
assert len(nb) == len(corp) * NB_K and (nb.tmdb_id != nb.neighbour_id).all()
assert set(nb.tmdb_id) == set(corp.id) and set(nb.neighbour_id) <= set(corp.id)
g = nb.groupby("tmdb_id")
assert (g["rank"].apply(lambda r: r.tolist() == list(range(1, NB_K + 1)))).all()
assert (nb[nb["rank"] == 1].score_u8 == 255).all() and (nb.src & 8 == 0).all()
assert (g.score.apply(lambda s: (np.diff(s.to_numpy()) <= 1e-12).all())).all()
assert not nb.duplicated(["tmdb_id", "neighbour_id"]).any()
# fused score is symmetric: where both directions are listed, the scores agree
m = nb.merge(nb, left_on=["tmdb_id", "neighbour_id"], right_on=["neighbour_id", "tmdb_id"])
assert np.allclose(m.score_x, m.score_y)
print(f"p1s selftest ok ({SLICE}):", len(corp), "pool films,", len(lex), "BM25 docs,", len(G["cases"]), "tokenizer cases,", len(gold["queries"]),
      "BM25 queries,", len(nb), "neighbour rows")
