# P1 search architecture for static hosting (agent 03, nlp-retrieval)

Date: 2026-12-22. This answers ADR 0002's "query-side model cost" question and gives a measured asset budget for
search. Model quality numbers come from `P1_MODEL_EVALUATION.md` (pilot, n = 27, not a benchmark). Scripts:
`experiments/retrieval/p1/static_sizing.py`, `bm25_fullpool_sizing.py`, `query_latency.py`. Outputs:
`results/static_sizing.json`, `results/bm25_fullpool.json`, `results/query_latency.json`, `results/onnx_listing.txt`.

Planning size: the narrative pool, **N = 287,278** films (Measured, ADR 0002 filters incl. `video = 0`). Per-film
sizes were measured on the 20,059-film candidate set and multiplied by N (**Estimate**, linear). The exception is the
BM25 index, which was **Measured on the full pool**: lexical indexing needs no model.

## 0. Hosting constraints

| Constraint | Value | Label |
|---|---|---|
| Published site size | ≤ 1 GB | Sourced: GitHub Docs "GitHub Pages limits", fetched 2026-12-22 via `docs.github.com/api/article/body` |
| Bandwidth | soft 100 GB / month; rate limits may return HTTP 429 | Sourced: same page |
| Deploy time | times out after 10 minutes | Sourced: same page |
| Per-file size in the repo | warning above 50 MiB, **blocked above 100 MiB** | Sourced: GitHub Docs "About large files on GitHub", fetched 2026-12-22 |
| Compression and caching | `pages.github.com` serves HTML with `content-encoding: gzip`, `cache-control: max-age=600` | Measured (`curl -sI -H 'Accept-Encoding: gzip' https://pages.github.com/`) |
| Is `application/octet-stream` gzipped by Pages? | Not checked | Unverified. Design assumes no: store binary shards pre-gzipped (`.bin.gz`) and inflate in the browser with `DecompressionStream('gzip')` |

## 1. "Find films like film X": precomputed neighbour lists (no model in the browser)

The offline factory computes, for every pool film, a fused list: RRF of BM25 and symmetric Qwen3 cosine, merged
over both directions (X→Y and Y→X ranks). The browser only fetches it. Layout: one file per block of tmdb_ids, records
of `uint32 tmdb_id` + `uint8 score` per neighbour, gzip.

| k | Raw B/film | gzip B/film | JSON+gzip B/film | Pool raw | **Pool gzip** | Shard of 1,000 films (gzip) |
|---|---|---|---|---|---|---|
| 20 | 100 | 66.1 | 109.6 | 28.7 MB | **19.0 MB** | 63 KB |
| 50 | 250 | 154.7 | 264.4 | 71.8 MB | **44.4 MB** | 148 KB |
| 100 | 500 | 299.4 | 520.1 | 143.6 MB | **86.0 MB** | 286 KB |

Measured per film on 20,059 lists built from Qwen3 vectors; pool totals are Estimates (× 287,278). The binary format
is 40% smaller than JSON. Smaller shards (250 films ≈ 37 KB at k = 50) cut the bytes per film page; that figure is an
Estimate scaled from the 1,000-film shards.

Recommendation: **k = 50** (44 MB). k = 20 is too short for investigation: in the best hybrid, 4 (fwd) and 3 (rev) of the
27 pilot partners rank 11-50, and over the full pool ranks will be larger (Estimate). k = 100 doubles the size and only adds pairs that the evidence stage would mostly reject.
Showing a list needs titles: `title + year + lang` for the whole pool is **5.2 MB** gzip JSON (18.2 B/film, Measured
on the sample). Overviews, if the licence review allows publishing them, are **44.8 MB** gzip (156 B/film).

## 2. Free-text synopsis search: browser BM25 with term-partitioned shards

Index format, which a browser can parse:
- `docs.bin`: per film, `uint32 tmdb_id` + `uint16 doc length`. 1.72 MB raw for the pool.
- `bm25/<shard>.bin.gz`: shard = `crc32(term) mod S`. Each shard holds its terms: `term\0`, varint df, then per
  posting a varint doc-gap and a 1-byte tf.
- Tokenizer (JS and Python must match): lowercase ASCII `[a-z0-9]+`, length ≥ 3, the P0 stopword list, no stemming.
  (`static_sizing_lib.py`, self-tested.)

Full pool, **Measured** (`bm25_fullpool_sizing.py`, 10.7 s, 1.0 GB peak memory): 287,278 docs, 238,349 terms,
9,219,020 postings, 25.5 MB of postings raw. Median df is 1; the largest is "life" with 47,812.

| Shards S | Total gzip | Median / max shard | Bytes fetched per query, median (p90) |
|---|---|---|---|
| 1,024 | 17.5 MB | 15.2 / 96 KB | 6 terms 124 KB (174) · 12 terms 261 KB (353) · whole overview, ~20 terms 493 KB (814) |
| **4,096** | **17.9 MB** | 3.2 / 41.8 KB | 6 terms **55 KB** (99) · 12 terms **118 KB** (173) · ~20 terms **218 KB** (350) |
| 16,384 | 18.6 MB | 0.6 / 38.7 KB | 6 terms 37 KB (67) · 12 terms 77 KB (123) · ~20 terms 152 KB (237) |

Requests per query equal the number of distinct query terms (6 / 12 / 20 median). Queries are the pilot films'
own overviews; "6 terms" and "12 terms" take the first content words, to mimic a typed query.

Pilot quality of this browser BM25 (20k set, Measured, `static_sizing.py`): either-direction R@10 0.593. SQLite
FTS5 with Porter stemming scored 0.556 on the same set, so dropping the stemmer costs nothing visible. Pruning hurts:
dropping terms with df > 5% gives R@10 0.481, and keeping only the 12 rarest query terms gives 0.556 (8 rarest:
0.444). **Keep full postings.** Cap only very long pasted texts, at about 20-30 rarest terms.

Recommendation: **S = 4,096** (17.9 MB, 4,096 files). Bytes per query are about 2.5× lower than S = 1,024, and
the file count is still manageable. With 288 neighbour shards and a few other files, the site has about 4,400 data files. Whether that
deploys within the 10-minute limit is **Unverified**.
Limit: BM25 only matches English. A Hindi or Tamil query finds nothing (Measured, section 4 of the model
evaluation). The UI must say so rather than show empty results as "no similar film".

## 3. Browser-side dense search

### 3.1 Document vectors

| Layout (Qwen3) | Pool size | Pilot either-R@10 (fp32 = 0.778) | Label |
|---|---|---|---|
| binary, d1024, float query (asym) | **36.8 MB** | 0.741 | Measured quality; size arithmetic |
| int8, d256 | 73.5 MB | 0.704 (0.778 fused with BM25) | Measured |
| int8, d512 | 147 MB | 0.778 (fp32 d512) | Measured (int8 at d1024 was lossless) |
| int8, d1024 | 294 MB | 0.778 | Measured |
| fp16, d1024 | 588 MB | – | too large |

Vectors are close to random bytes, so gzip will barely shrink them (Estimate, not measured).

### 3.2 IVF partitioning (Measured on 20k, `static_sizing.py`; k-means, sklearn)

| Index | nprobe / nlist (fraction scanned) | Pilot partners still reachable | ANN recall@10 vs exhaustive (300 random queries) |
|---|---|---|---|
| d256, nlist 64 | 4/64 (6%) | 41/54 | 0.736 |
| " | 8/64 (12.5%) | 47/54 | 0.870 |
| " | 16/64 (25%) | 50/54 | 0.951 |
| d1024, nlist 64 | 8/64 (12.5%) | 47/54 | 0.852 |
| d256, nlist 256 | 16/256 (6%) | 43/54 | 0.838 |
| d256, nlist 256 | 32/256 (12.5%) | 47/54 | 0.926 |

Remake partners are often not in the query's nearest cluster. Keeping most of them needs 12-25% of the vectors
scanned, which saves only 4-8× in bytes. Binary d1024 at 12.5% is about 4.6 MB fetched per query, against 36.8 MB
once and then cached. **Recommendation: no IVF at ≤ 300k films.** On opt-in, download the 36.8 MB binary set once,
cache it in IndexedDB, and scan it exhaustively in a Web Worker. Native numpy needs 204 ms for this scan over
287,278 × 1024 bits (Measured, `query_latency.py`); JS speed is Unverified.

### 3.3 The query-embedding problem

A typed query must be embedded by the **same model** that produced the document vectors.

| Browser model (HF repo, revision) | ONNX file sizes (HF API listing, Sourced; weights not downloaded) | Languages | Pilot quality |
|---|---|---|---|
| onnx-community/Qwen3-Embedding-0.6B-ONNX (`c25a394d`) | fp32 2,401 MB (307 + 2,093 data) · fp16 1,200 MB · int8 / uint8 / quantized 614 MB · bnb4 887 MB · q4 914 MB · **q4f16 567 MB** · tokenizer.json 11.4 MB | 100+ | best (section 2 of the evaluation); ONNX-quantised query vs bf16 documents: **Unverified** |
| Xenova/all-MiniLM-L6-v2 (`751bff37`) | fp32 90 MB · fp16 45 MB · **int8 23 MB** · tokenizer 0.7 MB | English | alone R@10 0.519; fused 0.741 |
| Xenova/paraphrase-multilingual-MiniLM-L12-v2 (`2c4055b1`) | fp32 470 MB · fp16 235 MB · int8 118 MB · tokenizer 17.1 MB | 50+ | not evaluated |
| Xenova/multilingual-e5-small (`761b726d`) | int8 118 MB · fp16 235 MB · tokenizer 17.1 MB | ~100 | not evaluated |

Licence fields: the Qwen3 ONNX repo and the two multilingual Xenova repos have no `license` in the API metadata
(Unverified; their base models' cards need checking). Xenova/all-MiniLM-L6-v2 is apache-2.0 (Sourced, API).

Load time and in-browser latency are **Unverified**: no ONNX weights were downloaded, as instructed. Proxies:
- Download of the 567 MB q4f16 file at 50 Mbit/s ≈ 91 s (Estimate, arithmetic).
- Native CPU, 4 threads, fp32 PyTorch: Qwen3 119 ms per query, MiniLM 4 ms (Measured). WASM is usually slower
  than native (Unverified).

Hosting the model on Pages does not work well. A 567 MB file breaks the 100 MiB per-file block, so it would have to
be split into 6 or more chunks. It also takes more than half of the 1 GB budget, and each visitor who opts in uses
about 0.6 GB of the 100 GB/month, so about 170 opt-ins would use it all. Loading the model from the Hugging Face Hub
at runtime is possible, as an optional external dependency, which ADR 0002 allows only if it is not mandatory.
Whether that works (CORS, HF rate limits for anonymous browsers) is Unverified. The query text stays in the browser
either way.

**Recommendation.** Dense free-text search is **opt-in and off by default**. It loads Qwen3 q4f16 from the HF Hub
plus 36.8 MB of binary vectors from the site. Default free-text search is English BM25. "Find films like X" needs no
model. Before adoption, 08 must measure in a real browser: load time, query latency, memory, and the agreement
between ONNX q4f16 query vectors and our PyTorch bf16 document vectors. This needs owner approval to download one
ONNX file of about 0.6 GB. If that fails, the cheaper option is a separate small multilingual model (118 MB int8), but
it needs its own offline embedding run and its own evaluation. That download needs approval too.

Hybrid in the browser: RRF of BM25 top-1000 and dense top-1000, a few ms in JS (Estimate). There is no browser
reranker (section 5).

## 4. Caching, lazy loading, progressive retrieval

- **Manifest and immutable files.** `manifest.json` holds the build id, N, avgdl, S and per-file content hashes.
  Data file names carry the hash, so Pages' `max-age=600` (Measured) never serves a stale mix of builds.
- **IndexedDB, or the Cache API, keyed by hash.** Neighbour shards, BM25 shards, titles and opt-in vectors are
  stored on first fetch. Entries from older builds are evicted when the manifest changes. Call
  `navigator.storage.persist()` before the opt-in dense download. Browser storage quotas are Unverified.
- **Lazy loading.** The first paint needs only the shell and manifest. The title index loads on the first keystroke
  in the search box (prefix-sharded, or 5.2 MB at once). A film page fetches one neighbour shard. Each free-text
  query fetches only its term shards. Dense data loads only on opt-in.
- **Progressive retrieval.** Show BM25 hits at once. When the dense side is ready, re-fuse with RRF and mark each
  result's source (lexical, semantic, both). Run scoring and ONNX in a Web Worker so the page stays responsive.
- **Offline repeat visits.** With a service worker and IndexedDB, repeat visits fetch almost nothing.

## 5. What is NOT feasible on static hosting

1. **Cheap multilingual free-text search.** Hindi or Tamil queries need a multilingual model in the browser,
   ≥ 118-567 MB. Without the opt-in, non-English queries have no search path.
2. **Reranking in the browser.** Qwen3-Reranker takes 2.35 s per query at k = 50 on MPS (Measured), and needs
   another ~0.6 GB of weights (Estimate). Reranking stays offline and applies only to precomputed lists, and only for
   a subset (full pool ≈ 187 h, Estimate).
3. **Story DNA or evidence for a user's own synopsis.** Extraction needs the 7B LLM (Ollama). Only precomputed
   catalogue films can have Story DNA. A pasted synopsis can be searched (BM25 or opt-in dense) but not analysed.
4. **Hidden or rate-limited data.** Anything published can be bulk-downloaded by anyone. Every published field is a
   licensing decision (10). There is no server-side throttling beyond GitHub's 429s.
5. **Accounts, saved investigations, shared links to private state, analytics on queries.** Local storage only.
6. **Updating a single film without a redeploy.** Every data change is a new build.
7. **Fresh neighbours for films outside the published pool.** Lists exist only for precomputed films.

## 6. Asset budget vs the 1 GB limit

| Asset | Size | Label |
|---|---|---|
| App shell (HTML, CSS, JS; no ONNX runtime) | ~2 MB | Estimate |
| Titles, year, language (pool) | 5.2 MB | Measured/film × N |
| Neighbour lists k = 50 (k = 20 / 100) | 44.4 MB (19.0 / 86.0) | Measured/film × N |
| BM25 index S = 4,096 + `docs.bin` | 17.9 + 1.7 = 19.6 MB | **Measured, full pool** |
| Overviews (only if licensed) | 44.8 MB | Measured/film × N |
| Opt-in dense: binary d1024 vectors | 36.8 MB | arithmetic |
| ONNX runtime (onnxruntime-web WASM) | 10-25 MB | Unverified |
| Qwen3 q4f16 ONNX + tokenizer, *if self-hosted* | 579 MB | Sourced (HF listing) |
| Story DNA, evidence, explanations (04, 06) | unknown | – |

| Configuration | Total | Share of 1 GB |
|---|---|---|
| A. Film→film + English BM25, no overviews | ~71 MB | 7% |
| B. A + overviews | ~116 MB | 12% |
| **C. B + opt-in dense, model loaded from the HF Hub (recommended)** | ~153 MB (+ runtime if self-hosted) | 15-18% |
| D. C with the Qwen3 model self-hosted | ~730-760 MB | 73-76%; not recommended (file limit, bandwidth) |

This leaves at least 800 MB for 04 and 06 outputs in configuration C.

### Downloads per visit (Estimate, built from the measured pieces)

| Action | First time | Cached repeat |
|---|---|---|
| Open site | shell ~0.5-2 MB + manifest | ~0 |
| Title search | 5.2 MB whole list, or about 0.1-0.3 MB with prefix shards (Estimate) | 0 |
| Open a film's "similar films" | 148 KB (1,000-film shard) or ~37 KB (250-film shard) | 0 for that shard |
| English free-text query | 55 KB (6 terms) to 218 KB (pasted overview), median | shards already seen are free |
| Enable dense search | ~579 MB model from HF (not counted against Pages) + 36.8 MB vectors from Pages | 0 |

A typical first visit (shell, whole title list, 5 film pages, 5 queries) is about 9 MB, which gives about 11,000
first visits per month under 100 GB. With prefix-sharded titles it is about 4 MB, or about 25,000 visits. Each dense
opt-in adds 36.8 MB to Pages bandwidth. All Estimates.

## 7. Decisions needed (for 00 / owner)

1. Dense free-text search: opt-in via HF Hub (recommended), self-hosted, or none.
2. Approval to download one Qwen3 ONNX q4f16 file (567 MB) so 08 can measure browser load, latency and
   vector agreement. Optional: approval to evaluate one small multilingual model (118 MB int8 ONNX + PyTorch
   weights).
3. k for neighbour lists (recommended 50) and whether overviews are published (licence, 10).
4. Approval for the full-pool Qwen3 embedding run (~1 h 40 min on MPS, Estimate) once 01's pair set is ready.
