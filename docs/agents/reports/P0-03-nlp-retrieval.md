# P0-03 nlp-retrieval report

Agent: 03 nlp-retrieval. Date: 2026-12-22. Phase 0.

## Objective

1. Describe the current MiniLM story-embedding baseline precisely, with file:line evidence.
2. Run a small pilot of known remake pairs against the existing top-200 lists (R@10/50/200, MRR) and check same-trope
   negatives.
3. Check whether SQLite FTS5 BM25 is feasible and time it.
4. Lay out P1 options for embeddings, vector index and rerankers, with sizes.

Full write-up: `docs/research/retrieval/P0_RETRIEVAL_BASELINE.md`.

## Files inspected

- `.agents/roles/03-nlp-retrieval.md`, `AGENTS.md`, `docs/PHASE0_AUDIT.md` (sections 1-3).
- `cinematic-universe/scripts/model/build_story_embeddings.py` (whole file), `scripts/shared/common.py:16,35`.
- `cinematic-universe/data/story_embed/meta.json`. `tmdb_ids.npy`, `story_idx.npy`, `story_sim.npy` and `emb.npy`,
  all through mmap.
- `cinematic-universe/data/catalog.parquet`: schema and selected columns.
- `cinematic.sqlite`: `movies`, `movie_genres`, read-only.
- `~/.cache/huggingface/hub`: listing only.

## Findings

- The baseline is all-MiniLM-L6-v2, 384-D, 160 tokens, with input `Genres + first 20 keywords + overview` and no title
  (BSE:42,45-47,58). Every one of the 1,423,929 catalogue rows has a top-200 list. Only the **70,607** rows with ≥ 25
  votes, released status and an ok source (59,312 films + 11,295 TV) can appear as neighbours (BSE:108-121).
  `story_idx` stores catalogue row positions, not tmdb_ids.
- So 95.3% of films can never be retrieved: kn 0.9%, bn 0.8% and mr 0.2% of films are indexed.
- Truncation at 160 tokens affects 5.0-5.9% of texts. It is not a main problem.
- Cached models: all-MiniLM-L6-v2 (87 MB) and all-mpnet-base-v2 (836 MB), both English-only. There is no
  multilingual model and no reranker.
- Pilot (n = 27, my own choice, not a benchmark). Existing lists, forward direction: R@10 0.370, R@50 0.593, R@200
  0.704, MRR 0.236. These numbers are flattered by the vote filter. The same vectors searched exhaustively over 1.09M
  films give fwd R@200 0.519.
- Direction asymmetry is large. In 13 of 27 pairs only one direction finds the partner.
- On a common pool of 415,865 films, RRF fusion of MiniLM and BM25 beats both single methods. Fwd R@10 is 0.481
  (MiniLM 0.333, BM25 0.370) and R@50 is 0.667 (0.444 / 0.444).
- Cosine doesn't separate the classes. Positives range 0.463-0.886 (median 0.677). Same-trope negatives range
  0.452-0.595. None of the negatives is in a top-200 list.
- FTS5 is available (SQLite 3.50.4). Over 415,865 overviews the index builds in 4.9-5.0 s, takes 203 MB, and a
  whole-overview query takes 80 ms median and 139 ms p90.
- Brute-force vector search over 416k vectors takes 6.0 ms (384-D) and 9.4 ms (1024-D) per query, so no ANN index is
  needed.
- `sqlite3` in `.venv` has no `enable_load_extension`, so `sqlite-vec` can't be loaded there.

## Evidence (commands and key output)

```
$ .venv/bin/python experiments/retrieval/p0/eval_minilm_baseline.py
re-derived searchable 70,607 (meta.json says 70,607); searchable movies 59,312
exhaustive-search candidates (movies with overview): 1,087,670
fwd precomputed list: {'n': 27, 'R@10': 0.37, 'R@50': 0.593, 'R@200': 0.704, 'MRR': 0.236}
rev precomputed list: {'n': 27, 'R@10': 0.37, 'R@50': 0.519, 'R@200': 0.593, 'MRR': 0.257}
either-direction precomputed list: {'n': 27, 'R@10': 0.519, 'R@50': 0.778, 'R@200': 0.889, 'MRR': 0.347}
fwd exhaustive MiniLM: {'n': 27, 'R@10': 0.296, 'R@50': 0.407, 'R@200': 0.519, 'MRR': 0.197}
partner not indexed (fwd): 0; (rev): 1
positive cosine: median 0.6766 min 0.4633 max 0.8858

$ .venv/bin/python experiments/retrieval/p0/bm25_fts5_feasibility.py <scratchpad>/fts_p0.sqlite
pool with overview: 415,865 films (read 0.6s)
FTS5 insert 4.0s, insert+optimize 4.9s, size 203.0 MB
fwd {'n': 27, 'R@10': 0.37, 'R@50': 0.444, 'R@200': 0.556, 'MRR': 0.225}
query latency ms over 54 queries (top-1001, warm): median 80, p90 135, max 162

$ .venv/bin/python experiments/retrieval/p0/fusion_pilot.py <scratchpad>/fts_p0.sqlite
minilm_pool fwd {'R@10': 0.333, 'R@50': 0.444, 'R@200': 0.593, 'MRR': 0.211}
bm25 fwd        {'R@10': 0.37,  'R@50': 0.444, 'R@200': 0.556, 'MRR': 0.225}
rrf fwd         {'R@10': 0.481, 'R@50': 0.667, 'R@200': 0.704, 'MRR': 0.272}

$ HF_HUB_OFFLINE=1 .venv-embed/bin/python experiments/retrieval/p0/token_truncation_check.py
random 20k films with overview: median tokens 61, p90 138, > 160: 5.9%
films with >=25 votes (all): n=59,136 median tokens 82, p90 140, > 160: 5.0%

$ python -c "...PRAGMA compile_options..."   -> ENABLE_FTS5 present; fts5 table created in :memory:
$ du -shL ~/.cache/huggingface/hub/models--*/snapshots/*  -> MiniLM-L6 87M, mpnet-base 836M
brute force: 384-D f32 6.0 ms/query; 1024-D f32 (random) 9.4 ms/query, 1.70 GB
```

Full per-pair output is in `experiments/retrieval/p0/results/{minilm_baseline,bm25_fts5,fusion}.txt`. The tmdb_id
resolution SQL is in the session transcript. The pair list with ids is in `pilot_pairs.py`.

## Files modified (all new, all owned by 03)

- `docs/research/retrieval/P0_RETRIEVAL_BASELINE.md`
- `docs/agents/reports/P0-03-nlp-retrieval.md`
- `experiments/retrieval/p0/`: `pilot_pairs.py`, `metrics.py`, `fts_query.py`, `eval_minilm_baseline.py`,
  `bm25_fts5_feasibility.py`, `fusion_pilot.py`, `token_truncation_check.py`, plus `results/*.txt`.

Nothing under `cinematic-universe/` was written. No package was installed and no model was downloaded. The scratch
FTS5 file (`<session scratchpad>/fts_p0.sqlite`, 203 MB) was deleted.

## Tests performed

- `metrics.py` self-test (recall@k, MRR, all-miss case): ok.
- `fts_query.py` self-test (tokenising, stopwords, dedupe, empty query): ok.
- Row-order assertion: `tmdb_ids.npy` equals `catalog.parquet.tmdb_id` (asserted in the eval scripts).
- My re-derived indexed count (70,607) equals `meta.json` `searchable`.
- The BM25 run was repeated after refactoring. Ranks were identical (diff), only timings changed.
- Consistency check: exhaustive rank ≥ list rank in every case but one, as expected when the candidate set grows. The exception is Dragon Tattoo rev (list 5, exhaustive 4): the lists include TV shows and the exhaustive search does not.

## Results

See Findings. Headline: the existing lists give fwd R@10 0.370 / R@50 0.593 / R@200 0.704 / MRR 0.236 on a biased
27-pair pilot. Hybrid BM25 + dense RRF is the most promising stage-1 design and is cheap to build.

## Outstanding issues

- The pilot is small and author-chosen, and 26 of 27 partners are popular. The numbers aren't representative,
  especially for low-vote Indian-language films.
- That BM25's wins come from shared character names is Unverified.
- P1 model sizes and parameters in the options table are from memory (Unverified/Estimate). Check them on the model
  cards before asking for a download.
- `catalog.parquet` has 1,265,031 films vs 1,287,230 in `movies`. The reason for the gap was not checked. 246 pool
  films have no catalogue row, so they have no MiniLM vector.
- Lists mix films and TV. Not evaluated.

## Dependencies

- 01 cinema-research / 06 evidence-verification: a reviewed ground-truth pair list (Wikidata P144/P4969) to replace
  the pilot.
- 09 qa-performance: freeze the benchmark harness.
- Owner: approval to download a multilingual embedding model (~0.5-2.3 GB) and a reranker through the proxy.
- 02 dataset-intelligence: the canonical corpus/pool definition, and the reason for the catalog vs movies gap.

## Status

- **Completed:** baseline description; pilot evaluation (lists, exhaustive, BM25, RRF, negatives); FTS5 feasibility
  and timings; brute-force latency; truncation check; cached-model inventory; P1 options table.
- **Pending:** real benchmark; testing all-mpnet-base-v2 (cached, possible now); multilingual model evaluation;
  reranker evaluation; symmetric scoring experiment.
- **Blocked:** multilingual model and reranker evaluation, until the owner approves the downloads.
