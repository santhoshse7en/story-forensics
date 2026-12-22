# P1-03 nlp-retrieval report

Agent: 03 nlp-retrieval. Date: 2026-12-22. Phase 1. Nothing committed.

## Objective

A. Evaluate MiniLM, mpnet, Qwen3-Embedding-0.6B, BM25, hybrid fusion and the Qwen3-Reranker-0.6B on the pilot pairs.
Add a cross-language test, cost, storage and Matryoshka/quantisation effects
(`docs/research/retrieval/P1_MODEL_EVALUATION.md`).
B. Design and size search for a static GitHub Pages site (`docs/research/retrieval/P1_SEARCH_ARCHITECTURE.md`).

## Files inspected

`AGENTS.md`, `PROJECT_STATUS.md`, `docs/decisions/0002-static-site-and-p1-scope.md`, `.agents/roles/03-nlp-retrieval.md`,
`docs/research/retrieval/P0_RETRIEVAL_BASELINE.md`, `experiments/retrieval/p0/*.py`,
`docs/architecture/P0_INFRA_ASSESSMENT.md`, `docs/agents/reports/P0-02-dataset-intelligence.md` (pool definition, grep
only), `docs/research/cinema/P1_EVAL_PAIRS.md` (sections 2b-5, read only), the cached model cards and configs. Source
DB `movies` / `movie_genres` were read only (`mode=ro`).

## Findings (details and tables in the two research docs)

1. **Download worked through Zscaler** with the CA bundle and TLS verification on. Both repos were pinned:
   Qwen3-Embedding-0.6B `97b0c614…` (1,207,489,041 B) and Qwen3-Reranker-0.6B `e61197ed…` (1,207,488,344 B).
   Both are apache-2.0 (Sourced, card). No other model was downloaded. The ONNX sizes come from the HF API listing only.
2. **Pilot (n = 27, not a benchmark; 20,059-film candidate set).** Either-direction R@10: BM25 0.556, MiniLM 0.519,
   mpnet 0.593, Qwen3 0.667 (no instruction) / 0.778 (instruction), RRF(BM25, Qwen3 instr.) 0.815. The reranker
   leaves R@10 unchanged and raises R@1 from 0.556 to 0.630. **Measured**
3. **Trope risk grows with model quality.** Qwen3 puts 01's hard negatives Jaws/Anaconda and Freaky Friday/Your Name
   in its top-16 (MiniLM: ranks 83-2,417). No cosine or reranker score separates positives from negatives. **Measured**
4. **Cross-language** (author-made Hindi/Tamil queries): Qwen3 finds 8 of 9 translated synopses in the top-2. The
   English models and BM25 find none. **Measured**
5. **Truncation hurts from d256 down.** int8 is lossless. Binary with a float query is within 1 pair of fp32 at
   d1024. **Measured**
6. **Cost.** Qwen3 runs at 48.5 docs/s on MPS, so the full pool takes ~99 min (Estimate). The reranker takes 2.35 s
   per query at k = 50. **Measured**
7. **Static site.** Browser BM25 for the full pool is 17.9 MB, and a query fetches 55-218 KB (**Measured, full
   pool**). k = 50 neighbour lists are 44.4 MB (Estimate). The recommended configuration is ~153 MB of the 1 GB.
   A Qwen3 query model is ≥ 567 MB, so dense free-text search should be opt-in. IVF saves little on this task.
8. **Data and pool.** 9 of 62 pilot films fall outside the ≥ 150-char pool. With `video = 0`, the pool is 287,278.
   **Measured**

## Evidence (commands; run in `experiments/retrieval/p1/` with `cinematic-universe/.venv-embed/bin/python`)

`build_candidates.py` · `HF_HUB_OFFLINE=1 embed.py {minilm,mpnet,qwen3}` (+ `--dtype fp16`, `--dtype fp32 --limit 2048`)
· `evaluate.py` · `rerank.py rrf_bm25+qwen3_inst 50` and `rerank.py rrf_bm25+minilm 50` · `crosslang.py` ·
`extra_pairs.py` · `per_pair_table.py` · `static_sizing.py` · `bm25_fullpool_sizing.py` · `query_latency.py` ·
`/usr/bin/time -l` for peak memory. Outputs: `results/*.csv|json|jsonl|txt`.

## Files modified / created

Created: `experiments/retrieval/p1/` (14 scripts + `results/`), `data/p1/` (gitignored, 255 MB), the two research
docs, and this report. The models are in `~/.cache/huggingface/hub` (2 × 1.2 GB). No other file was edited.

## Tests performed

`selftest.py` (artefact consistency: row counts, unit norms, gold coverage), `static_sizing_lib.py` self-test,
P0 `metrics.py` / `fts_query.py` self-tests: all pass. I re-ran every downstream step after the dtype fix described
below; results moved by at most one pair.

## Outstanding issues

- I first logged the Qwen3 run as "fp32", but it ran in bf16 (the checkpoint default). The log is corrected, and
  vectors are re-normalised in fp32.
- Not measured: in-browser load time and latency, ONNX vs PyTorch vector agreement, whether Pages gzips binary files,
  and deploy time for ~5k files.

## Dependencies

01: validated pairs (per-pair ranks are keyed by tmdb_id for joining). 04/06: trope false positives. 08: browser
measurements (needs ONNX download approval). 10: licence for published fields.

## Completed / Pending / Blocked

**Completed:** model download (pinned), evaluation A, architecture B, report, self-tests.
**Pending:** full-pool embedding (not allowed in P1), real benchmark on 01's set, browser ONNX measurement.
**Blocked:** browser latency and ONNX agreement, until the owner approves the ONNX download.
