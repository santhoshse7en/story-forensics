# S5 blocked neighbour builder: equivalence, speed, memory, full-pool projection

Owner: 03. Date: 2026-12-23 (P2B). Labels: **Measured** (command in the last section), **Estimate**, **Unverified**.
Code: `experiments/retrieval/p1s/s5_blocked.py`. Reference: `experiments/retrieval/p1s/s5_neighbours.py` (unchanged
method; still used as the oracle).

## Verdict

- `s5_blocked.py` gives **byte-for-byte the same neighbour lists** as the all-pairs builder on all three samples tried:
  proof-s5000 (5,000 films), proof-s50000 (11,485 pool films) and proof-s50000-2026-12-22 (11,472 pool films).
  Every column is equal, including the float64 fused score, `score_u8` and the `src` bits (`DataFrame.equals`).
  **Measured.** There are no differences to explain.
- It builds lists for a **279,624-film pool in 373 s (6.2 min), 8.4 GB max RSS, 13.0 GB peak memory footprint** on
  the M4 Pro. BM25 side uses the real full-pool overviews; the dense side uses **synthetic** vectors. **Measured**
  (other sessions were running; load average 9-14).
- The all-pairs builder cannot run at that size: one N x N float64 matrix is 625 GB and it holds three. **Estimate**
  (arithmetic: 279,624^2 x 8 B).
- Sample-only pair recall is unchanged because the lists are identical (not sfb-v1).

## What changed and why it stays exact

The fusion `rrf-60-bidir` only reads each film's top-1,000 (DEPTH) list per method. The new builder keeps those lists
and never builds an N x N matrix.

| Step | All-pairs (reference) | Blocked (new) | Why the result is the same |
|---|---|---|---|
| Dense scores | `E @ E.T` float32, N x N | `E[block] @ E.T` float32, 1,024 rows at a time, into a reused buffer | Accelerate gives the same bits per element for the block and the full product (Measured: 0 differing elements at 11,485 for blocks of 333, 1,024, 4,096; also with `out=`) |
| BM25 scores | Python loop over postings, per query, terms in sorted order | sparse product `Q[block] @ W` (scipy) | `W` holds the scorer's per-posting term with the same float operations; scipy sums in the order of `Q`'s sorted column indices = sorted term order; `0.0 + x = x`. Docs with no shared term get no entry, which is the reference's "score 0 = not a candidate" |
| Top-1,000 per row | `lexsort((ids, -row))[:1000]` | `torch.topk` picks 1,000; rows with a tie at the 1,000th value fall back to an exact numpy `lexsort` over all tied candidates; picks are ordered by (score desc, column asc) | column order = tmdb_id order (ids are sorted) |
| Fusion | dense N x N `s`, `F = s + s.T`, row top-50 | per block of 1,024 rows: forward entries from the row's own lists, reverse entries from a transposed index (scipy CSR transpose); `s(a->b)`, `s(b->a)`, `F` with the same float expressions; per-row top-50 via the same tie-safe selector | same operands in the same order give the same float64 values; tie order (F desc, tmdb_id asc) kept |
| `src` bits | from the rank matrices | from the four ranks per pair (BM25/dense, forward/reverse) and the forward top-50 set | same definitions |

Blocks run in a thread pool (BLAS, scipy sparsetools and torch release the GIL). Results do not depend on the number
of workers (Measured: workers 1, 2, 6 give identical lists, repeated twice).

Unit test `test_s5_blocked.py` compares lists and fused rows against `p1s_lib.rank_matrix` and `fuse_bidir` on six
random toy corpora with forced ties (duplicate vectors, duplicate texts, a row with no BM25 match, N smaller than
DEPTH). 1,256 fused rows equal, floats included; 264 rows went through the tie fallback.

int8 and fp16 dense scores were not used: they change cosine values, so lists would differ, and the float32 product is
not the bottleneck (dense phase 105-133 s at full size).

## Equivalence results (Measured)

| Sample | Films with lists | Rows | Identical (all 6 columns) | `selftest.py` on the new file | Pair ranks vs `pairs_check.py` |
|---|---|---|---|---|---|
| proof-s5000 | 5,000 | 250,000 | yes | ok | 568 of 568 equal (bm25, dense, rrf_fwd, fused_bidir; any rank, not only top 50) |
| proof-s50000 | 11,485 | 574,250 | yes | ok | 568 of 568 equal |
| proof-s50000-2026-12-22 | 11,472 | 573,600 | yes | ok | not run |

Sample-only pair recall (fused_bidir, forward within k = 50; 01 rule-6 copied overviews excluded): remake 22/27 at
proof-s5000 and 20/27 at proof-s50000, the same as P1S/P2A. **Not sfb-v1, not a benchmark.**

## Speed and memory (Measured, M4 Pro 14 cores, 24 GB, macOS; shared machine)

`/usr/bin/time -l`; "footprint" = macOS peak memory footprint (includes compressed memory), the better measure of
memory pressure.

| N films | Builder | BM25 lists | Dense lists | Fusion | Wall | Max RSS | Peak footprint | Load avg at start |
|---|---|---|---|---|---|---|---|---|
| 5,000 | all-pairs (re-run today) | | | | 17.2 s | 1.47 GB | | ~10 |
| 5,000 | blocked | 1.0 s | 0.1 s | 1.2 s | 3.1 s | 1.77 GB | 1.68 GB | ~10 |
| 11,485 | all-pairs (P2A, 2026-12-22) | 54.4 s | rank 11.7 s | 7.5 s | 75.3 s | 6.37 GB | | |
| 11,485 | all-pairs (re-run today) | | | | 93.4 s | 4.32 GB | | ~10 |
| 11,485 | blocked | 1.2 s | 0.2 s | 2.8 s | 5.0 s | 2.09 GB | 1.98 GB | ~10 |
| 100,000 | blocked, scale test | 17.1 s | 9.6 s | 25.7 s | 55.2 s | 6.37 GB | 8.01 GB | 9.0 |
| 279,624 | blocked, scale test | 162.7 s | 133.1 s | 76.1 s | 377.1 s (373.0 build) | 8.36 GB | 13.04 GB | 13.6 |

Scale tests: **BM25 = the real 2026-12-15 pool overviews** (279,624 films; a fixed hash subset for 100K).
**Dense = SYNTHETIC vectors**: the real cached Qwen3 vectors repeated with N(0, 0.02) noise per dimension and
re-normalised (1,024 dims, float32). Dense time depends on N and dimension, not content; tie counts are not realistic.
The fused lists from the scale test are not meaningful neighbours; only time and memory were measured.

Per-phase runs at 279,624 (separate processes, lists saved between phases): BM25 158.2 s / 13.1 GB footprint; dense
105.2 s / 11.2 GB; fusion 74.4 s / 11.6 GB. An earlier untuned run (dense blocks of 2,048 rows, a fresh buffer per
block) took 503 s with a 25.2 GB footprint (above the 24 GB of RAM, so the system compressed memory): this is why
the defaults are 1,024-row dense blocks, reused per-thread buffers, 6 BM25 workers of 256 rows, 2 dense workers.

The all-pairs reference took 17-93 s here versus 13.5-75 s on 2026-12-22 because other sessions were using the CPU;
compare rows within the same load.

## Complexity

| Part | Time | Memory |
|---|---|---|
| Dense | O(N^2 d): 2 x 279,624^2 x 1,024 = 1.6e14 flops, plus one pass over N^2 scores for selection | O(N d) vectors (1.15 GB) + O(workers x block x N) buffers (2 x 1.15 GB) + lists |
| BM25 | O(sum over terms of df^2) multiply-adds: 4.22e10 at the full pool (Measured from the index: 232,927 terms, 8,936,623 postings); plus a pass over N^2 for selection | O(postings) + O(workers x block x N) float64 buffers (6 x 0.57 GB) + lists |
| Fusion | O(N x DEPTH) entries, sorted per block | two lists N x 1,000 int32 (2 x 1.12 GB) + their transposes |

Time is still quadratic in N, with small constants. Rows have ~100,000 BM25 candidates each at the full pool (35 % of
films share at least one term), so inverted-index candidate generation does not cut the BM25 work much; exact
pruning (MaxScore/WAND) could, but is not needed at this size.

## Full-pool projection

| Pool | Time | Max RSS | Footprint | Basis |
|---|---|---|---|---|
| 279,624 (2026-12-15) | ~6-7 min | ~8.4 GB | ~13 GB | Measured with synthetic dense vectors; real vectors should take the same time (same matmul and selection) |
| 280,123 (2026-12-22) | same | same | same | Estimate (0.2 % more films) |
| 430,000 (upper end of the role's range) | ~15 min | ~11 GB | ~18 GB | Estimate: time x (N ratio)^2, memory ~linear |

Disk: `--keep-lists` writes two N x 1,000 int32 arrays (2.24 GB at the full pool); `neighbours.parquet` ≈ 144 MB
(Estimate: 5.9 MB x 279,624 / 11,485).

## Bug found and fixed: vector lookup by tmdb_id only

`s5_neighbours.load_vecs` mapped tmdb_id to the **last** cache row with that id. The cache is shared by slices and
snapshots and is keyed by (tmdb_id, text_md5). At 13:08 on 2026-12-23 another session embedded the 2026-12-22 sample
into the same cache (59 rows; 10 tmdb_ids now have two rows, one per overview text). From then on, S5 and
`pairs_check.py` for the 2026-12-15 slices silently used the newer text's vector for 5 (proof-s5000) / 10
(proof-s50000) films. Fixed: `load_vecs(cfg, ids, md5s)` keys on both. The neighbour files on disk were built before
the append and are correct: the fixed reference rebuilds them with identical sha256 (Measured). The 2026-12-22 lists
were built while the newest row was the right one for that slice; the blocked builder (which uses the fixed loader)
reproduces them exactly (Measured).

## Commands (from `experiments/retrieval/p1s/`, `P=../../../../cinematic-universe/.venv-embed/bin/python`,
`PYTHONDONTWRITEBYTECODE=1`)

```sh
$P test_s5_blocked.py                                    # -> test_s5_blocked ok: 1256 fused rows compared exactly
for S in proof-s5000 proof-s50000 proof-s50000-2026-12-22; do
  SF_SLICE=$S /usr/bin/time -l $P s5_blocked.py --keep-lists   # writes neighbours_blocked.parquet (+ lists)
  SF_SLICE=$S $P equiv_check.py                                # -> identical=True
  SF_SLICE=$S SF_NB_FILE=neighbours_blocked.parquet $P selftest.py
done
SF_SLICE=proof-s50000 $P pairs_check_lists.py --compare  # -> compare with pairs_check.py: 568 rows, 0 differ
# reference rebuilt to scratch with the fixed loader: same sha256 as data/index|retrieval/<slice>/neighbours.parquet
# scale tests (repo root):
$P experiments/retrieval/p2b/pool_texts.py               # read-only extract, data/retrieval/p2b-scale/<snapshot>/
/usr/bin/time -l $P experiments/retrieval/p2b/scale_test.py --n 100000
/usr/bin/time -l $P experiments/retrieval/p2b/scale_test.py --n 279624
for ph in bm25 dense fuse; do /usr/bin/time -l $P experiments/retrieval/p2b/scale_test.py --n 279624 --phase $ph; done
```

Results JSON: `experiments/retrieval/p2b/results/scale_*.json`, `data/retrieval/<slice>/neighbours_blocked.json`.

## Not checked

Real full-pool dense vectors (not computed; owner approval needed). Tie frequency with real vectors at full size
(duplicate overviews give exact ties; the fallback handles them, cost not measured). Other BLAS builds (bit equality
of block vs full product was measured on Accelerate only; on another BLAS, re-run `equiv_check.py`). Runs on an idle
machine.
