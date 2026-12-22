# P1S-03 nlp-retrieval: proof-slice stages S3, S4, S5

Owner: 03. Date: 2026-12-22. Branch: `p1-proof-slice` (worktree, nothing committed).
Labels: **Measured** (command below), **Sourced** (citation), **Estimate**, **Unverified**.

## Objective

Run S3 (embeddings), S4 (BM25) and S5 (k = 50 neighbours) on 02's 5,000-film proof slice. Give 07 files it can
serialise and give 08 golden tests for the browser tokenizer and scorer. Check 02's evaluation pairs on the sample.

## Files inspected

`.agents/roles/03-nlp-retrieval.md`, `AGENTS.md`, `PROJECT_STATUS.md`, `docs/research/retrieval/P1_SEARCH_ARCHITECTURE.md`
(SA) §1-§2, `docs/research/retrieval/P1_MODEL_EVALUATION.md` §7, `docs/architecture/backend.md` §1.1-§1.4 and §2.3,
`docs/agents/reports/P1S-02-dataset-intelligence.md`, `experiments/retrieval/p1/{common,embed,evaluate,static_sizing,static_sizing_lib,selftest}.py`,
`experiments/retrieval/p0/fts_query.py`, `experiments/retrieval/p1/results/embed_runs.jsonl`,
`data/corpus/proof-s5000/{corpus.parquet,pairs.csv,manifest.json}`, `config/site.toml` (read only).

## Files written

Code (owned path `experiments/retrieval/p1s/`):

| File | What |
|---|---|
| `p1s_lib.py` | paths, fingerprints, GPU lock, tokenizer v1, BM25 reference scorer, `rrf-60-bidir` fusion |
| `s3_embed.py` | S3 with the `(tmdb_id, text_md5)` item cache and P1 reuse |
| `s4_bm25.py` | S4 index in intermediate form + both golden files |
| `s5_neighbours.py` | S5 neighbour lists |
| `pairs_check.py` | pair check on the sample |
| `selftest.py` | unit tests + output checks |
| `golden/tokenizer_v1.json` | 18 tokenizer cases for 08 |
| `golden/bm25_proof_s5000.json` | 10 queries with expected top-5 and scores for 08 |
| `results/s3_runs.jsonl`, `results/pairs_ranks.csv`, `results/pairs_summary.csv` | run logs and pair results |

Data (gitignored `data/`, this worktree):

| Path | What |
|---|---|
| `data/cache/embed/10eadc5018d5/` | document-side vectors (used by S5): `vec_00000..00005.npy`, `tmdb_ids.npy`, `text_md5.npy`, `meta.json` |
| `data/cache/embed/e5c3cc051c8b/` | instruction (query-side) vectors, comparison only |
| `data/index/proof-s5000/bm25/` | `index.json`, `docs.parquet`, `terms.parquet`, `postings.parquet` |
| `data/index/proof-s5000/neighbours.parquet` | 250,000 rows |
| `data/index/proof-s5000/neighbours.json` | `nb_fp`, parameters, counts, timings |
| `data/runs/gpu.lock` | lock file (empty when free) |

Nothing outside my paths and `data/` was changed. The P1 cache `story-forensics/data/p1/` was only read.

## Commands

From `experiments/retrieval/p1s/`, `P=cinematic-universe/.venv-embed/bin/python`, `PYTHONDONTWRITEBYTECODE=1`:

```sh
HF_HUB_OFFLINE=1 $P s3_embed.py --side doc    # S3, document side
HF_HUB_OFFLINE=1 $P s3_embed.py --side inst   # instruction side, comparison only
$P s4_bm25.py                                 # S4 + golden files
$P s5_neighbours.py                           # S5
$P pairs_check.py                             # pair check
$P selftest.py                                # -> "p1s selftest ok: 5000 films, 18 tokenizer cases, 10 BM25 queries, 250000 neighbour rows"
```

## Results

### S3 embeddings (Measured, `results/s3_runs.jsonl`)

Model `Qwen/Qwen3-Embedding-0.6B`, revision `97b0c614…`, bfloat16 on MPS, max 512 tokens, batch 32, offline
(`HF_HUB_OFFLINE=1`, enforced by an assert). Nothing was downloaded. Input = normalised overview only.

| Side | embed_fp | Reused from P1 | New | Encode time | Throughput | Peak MPS |
|---|---|---|---|---|---|---|
| document (no prompt) | `10eadc5018d5` | 387 | 4,613 | 91.6 s | 50.3 films/s | 2.3 GB |
| instruction (P1 task prompt) | `e5c3cc051c8b` | 0 (P1 has no such vectors for these films) | 5,000 | 121.3 s | 41.2 films/s | 2.3 GB |

- 417 sample films are in the P1 candidate set; 30 of them have a different text MD5 (02's normalisation changed the
  overview), so they were re-embedded. Reuse rule: same `tmdb_id` and MD5 of the exact input string.
- Drift check: 256 reused films re-embedded in new batches. Cosine to the P1 vector: min 1.0, median 1.0 (5 decimals).
  So mixing reused and new vectors is safe here.
- A second run was a no-op: `already_cached 5000, new 0`.
- The `embed_fp` fields are model, revision, input template, prompt, max length, dtype, pooling (backend.md §1.1).

### S4 BM25 (Measured, `s4_bm25.py` output)

N 5,000; avgdl 35.018; 26,465 terms; 160,142 postings; max tf 18; max doc length 108. Build < 1 s.
k1 = 1.2, b = 0.75 (as in SA §2 / `static_sizing.py`). Doc order = tmdb_id ascending; doc id = position.
Intermediate form for 07: `docs.parquet (doc u32, tmdb_id u32, doc_length u16)`,
`terms.parquet (term, df u32, shard = crc32 % 4096)` sorted by UTF-8 bytes, `postings.parquet (term, doc u32, tf u8)`
sorted by term then doc, `index.json` with N, avgdl, k1, b, tokenizer "v1", stopwords and the formula.
`selftest.py` re-scores every golden query from these parquet files alone and gets the same top-5 and scores (< 1e-6).

### S5 neighbours (Measured, `neighbours.json`)

5,000 lists, each exactly 50 long, self excluded. Total 14.0 s on CPU (BM25 all-pairs 9.9 s). No reranker.
`nb_fp` `d5e5820f5a61`. Two runs give the same sha256 for `neighbours.parquet` and all BM25 files.

`src` bits over 250,000 rows (`neighbours.json` `src_counts`): BM25-near 63.0 %, dense-near 51.4 %, both 17.4 %,
neither 3.0 %, reverse-only 19.7 %.
`score_u8` at rank 50: min 60, median 112, max 168. So the byte does not run down to 0; it only orders.

### Fusion definition `rrf-60-bidir` (as implemented in `p1s_lib.fuse_bidir`)

1. Per film a and method m in {BM25, dense}: a ranked list of the other films. BM25 query = a's whole overview,
   docs with score 0 dropped. Dense = **symmetric** Qwen3 cosine (document vectors on both sides, no instruction).
   Ties: score desc, then tmdb_id asc. Only ranks <= 1000 count.
2. s(a->b) = 1/(60 + r_bm25(a->b)) + 1/(60 + r_dense(a->b)); a term is 0 beyond rank 1000.
3. F(a, b) = s(a->b) + s(b->a). F is symmetric.
4. a's list = top 50 b != a by F desc, tmdb_id asc. `score` = F. `score_u8` = round(255 x F / F of rank 1).
5. `src`: bit0 = BM25 rank <= 50 in either direction; bit1 = dense rank <= 50 in either direction; bit2 = b is not in
   a's top 50 under forward-only s(a->.), so it came in through the reverse direction; bit3 = reranked, always 0.

Why symmetric dense: SA §7 point 2 recommended it, the pilot tie on either-direction R@10 (0.815 both, P1 model
evaluation table), and the instruction side would add a second embedding pass per film. The pair check below does not
change this: on this sample the instruction variant is no better (table 2).

### Pair check (Measured, `pairs_check.py`; `results/pairs_summary.csv`)

**This is a 5,000-film sample. It is NOT comparable with the full-pool sfb-v1 targets.** Each list competes with about
56 times fewer films than the pool (279,624 / 5,000, Estimate). Pairs with `both_in_sample = 1` only (142).
`remake_candidate` and §6d `same_source` pairs are not validated by 01. `fwd` = b in a's list, `rev` = a in b's list.

Table 1. Shipped lists (`fused_bidir`, the contents of `neighbours.parquet`; the script asserts this):

| Relation | n | fwd top 10 | fwd k=50 | rev top 10 | rev k=50 |
|---|---|---|---|---|---|
| remake | 28 | 19 | 23 | 18 | 21 |
| remake_candidate (excl. X31) | 59 | 32 | 42 | 35 | 42 |
| same_source | 38 | 24 | 32 | 23 | 31 |
| influence | 2 | 1 | 1 | 1 | 1 |
| influence_contested | 1 | 0 | 1 | 0 | 1 |
| negative (a hit is bad) | 13 | 2 | 6 | 2 | 6 |
| X31 (identical overviews; trivial) | 1 | 1 | 1 | 1 | 1 |

Table 2. Either direction within k = 50, other methods (same pairs):

| Relation | n | BM25 | dense | dense instr. | RRF fwd | RRF instr. fwd | fused bidir | fused bidir instr. |
|---|---|---|---|---|---|---|---|---|
| remake | 28 | 20 | 23 | 22 | 24 | 23 | 23 | 23 |
| remake_candidate | 59 | 30 | 47 | 49 | 44 | 48 | 42 | 44 |
| same_source | 38 | 25 | 31 | 34 | 32 | 31 | 32 | 31 |
| negative | 13 | 3 | 4 | 5 | 6 | 5 | 6 | 6 |

What it shows (small n, one sample):
- On `remake_candidate`, dense alone (47 / 59) beats the fused list (42 / 59). BM25 reaches only 30 there. Fusion
  pulls in BM25 neighbours that push some candidates out. This is the opposite of the pilot and needs the full-pool
  benchmark before anyone changes the fusion.
- Fusion also puts more hard negatives in the top 50 (6 / 13) than dense alone (4 / 13). Jaws/Anaconda are rank 1-2,
  Taken/Commando 4-5. Scores and ranks are not evidence (AGENTS.md).
- Misses among validated remakes (fused rank > 50 both ways): Pokiri/Wanted 95/69, Singam/Singham 53/75,
  Drishyam ml/kn 566/745, Drishyam ml/hi 453/376, Drishyam/Dharmayuddhaya 74/68. Their TMDB overviews are written
  differently.
- Godfather/Sarkar (influence) ranks 1,261 / 1,367.

## Notes for 07, 08, 00

**08 (browser BM25)** must pass both golden files:
- `experiments/retrieval/p1s/golden/tokenizer_v1.json`: steps, stopword list, 18 cases (ASCII, punctuation, digits,
  straight and curly apostrophes, hyphens, stopwords, short tokens, NFC and NFD accents, Hindi, Tamil, CJK, Unicode
  case such as the Kelvin sign and dotted I, tabs and NBSP, repeats, underscore and emoji, empty).
  Tokenizer v1: (1) `text.normalize("NFC")`; (2) lowercase **only** A-Z (do not use `toLowerCase()` on the whole
  string); (3) tokens = runs of `[a-z0-9]`; (4) drop length < 3 and stopwords; no stemming. "Café" gives "caf".
- `experiments/retrieval/p1s/golden/bm25_proof_s5000.json`: 10 queries, expected top-5 tmdb_ids and scores
  (tolerance 1e-6), 6th score, no ties at rank 5. Two queries (Hindi script, stopwords only) must return nothing.
- Formula: `score(q,d) = Σ over distinct query terms w present in the index of idf(w) · tf · (k1+1) / (tf + k1 · (1 − b + b · dl / avgdl))`,
  `idf(w) = ln(1 + (N − df + 0.5) / (df + 0.5))`, k1 = 1.2, b = 0.75, tf capped at 255, dl = token count of the
  document, avgdl = mean dl (stored in `index.json`). Query term counts are ignored. Order: score desc, then tmdb_id asc;
  only score > 0.

**07 (export)**: read `data/index/proof-s5000/bm25/*.parquet` + `index.json` and `neighbours.parquet` (`tmdb_id, rank,
neighbour_id, score, score_u8, src`). `src` is filled, so set header flag bit 0. Put `nb_fp` / fusion name
`rrf-60-bidir` from `neighbours.json` in the manifest. The embedding cache layout follows backend.md §1.4, but the
vectors are not needed for the proof-slice export.

**00**:
1. The GPU lock is a `flock` on `data/runs/gpu.lock` **in this worktree**. Other worktrees have their own `data/`, so
   it does not guard against a GPU job started from another checkout.
2. The vector reuse came from the main checkout's `data/p1/` (read only), as instructed.
3. The pair results suggest fusion may hurt remake candidates on this sample (table 2). This is a question for the
   sfb-v1 benchmark, not a decision.

## What I did not check

- Whether JS `normalize("NFC")` and Python `unicodedata` agree on every code point (different Unicode versions).
  The golden cases cover common scripts only.
- Floating-point equality between JS and Python beyond the 1e-6 tolerance; summation order is fixed (sorted terms)
  but JS may sum in another order.
- Reranker: not run (default no rerank). Its cost on this sample would be about 5,000 × 2.35 s ≈ 3.3 h (Estimate, SA §7).
- Full-pool timings for S5: the all-pairs BM25 here is O(N²) and will not scale as written (Estimate). The full run
  needs a top-k BM25 per query and a vector index or blocked matmul.
- Pair relations and the remake chains (`remake_group`) were not used: each pair is counted once, as listed.
- I did not read the lists by hand beyond the negatives and the remake misses above.

## Completed / Pending / Blocked

- **Completed:** S3 (5,000 films, 387 reused, 4,613 new), S4 index + golden files, S5 neighbours, pair check,
  self-test; reruns are byte-identical.
- **Pending:** 08's JS tokenizer and scorer against the golden files; 07's export; 01's decision on X31; full-pool
  benchmark (sfb-v1) before any change to the fusion; commit (owner approval needed).
- **Blocked:** nothing.

## Dependencies

02 corpus (`id`, `overview`, `text_md5`) and `pairs.csv`. Any corpus change: rerun s3 (only new MD5s are embedded),
s4, s5, then `selftest.py`. The BM25 golden file depends on the corpus; regenerate it with `s4_bm25.py` if the corpus
changes, and tell 08.
