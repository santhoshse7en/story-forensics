# P2B-03 nlp-retrieval: scalable neighbour builder and full-pool embedding plan

Owner: 03. Date: 2026-12-23. Branch: `main` working tree, nothing committed. Owner approval for this work: 2026-12-23
(via 00). Restrictions kept: no full-pool embedding, no model download, source data read-only, nothing published,
no commit. Labels: **Measured**, **Estimate**, **Unverified**.

## Objective

1. Replace the all-pairs S5 (O(N^2) memory; 75 s and 6.4 GB at 11,485 films) with a blocked top-k builder that gives
   identical `rrf-60-bidir` lists, and measure it up to the full pool size.
2. Document equivalence, complexity and the full-pool projection.
3. Write the full-pool embedding execution plan (plan only).

## Files inspected

`.agents/roles/03-nlp-retrieval.md`, `AGENTS.md`, `PROJECT_STATUS.md`, `docs/agents/reports/P2A-00-chief-orchestrator.md`
(gate report section headings, §6-§7), `docs/agents/reports/P2A-03-nlp-retrieval.md`, `docs/agents/FILE_OWNERSHIP.md`
(grep), `experiments/retrieval/p1s/{p1s_lib,s3_embed,s4_bm25,s5_neighbours,selftest,pairs_check}.py`,
`pipelines/corpus/p1/pool_flags.sql`, `pipelines/corpus/p1s/select_sample.py` (norm, flag-db helpers),
`data/corpus/proof-s50000/{manifest.json,pairs.csv}`, `experiments/retrieval/p2a/snapshot_regression.py` (loader only),
head of `docs/research/retrieval/P2A_SNAPSHOT_REGRESSION.md`, git log of `experiments/retrieval/p1s/`.

## Findings

1. **Equivalence: identical.** `s5_blocked.py` reproduces `neighbours.parquet` exactly (all 6 columns, float64
   scores included) on proof-s5000 (250,000 rows), proof-s50000 (574,250) and proof-s50000-2026-12-22 (573,600).
   No differences to document. Selftest passes on the new files. Pair ranks for 4 methods (bm25, dense, rrf_fwd,
   fused_bidir; any rank) equal `pairs_check.py` on 568 of 568 rows for both 2026-12-15 slices. Sample-only remake
   fwd k=50 stays 22/27 and 20/27 (not sfb-v1). **Measured.**
2. **Speed/memory (Measured, shared machine, load average 9-14):**

   | N | Wall | Max RSS | Peak footprint |
   |---|---|---|---|
   | 5,000 | 3.1 s (all-pairs today: 17.2 s) | 1.77 GB | 1.68 GB |
   | 11,485 | 5.0 s (all-pairs: 75.3 s P2A / 93.4 s today) | 2.09 GB (all-pairs 6.37 / 4.32 GB) | 1.98 GB |
   | 100,000 (scale test) | 55.2 s | 6.37 GB | 8.01 GB |
   | 279,624 (scale test) | 377 s: BM25 163 s, dense 133 s, fusion 76 s | 8.36 GB | 13.04 GB |

   Scale tests: BM25 on the **real** 2026-12-15 pool overviews; dense on **synthetic** vectors (real cached vectors +
   noise). Projection for the real full pool: ~6-7 min, ~8.4 GB RSS, ~13 GB footprint (fits 24 GB). Time is still
   O(N^2) (4.22e10 BM25 multiply-adds, 1.6e14 dense flops) with small constants; ~15 min at 430,000 (Estimate).
3. **Bug fixed: vector lookup by tmdb_id only.** `s5_neighbours.load_vecs` took the last cache row per tmdb_id. At
   13:08 today another session embedded the 2026-12-22 sample into the shared cache (now 10 ids have two rows). From
   then on, S5 and `pairs_check.py` on 2026-12-15 slices used the wrong vector for 5 / 10 films. I hit this as a
   failed equivalence check. Fixed to key on (tmdb_id, text_md5). Outputs on disk were built before the append: the
   fixed reference rebuilds both with identical sha256 (Measured). The 2026-12-22 lists are also correct (the blocked
   builder with the fixed loader reproduces them exactly).
4. **Cache safety for the long run.** `s3_embed.py` wrote P1-reused rows outside any lock, and a crash between its
   three renames left a cache that the next run refused to load. Now: one writer per cache dir (`.writer.lock`),
   automatic repair of a half-written chunk (`cache_repair`), NaN/norm check per chunk, per-chunk progress/ETA, and
   `--limit N` for a pilot. Unit-tested.
5. **Source snapshot changed (for 00).** `cinematic.sqlite` is now snapshot 2026-12-22 (1,290,468 films); the
   2026-12-15 file is `cinematic.previous.sqlite` (Measured, `_meta`). `AGENTS.md` still says 2026-12-15. Pool:
   279,624 (2026-12-15) vs 280,123 (2026-12-22) (Measured, 02's work dbs). The full-pool run needs a snapshot decision.
6. **Two 03 sessions at once.** A parallel 03 session (commit e991cfb, `P2A_SNAPSHOT_REGRESSION.md`) runs the same
   `experiments/retrieval/p1s/` scripts and cache. I did not touch its files; I removed my test outputs from its slice
   directory. Its regression script loads vectors by (id, MD5), so the bug above does not affect its comparison
   (read, not re-run).
7. **Embedding plan headline** (`FULL_POOL_EMBEDDING_PLAN.md`): 250,654 films to embed (2026-12-15 pool; 11,513
   already cached, 17,457 reusable from P1, Measured counts); ~81 min at 51.5 films/s, range 75-110 min (Estimate);
   MPS 2.3 GB; cache +1.10 GB, lists 2.24 GB, neighbours ~144 MB; no download. The laptop was on battery (49 %) today:
   the run needs mains power.

## Evidence (commands and output)

From `experiments/retrieval/p1s/`, `P=../../../../cinematic-universe/.venv-embed/bin/python`, `PYTHONDONTWRITEBYTECODE=1`:

```
$P test_s5_blocked.py          -> test_s5_blocked ok: 1256 fused rows compared exactly over 6 toy corpora
$P test_s3_cache.py            -> test_s3_cache ok
SF_SLICE=proof-s5000  $P equiv_check.py   -> proof-s5000: reference (250000, 6), blocked (250000, 6), identical=True
SF_SLICE=proof-s50000 $P equiv_check.py   -> proof-s50000: reference (574250, 6), blocked (574250, 6), identical=True
SF_SLICE=proof-s50000-2026-12-22 $P equiv_check.py -> ... (573600, 6) ... identical=True
SF_SLICE=<slice> SF_NB_FILE=neighbours_blocked.parquet $P selftest.py -> p1s selftest ok (...) for all three
SF_SLICE=<slice> $P pairs_check_lists.py --compare -> compare with pairs_check.py: 568 rows, 0 differ (both 2026-12-15 slices)
shasum -a 256 (reference re-run to scratch with the fixed loader vs files on disk): a821261f… = a821261f… (s5000),
  194caf24… = 194caf24… (s50000)
/usr/bin/time -l $P ../p2b/scale_test.py --n 279624 -> bm25_lists_s 162.7, dense_lists_s 133.1, fuse_s 76.1,
  total_s 373.0; 377.05 real; 8363098112 maximum resident set size; 13036399488 peak memory footprint
$P ../p2b/pool_texts.py [--db ...] -> pool 279624 / 280123, pool_in_cache 11513 / 11518, reusable_from_p1 17457 / 17425,
  to_embed 250654 / 251180, s50000_md5_equal 11485 (2026-12-15)
SF_SLICE=proof-s50000 $P ../p2b/validate_embed.py -> missing 0, nonfinite 0, p1_bit_equal 809/809, ok true
```

Full tables and the per-phase runs: `docs/research/retrieval/S5_BLOCKED_NEIGHBOURS.md`; JSON in
`experiments/retrieval/p2b/results/scale_*.json`.

## Files modified (all in 03-owned paths)

| File | Change |
|---|---|
| `experiments/retrieval/p1s/s5_blocked.py` | new: blocked/streaming builder (dense blocked matmul, BM25 sparse product, tie-exact top-k, list fusion, thread pool) |
| `experiments/retrieval/p1s/test_s5_blocked.py` | new: exact comparison with `rank_matrix`/`fuse_bidir` on toy corpora with ties |
| `experiments/retrieval/p1s/equiv_check.py` | new: column-by-column comparison of two neighbour files |
| `experiments/retrieval/p1s/pairs_check_lists.py` | new: pair check from lists (scales to the full pool) |
| `experiments/retrieval/p1s/test_s3_cache.py` | new: cache append/load/repair/lock tests |
| `experiments/retrieval/p1s/s5_neighbours.py` | `load_vecs(cfg, ids, md5s)` keyed on (id, MD5) (bug fix) |
| `experiments/retrieval/p1s/p1s_lib.py` | cache functions: `cache_writer_lock`, `cache_repair`, `cache_load`, `cache_append` |
| `experiments/retrieval/p1s/s3_embed.py` | uses the cache functions; writer lock; repair; per-chunk NaN/norm check; progress/ETA; `--limit` |
| `experiments/retrieval/p1s/selftest.py` | `SF_NB_FILE` selects the neighbour file to check |
| `experiments/retrieval/p1s/results/s3_runs.jsonl` | +2 lines (no-op s3 runs on proof-s5000/s50000: `new 0`) |
| `experiments/retrieval/p1s/results/pairs_{ranks,summary}_lists_*.csv` | new pair-check outputs |
| `experiments/retrieval/p2b/{pool_texts,scale_test,validate_embed}.py`, `results/` | new |
| `docs/research/retrieval/S5_BLOCKED_NEIGHBOURS.md`, `FULL_POOL_EMBEDDING_PLAN.md` | new |

Data (gitignored): `data/{index,retrieval}/<slice>/neighbours_blocked.{parquet,json}` and `lists_{bm25,dense}.npy`
for proof-s5000 and proof-s50000; `data/retrieval/p2b-scale/<snapshot>/pool_texts.{parquet,json}` (80 MB each);
`data/cache/embed/10eadc5018d5/.writer.lock`. Scale-test list files were deleted. Golden files unchanged
(`git diff --quiet experiments/retrieval/p1s/golden`).

## Tests performed

Unit: `test_s5_blocked.py` (6 toy corpora, 264 rows through the tie fallback), `test_s3_cache.py`. Integration on
real data: equivalence on 3 samples, selftest on 3 samples (reference and blocked files), list-based pair check vs
matrix pair check, determinism across worker counts (1/2/6, repeated), reference rebuild sha256, s3 no-op runs with
the new cache code, `validate_embed.py` static checks on both proof slices.

## Outstanding issues

- Real full-pool vectors not computed (owner approval); S5 full-size timing uses synthetic dense vectors.
- `--reembed` path of `validate_embed.py` not run (needs the GPU and the model; part of the approved run).
- Timings were taken on a shared, loaded machine (load average 9-14) running on battery; an idle run may be faster.
- Bit equality of block vs full matmul measured on Accelerate only.
- 07 should switch its S5 input to the blocked builder output name (`--out neighbours.parquet` writes the same
  file names as before); `neighbours_blocked.json` adds `builder` and `peak_rss_gb` keys.

## Dependencies

- **00:** snapshot decision (2026-12-15 vs 2026-12-22) and `AGENTS.md` source-path text; owner approval for the run
  (plan §8); tell the parallel 03 session about the loader fix and the cache writer lock.
- **02:** full-pool corpus slice `data/corpus/pool-<snapshot>/` (same schema as proof-s50000, with `pairs.csv`).
- **07:** none new; same file names and format.
- **09:** may re-run `equiv_check.py` / `test_s5_blocked.py` for independent verification.

## Completed / Pending / Blocked

- **Completed:** blocked S5 (identical lists on 3 samples, 13-15x faster, full pool size in ~6 min / 8.4 GB);
  loader bug fix; cache hardening for long runs; scale tests at 100K and 279,624; research doc; full-pool embedding
  plan; validator.
- **Pending:** full-pool embedding run and real full-pool S5 (owner approval, 02 corpus, snapshot decision);
  sfb-v1; commit (owner approval).
- **Blocked:** nothing.
