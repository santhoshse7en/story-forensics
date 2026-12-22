"""S4: BM25 index (tokenizer v1) for the proof-slice corpus, in an intermediate form for 07, plus golden files for 08.

Usage: python s4_bm25.py
Writes data/index/proof-s5000/bm25/:
  index.json       N, avgdl, k1, b, tokenizer version, stopwords, counts, corpus build id, idf formula
  docs.parquet     doc (u32, internal doc id = position), tmdb_id (sorted ascending), doc_length (u16)
  terms.parquet    term (sorted by UTF-8 bytes), df, shard = zlib.crc32(term) % 4096
  postings.parquet term, doc, tf (u8, capped at 255); sorted by term bytes then doc
Writes golden/tokenizer_v1.json (tokenizer cases) and golden/bm25_proof_s5000.json (query -> top-5 with scores).
"""
import json
import zlib

import pandas as pd

from p1s_lib import B, BM25, CORPUS, HERE, INDEX, K1, STOPWORDS, TOKENIZER_VERSION, tokenize

OUT = INDEX / "bm25"
GOLD = HERE / "golden"
OUT.mkdir(parents=True, exist_ok=True); GOLD.mkdir(exist_ok=True)
corp = pd.read_parquet(CORPUS / "corpus.parquet", columns=["id", "overview", "build_id"])
ix = BM25(corp.id.tolist(), corp.overview.tolist())
terms = sorted(ix.post, key=lambda w: w.encode())
docs = pd.DataFrame({"doc": range(ix.N), "tmdb_id": ix.ids, "doc_length": ix.dl}).astype(
    {"doc": "uint32", "tmdb_id": "uint32", "doc_length": "uint16"})
tt = pd.DataFrame({"term": terms, "df": [len(ix.post[w]) for w in terms],
                   "shard": [zlib.crc32(w.encode()) % 4096 for w in terms]}).astype({"df": "uint32", "shard": "uint16"})
P = pd.DataFrame([(w, d, tf) for w in terms for d, tf in ix.post[w]], columns=["term", "doc", "tf"]).astype(
    {"doc": "uint32", "tf": "uint8"})
for name, df in (("docs", docs), ("terms", tt), ("postings", P)):
    df.to_parquet(OUT / f"{name}.parquet", index=False)
meta = {
    "tokenizer": TOKENIZER_VERSION, "N": ix.N, "avgdl": ix.avgdl, "k1": K1, "b": B, "terms": len(terms),
    "postings": len(P), "max_tf": int(P.tf.max()), "max_doc_length": int(docs.doc_length.max()),
    "stopwords": STOPWORDS, "corpus_build_id": corp.build_id.iloc[0], "doc_order": "tmdb_id ascending",
    "idf": "ln(1 + (N - df + 0.5) / (df + 0.5))",
    "score": "sum over distinct query terms in index: idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl))",
    "suggested_shards": 4096, "shard_fn": "zlib.crc32(term utf-8) % shards",
}
(OUT / "index.json").write_text(json.dumps(meta, indent=1) + "\n")

# ---------------- golden: tokenizer ----------------
cases = [
    ("ascii", "The man's DOG ran to Paris!"),
    ("punctuation", "Love, lies & murder: a (very) dark tale... of revenge?"),
    ("digits", "In 1999, agent 007 meets R2-D2 and a 3D T-800 on route 66; 10000 BC."),
    ("apostrophes", "Don't stop: it's the killer's mother's house. O'Brien won't go."),
    ("curly_apostrophe", "The detective’s wife can’t sleep."),
    ("hyphens", "A well-known ex-cop and a twenty-one-year-old hitch-hiker."),
    ("stopwords_only", "The and for with his her their its this that from into who"),
    ("short_tokens", "An ox is at my AI lab on TV in LA by 2 am"),
    ("accented_nfc", "Café owner Renée meets José in São Paulo; naïve führer"),
    ("accented_nfd", "Café owner Renée meets José"),
    ("hindi", "एक आदमी अपनी याददाश्त खो देता है Ghajini 2008"),
    ("tamil", "ஒரு மனிதன் நினைவை இழக்கிறான் revenge"),
    ("cjk_mixed", "東京 story of a samuraiサムライ in Tokyo"),
    ("unicode_case", "ÉCOLE KELVIN K and İSTANBUL Straße"),
    ("whitespace_tabs", "\tcrime\n\nboss dies tonight  "),
    ("repeats", "Shark shark SHARK attack; the shark."),
    ("underscore_emoji", "snake_case_name \U0001F988 jaws_2"),
    ("empty", ""),
]
tok_gold = {"tokenizer": TOKENIZER_VERSION, "stopwords": STOPWORDS,
            "rules": tokenize.__doc__.strip().splitlines(),
            "cases": [{"name": n, "input": s, "expected": tokenize(s)} for n, s in cases]}
(GOLD / "tokenizer_v1.json").write_text(json.dumps(tok_gold, indent=1, ensure_ascii=False) + "\n")

# ---------------- golden: BM25 queries on this sample ----------------
queries = [
    "a great white shark terrorises a small beach town",
    "a man with short-term memory loss hunts the killer of his wife",
    "a hitman protects a young girl",
    "time loop: he wakes up on the same day again and again",
    "zombies overrun the city after a virus outbreak",
    "two brothers separated at birth",
    "a ghost haunts the family in their new house",
    "Mafia don's son takes over the family crime business",
    "एक आदमी अपनी याददाश्त खो देता है",
    "the and of a",
]
gq = []
for q in queries:
    top = ix.top(q, 6)
    tie = len(top) == 6 and abs(top[4][1] - top[5][1]) < 1e-9
    gq.append({"query": q, "tokens": tokenize(q), "top5": [{"tmdb_id": i, "score": round(s, 6)} for i, s in top[:5]],
               "score_6th": round(top[5][1], 6) if len(top) == 6 else None, "tie_at_5": tie,
               "n_scored": int((ix.scores(q) > 0).sum())})
bm_gold = {"index": "data/index/proof-s5000/bm25/ (built by s4_bm25.py)", "corpus_build_id": meta["corpus_build_id"],
           "N": ix.N, "avgdl": ix.avgdl, "k1": K1, "b": B, "idf": meta["idf"], "score": meta["score"],
           "order": "score desc, then tmdb_id asc; only docs with score > 0", "score_tolerance": 1e-6,
           "queries": gq}
(GOLD / "bm25_proof_s5000.json").write_text(json.dumps(bm_gold, indent=1, ensure_ascii=False) + "\n")
print(json.dumps({k: meta[k] for k in ("N", "avgdl", "terms", "postings", "max_tf", "max_doc_length")}))
for g in gq: print(g["n_scored"], g["tie_at_5"], [t["tmdb_id"] for t in g["top5"]], g["query"][:50])
