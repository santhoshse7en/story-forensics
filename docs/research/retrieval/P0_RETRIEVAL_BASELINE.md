# P0 retrieval baseline (agent 03, nlp-retrieval)

Date: 2026-12-22. Phase 0 only. Nothing under `cinematic-universe/` was written. The source DB was opened read-only
(`sqlite3 -readonly`, `file:...?mode=ro`); `.npy` files were opened with `mmap_mode='r'`. No package was installed
and no model was downloaded.

**The pilot in section 2 is not a benchmark.** It has 27 positive pairs and 5 negatives. I picked them myself, they
are mostly famous films, and every partner except one has at least 25 votes. Use it to see what fails, not to
measure quality. The real benchmark is a P1 task (Wikidata P144/P4969 pairs, reviewed by the owner).

Scripts: `experiments/retrieval/p0/`. Raw outputs: `experiments/retrieval/p0/results/`.

## 1. The current baseline

Source: `cinematic-universe/scripts/model/build_story_embeddings.py` (BSE below) and `data/story_embed/meta.json`.

| Aspect | What it is | Evidence |
|---|---|---|
| Model | `sentence-transformers/all-MiniLM-L6-v2`, 384-D, English-only | BSE:42; meta.json `model` |
| Max tokens | 160 (lowered from the model default) | BSE:42 `SEQ`, BSE:58 |
| Input text | `"Genres: {genres}. Themes: {first 20 keywords}. Story: {overview}"`. The title is left out on purpose. | BSE:45-47; docstring BSE:6-8 |
| Rows embedded | Every row of `catalog.parquet`: 1,423,929 (1,265,031 films + 158,898 TV) | BSE:81-84. **Measured** |
| Vectors | float16, unit-normalised; cosine is a dot product | BSE:104, BSE:93 |
| Indexed set (can appear as a neighbour) | `source_status == ok` AND status in Released/Returning Series/Ended/Canceled AND `vote_count >= 25` | BSE:108-110; `OUT_STATUSES` in `scripts/shared/common.py:35` |
| Indexed size | 70,607 rows = 59,312 films + 11,295 TV. My re-derivation matches meta.json `searchable`. | **Measured** (`eval_minilm_baseline.py`) |
| Query set (has a neighbour list) | All 1,423,929 rows, including films with < 25 votes | BSE:112-121 loop over `range(0, n, BATCH)` |
| k | 200; cosine top-k by brute force in torch; the film itself is excluded | BSE:42 `K`, BSE:115-121, BSE:118 |
| Neighbour ids | `story_idx.npy` holds catalog **row positions** (`db[j]`), not tmdb_ids. Map them through `tmdb_ids.npy`. tmdb_ids are unique across the 1,423,929 rows (0 duplicates). | BSE:120. **Measured** |
| Films and TV mixed | Yes. A film's list can contain TV shows and the other way round. | BSE:108 (no `kind` filter) |
| Incremental | Text-MD5 cache. The last run re-used all 1,423,929 vectors and took 116 s. | BSE:62-72; meta.json |

What follows from this:

- **About 95% of films can never be retrieved.** Only 59,312 of 1,265,031 films (4.7%) are indexed. By language
  (indexed / all films): en 34,766/615,524 (5.6%), hi 1,076/10,899 (9.9%), ta 328/6,638 (4.9%), ml 227/5,260
  (4.3%), te 211/4,174 (5.1%), kn 24/2,657 (0.9%), bn 40/4,768 (0.8%), mr 4/1,650 (0.2%). **Measured.** A
  low-vote Malayalam or Kannada original can have its own list but will never show up in anyone else's.
- **Truncation is small.** At 160 tokens, 5.9% of a random 20k sample of films with an overview is cut (median 61
  tokens, p90 138). For films with ≥ 25 votes it is 5.0% (median 82). 1 of the 52 pilot films is cut, by 1 token.
  **Measured** (`token_truncation_check.py`, tokenizer only, offline).
- **The model is English-only, but so is the catalogue text.** Overviews are English (audit section 2), so matching
  one catalogue film against another is English-to-English. A multilingual model is needed for user queries in
  Tamil or Hindi, not for catalogue-to-catalogue matching. *Inference from the audit, not measured here.*

### Cached models (`~/.cache/huggingface/hub`), measured with `ls` and `du -shL`

| Model | Size | Languages |
|---|---|---|
| sentence-transformers/all-MiniLM-L6-v2 | 87 MB | English |
| sentence-transformers/all-mpnet-base-v2 | 836 MB (both safetensors and pytorch_model.bin) | English |

No multilingual embedding model and no reranker is cached. `all-mpnet-base-v2` can be benchmarked in P1 without
a download.

## 2. Pilot evaluation (n = 27 pairs, author-chosen, NOT a benchmark)

The tmdb_ids were resolved with read-only SQL on `movies` (title or original_title, original_language, year,
vote_count). I skipped the ambiguous ones (for example "Bodyguard" has 7 films; I kept the ml 2010 and hi 2011
pair, whose language and year are certain). Pairs are in `experiments/retrieval/p0/pilot_pairs.py`.

| # | Source → remake | tmdb_ids | fwd list rank | rev list rank | fwd exact | rev exact | cos |
|---|---|---|---|---|---|---|---|
| 1 | Drishyam (ml 2013) → Papanasam (ta 2015) | 244049 → 330421 | – | – | 5,126 | 26,653 | 0.594 |
| 2 | Drishyam (ml 2013) → Drishyam (hi 2015) | 244049 → 352173 | 5 | – | 6 | 6,515 | 0.699 |
| 3 | Infernal Affairs (cn 2002) → The Departed | 10775 → 1422 | 50 | – | 212 | 15,988 | 0.623 |
| 4 | Ring (ja 1998) → The Ring (2002) | 2671 → 565 | 115 | 1 | 696 | 1 | 0.781 |
| 5 | Let the Right One In → Let Me In | 13310 → 41402 | 3 | 1 | 13 | 10 | 0.735 |
| 6 | Yojimbo → A Fistful of Dollars | 11878 → 391 | – | – | 3,663 | 4,461 | 0.594 |
| 7 | Vikram Vedha (ta 2017) → (hi 2022) | 432139 → 851783 | 1 | 1 | 1 | 1 | 0.825 |
| 8 | Seven Samurai → The Magnificent Seven (1960) | 346 → 966 | 138 | 84 | 385 | 308 | 0.733 |
| 9 | Spoorloos (1988) → The Vanishing (1993) | 8740 → 1644 | 58 | – | 347 | 72,158 | 0.586 |
| 10 | Abre los ojos → Vanilla Sky | 1902 → 1903 | – | 113 | 2,469 | 1,229 | 0.656 |
| 11 | Ju-on: The Grudge → The Grudge (2004) | 11838 → 1970 | – | 5 | 1,929 | 9 | 0.755 |
| 12 | [REC] → Quarantine | 8329 → 13812 | 18 | 7 | 57 | 20 | 0.789 |
| 13 | Insomnia (no 1997) → Insomnia (2002) | 26610 → 320 | 3 | – | 4 | 9,000 | 0.683 |
| 14 | Män som hatar kvinnor → Dragon Tattoo (2011) | 15472 → 65754 | 2 | 5 | 2 | 4 | 0.762 |
| 15 | Oldboy (ko 2003) → Oldboy (2013) | 670 → 87516 | 1 | 1 | 1 | 1 | 0.886 |
| 16 | Ghajini (ta 2005) → Ghajini (hi 2008) | 69636 → 14070 | 11 | – | 46 | 4,028 | 0.665 |
| 17 | Arjun Reddy (te) → Kabir Singh (hi) | 473234 → 577328 | 15 | 1 | 186 | 2 | 0.717 |
| 18 | Pokiri (te 2006) → Wanted (hi 2009) | 23381 → 22717 | – | – | 109,048 | 12,524 | 0.463 |
| 19 | Bodyguard (ml 2010) → Bodyguard (hi 2011) | 158773 → 73582 | 42 | not indexed (24 votes) | 915 | 1,503 | 0.529 |
| 20 | Manichitrathazhu (ml) → Bhool Bhulaiyaa (hi) | 84368 → 19025 | 2 | 14 | 5 | 87 | 0.677 |
| 21 | Manichitrathazhu (ml) → Chandramukhi (ta) | 84368 → 53122 | 5 | – | 21 | 26,638 | 0.654 |
| 22 | Intouchables → The Upside | 77338 → 440472 | – | 15 | 2,452 | 82 | 0.653 |
| 23 | La Cage aux Folles → The Birdcage | 4484 → 11000 | 1 | 5 | 1 | 13 | 0.783 |
| 24 | Shall we Dance? (ja 1996) → (en 2004) | 11239 → 4380 | 1 | 1 | 1 | 2 | 0.868 |
| 25 | Nueve reinas → Criminal (2004) | 18079 → 14198 | – | 48 | 1,359 | 143 | 0.614 |
| 26 | Profumo di donna → Scent of a Woman (1992) | 47848 → 9475 | – | 50 | 110,275 | 223 | 0.512 |
| 27 | Kaithi (ta 2019) → Bholaa (hi 2023) | 587030 → 965606 | 42 | – | 172 | 39,256 | 0.620 |

Columns: *list rank* is the partner's position in the existing `story_idx.npy` top-200 (– = not in the list).
*fwd* uses the original as the query; *rev* uses the remake. *exact* is the rank when the same MiniLM vectors are
searched exhaustively over all 1,087,670 catalogue films that have an overview, with no vote filter and no TV.
*cos* is the pair's cosine.

### Metrics (all **Measured**: `eval_minilm_baseline.py`, `bm25_fts5_feasibility.py`, `fusion_pilot.py`)

| Method | Candidate set | Direction | R@10 | R@50 | R@200 | MRR |
|---|---|---|---|---|---|---|
| Existing top-200 lists | 70,607 indexed (≥ 25 votes, film + TV) | fwd | 0.370 | 0.593 | 0.704 | 0.236 |
| " | " | rev | 0.370 | 0.519 | 0.593 | 0.257 |
| " | " | either | 0.519 | 0.778 | 0.889 | 0.347 |
| MiniLM exhaustive | 1,087,670 films with overview | fwd | 0.296 | 0.407 | 0.519 | 0.197 |
| " | " | rev | 0.296 | 0.370 | 0.481 | 0.171 |
| MiniLM exhaustive | 415,865 pool films (same pool as BM25) | fwd | 0.333 | 0.444 | 0.593 | 0.211 |
| " | " | rev | 0.333 | 0.407 | 0.519 | 0.184 |
| " | " | either | 0.444 | 0.593 | 0.778 | 0.282 |
| FTS5 BM25 (overview only) | 415,865 pool films | fwd | 0.370 | 0.444 | 0.556 | 0.225 |
| " | " | rev | 0.296 | 0.444 | 0.593 | 0.225 |
| " | " | either | 0.370 | 0.481 | 0.630 | 0.246 |
| RRF(MiniLM, BM25), k = 60 | 415,865 pool films | fwd | **0.481** | **0.667** | **0.704** | **0.272** |
| " | " | rev | 0.370 | 0.519 | 0.704 | 0.233 |
| " | " | either | 0.519 | 0.704 | 0.815 | 0.327 |

The pool is the audit's narrative-feature pool (runtime > 40, not Documentary, adult = 0) with a non-empty
overview: 415,865 films. 246 of them have no row in `catalog.parquet`, so MiniLM searches 415,619 of them.

What the pilot shows (all *on this small, biased sample*):

1. **The vote filter flatters the lists.** The lists score better than exhaustive search over the same vectors
   (fwd R@200 0.704 vs 0.519). Only 5% of candidates are searched, and 26 of my 27 partners happen to be indexed.
   Real cases with obscure originals or remakes will fail outright (pair 19 rev: Bodyguard ml has 24 votes, so it
   is not indexed).
2. **Results depend strongly on direction.** In 13 of 27 pairs only one direction finds the partner in the existing lists; 3 pairs are missed in both directions. A remake's
   own list is often filled with popular look-alikes. Example: Drishyam hi as the query ranks Drishyam ml at 6,515.
3. **Lexical and dense errors are complementary.** BM25 finds pairs whose overviews share names or rare words
   (Ghajini 1/1, Bodyguard 2/3, [REC] 1/1, Infernal Affairs 6/2). MiniLM finds paraphrased pairs (Oldboy 1/1 where
   BM25 gives 359/220; La Cage 1/8 vs 52/32). RRF fusion beats both single methods on fwd R@10 (0.48 vs 0.33/0.37)
   and R@50 (0.67 vs 0.44/0.44). That BM25's wins come from shared character names is **Unverified**: I checked no
   overviews except those in point 4.
4. **Some failures are data failures, not model failures.** Pokiri → Wanted is missed by every method (cos 0.463).
   The two overviews share only the archetype: "Pandu is a contract killer…" vs "Radhe is a hardcore gangster…".
   The three Drishyam overviews describe the same plot with no shared names or wording. No retriever can recover a
   link that the 2-3 sentence blurbs don't contain.
5. **Cosine scores don't separate the classes.** Positive pairs: median cosine 0.677, minimum 0.463. Same-trope
   negatives: 0.452-0.595 (table below). Each query's own 200th-neighbour similarity is 0.49-0.78. A raw cosine
   cut-off can't separate a remake from a shared trope, which is the audit's risk 3.

### Same-trope negatives (believed unrelated; author judgement)

| Pair | tmdb_ids | cos | in top-200 list? | exact rank | BM25 rank (top-1000) | RRF rank |
|---|---|---|---|---|---|---|
| Shawshank vs Escape from Alcatraz | 278 / 10734 | 0.595 | no | 1,451 | 190 | 383 |
| Taken vs Commando | 8681 / 10999 | 0.578 | no | 1,019 | – | – |
| Die Hard vs Air Force One | 562 / 9772 | 0.573 | no | 1,564 | – | – |
| Gladiator vs Braveheart | 98 / 197 | 0.452 | no | 56,147 | – | – |
| The Notebook vs Titanic | 11036 / 597 | 0.492 | no | 127,745 | – | – |

None of the five appears in a top-200 list. That is good for precision, but their cosines overlap the positives'
range (positives as low as 0.463). Rank is more informative than cosine here, and only for popular, densely
covered genres. **Measured**; n = 5, so this proves nothing in general.

## 3. BM25 feasibility (SQLite FTS5)

| Check | Result | Label |
|---|---|---|
| FTS5 in Python's `sqlite3` (`.venv` and `.venv-embed`, SQLite 3.50.4) | `ENABLE_FTS5` in `PRAGMA compile_options`; `CREATE VIRTUAL TABLE ... USING fts5` works in `:memory:` | Measured |
| Index | 415,865 overviews, tokenizer `porter unicode61 remove_diacritics 2`, overview text only (no titles) | Measured |
| Build time | insert 4.0-4.1 s; insert + optimize 4.9-5.0 s (2 runs). Read from the source DB 0.6 s. | Measured |
| Size | 203.0 MB after VACUUM | Measured |
| Query latency | Whole-overview OR-query (~15-40 terms), top-1001, warm: median 80-81 ms, p90 135-139 ms, max 162-164 ms over 54 queries (2 runs) | Measured |
| Load extensions (`sqlite-vec`) | `enable_load_extension` is missing from `.venv`'s `sqlite3.Connection`, so `sqlite-vec` can't be loaded from that Python | Measured |

The scratch index was written to the session scratchpad (`.../scratchpad/fts_p0.sqlite`) and **deleted** after the
runs. Overview-only BM25 is a weak retriever on its own, but it adds clearly to dense retrieval in fusion (section
2). Titles were left out on purpose: same-title remakes would match trivially. Titles could be a separate,
separately weighted field in P1.

### Brute-force vector search on CPU (numpy, `.venv`)

| Case | Latency per query (incl. top-1000 `argpartition`) | Memory |
|---|---|---|
| 415,865 × 384 float32 (real MiniLM rows) | 6.0 ms | 0.64 GB |
| 415,865 × 1024 float32 (random) | 9.4 ms | 1.70 GB |

**Measured** (20 queries each, warm, single process). At this corpus size exhaustive search is fast enough for an
interactive query, so no ANN index is needed for P1.

## 4. P1 options (not measured unless stated)

Labels: **Measured** = measured in P0. **Estimate** = my estimate, from parameter count × bytes, not checked against a
model card in P0. **Unverified** = from memory of model cards, to be confirmed before any download. None of the
models in 4.1 or 4.3 is cached locally, except where noted.

### 4.1 Embedding models

| Model | Params | Dim | Max tokens | Disk (fp32 weights) | Vectors for 430k × fp16 | Langs | Notes | Label |
|---|---|---|---|---|---|---|---|---|
| all-MiniLM-L6-v2 (current) | 22.7M | 384 | 256 (160 used) | 87 MB (Measured, cache) | 0.33 GB | en | Baseline | Measured size |
| all-mpnet-base-v2 | 110M | 768 | 384 | 836 MB in cache (two weight copies) (Measured) | 0.66 GB | en | **Already cached**: P1 can test it with no download | Measured size; params Unverified |
| paraphrase-multilingual-MiniLM-L12-v2 | 118M | 384 | 128 | ~0.47 GB | 0.33 GB | 50+ | Cheapest multilingual option; short context | Unverified / Estimate |
| intfloat/multilingual-e5-small | 118M | 384 | 512 | ~0.47 GB | 0.33 GB | ~100 | Needs `query:` / `passage:` prefixes | Unverified / Estimate |
| intfloat/multilingual-e5-base | 278M | 768 | 512 | ~1.1 GB | 0.66 GB | ~100 | | Unverified / Estimate |
| intfloat/multilingual-e5-large | 560M | 1024 | 512 | ~2.2 GB | 0.88 GB | ~100 | | Unverified / Estimate |
| BAAI/bge-m3 | 568M | 1024 | 8192 | ~2.3 GB | 0.88 GB (+ sparse/ColBERT if used) | 100+ | Dense, sparse and multi-vector in one model | Unverified / Estimate |
| sentence-transformers/LaBSE | 471M | 768 | 256 | ~1.9 GB | 0.66 GB | 109 | Trained for translation pairs; probably weaker for paraphrase | Unverified / Estimate |

Embedding time for 430k overviews: MiniLM-L6 did 943k titles in about 10 min on this M4 Pro (BSE docstring line 15,
Sourced). For a 0.3-0.6B model, scaling by parameters gives about 1-3 h on MPS (**Estimate**, consistent with the
audit section 3.7). This needs measuring on a 20k sample (`--sample` pattern, BSE:85-89) before a full run.

### 4.2 Vector index

| Option | Install needed | Fit at 430k | Label |
|---|---|---|---|
| numpy / torch brute force (matmul + top-k) | none (numpy in `.venv`, torch in `.venv-embed`) | 6-9 ms per query on CPU at 384-1024-D | **Measured** (section 3) |
| FAISS `IndexFlatIP` / HNSW | `faiss-cpu` (not installed) | Exact flat is the same as brute force; HNSW only pays off past millions | Estimate |
| hnswlib / usearch | not installed | Same as above | Estimate |
| sqlite-vec | extension; `enable_load_extension` missing in `.venv` | Needs a different Python build | Measured (blocker) / Estimate |

Recommendation for P1: brute force over a float16 `.npy` loaded into memory, the same pattern as `story_embed`.
Revisit only if the corpus grows past about 2M or the latency budget tightens.

### 4.3 Rerankers (cross-encoders, on top-100 to 200)

| Model | Params | Disk | Langs | Concern | Label |
|---|---|---|---|---|---|
| cross-encoder/ms-marco-MiniLM-L-6-v2 | 22.7M | ~90 MB | en | Trained for query-to-passage relevance, not synopsis-to-synopsis similarity | Unverified / Estimate |
| BAAI/bge-reranker-base | 278M | ~1.1 GB | en, zh | Same task mismatch | Unverified / Estimate |
| BAAI/bge-reranker-v2-m3 | 568M | ~2.3 GB | multilingual | Biggest; about 200 pairs per query, likely 1-5 s on MPS | Unverified / Estimate |
| jina-reranker-v2-base-multilingual | 278M | ~1.1 GB | multilingual | Licence reported as CC-BY-NC; check before use | Unverified |

The pilot suggests the rerank stage matters less than recall. The existing lists miss 3 of 27 pairs in both
directions (Drishyam → Papanasam, Yojimbo, Pokiri). Pokiri → Wanted is missed by every method in both directions,
even at top-1000. A reranker can't promote a partner that stage 1 never returned.

## 5. Recommendations for P1 (for the orchestrator to decide)

1. Build the real benchmark first (Wikidata P144 "based on" / P4969 "derivative work" plus owner review), with
   both query directions and low-vote originals. Report R@K by language and by vote band.
2. Do not reuse the precomputed lists as the candidate stage. They exclude 95% of films. Do exhaustive search over
   the full pool instead (cheap, section 3).
3. Hybrid stage 1 = FTS5 BM25 + dense + RRF. It is already better than either alone on the pilot, at about 200 MB
   and about 5 s to build.
4. Test models in this order: `all-mpnet-base-v2` (cached, no approval needed), then one multilingual model
   (multilingual-e5-base or bge-m3), which needs owner approval for a ~1-2.3 GB download through the proxy.
5. Try symmetric scoring (combine the query → candidate and candidate → query ranks). Direction asymmetry was
   the largest single effect in the pilot.
