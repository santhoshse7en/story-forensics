# P2A snapshot regression: retrieval on proof-s50000 (2026-12-15) vs proof-s50000-2026-12-22

Owner: 03. Date: 2026-12-23. **Sample-only. NOT sfb-v1, NOT a benchmark.** Every number is **Measured** with the
commands at the end unless marked otherwise. Machine: the owner's Mac (M4 Pro), same session for both builds.

## Verdict

**No retrieval-quality regression found** on the labels we have. On the same 140 labelled pairs, P@10, R@10 and
NDCG@10 of the shipped lists (`rrf-60-bidir`) are equal in both builds; no pair crossed the top-10 or top-50 line in
either direction; the hard negatives sit where they were (still bad: Jaws/Anaconda 3/2, Taken/Commando 9/9);
cross-language results are unchanged; BM25 golden top-5 lists are identical; latency is unchanged.
The labelled set is small (49 strict queries), so "equal" means "no change we can see", not "no change". It also
means nothing improved: the known misses (Drishyam family, Seven Samurai/The Magnificent Seven, Pokiri/Wanted,
Singam/Singham) are still misses.

The neighbour lists themselves did change for most films (only 18 of 11,423 lists are identical in order), almost
always by one swap near the bottom or a reorder. That is expected: BM25 statistics (N, df, avgdl) are corpus-wide,
so 294 swapped sample films and 10 changed pool texts move many ranks a little. List overlap is not a quality
metric.

## What was compared

| | Old | New |
|---|---|---|
| Corpus | `data/corpus/proof-s50000/` (build `2026-12-15-009635ca-s50000-dirty`) | `data/corpus/proof-s50000-2026-12-22/` (build `2026-12-22-1ec7b2b5-s50000-dirty`) |
| Snapshot | 2026-12-15 | 2026-12-22 |
| 03 outputs | `data/retrieval/proof-s50000/` (untouched) | `data/retrieval/proof-s50000-2026-12-22/` |
| Pool films / lists | 11,485 | 11,472 |
| BM25 docs (overview >= 40) | 40,478 (73,240 terms) | 40,472 (73,180 terms) |
| Method | Qwen3-Embedding-0.6B doc side + BM25 tokenizer v1, `rrf-60-bidir`, k = 50, `nb_fp` d5e5820f5a61 | same |

Lists in both builds: 11,423 films. Only old: 62. Only new: 49.

**Pairs.** `pairs.csv` is identical in both samples (179 pairs, same `a, b, relation`; checked by assertion).
142 pairs have both members in the pool in both builds. 2 are excluded by 01 rule 6 (copied overviews: X31 identical,
11239/4380 near-identical). **140 pairs used**: remake 27, remake_candidate 59 (unvalidated), same_source 38,
negative 13, influence 2, influence_contested 1. 37 pairs have a member outside the pool (no list) in both builds.

**Ranks.** Ranks beyond 50 come from the full fused ranking (`pairs_check.py --no-inst`, same code both builds). The
shipped lists were checked to agree with those ranks up to 50 (assertion in the script).

## 1. P@10, R@10, NDCG@10

Relevance (binary), on the pairs above only:
- **strict**: b is relevant to query a if (a, b) is a `remake` pair (01-validated). 49 query films (each member of
  each pair is a query; a film with several remakes has several relevant films).
- **lenient**: `remake` + `remake_candidate` (not validated) + `same_source`. 171 query films.

P@10 = relevant in top 10 / 10; R@10 = relevant in top 10 / relevant; NDCG@10 with gain 1, ideal = min(relevant, 10).
P@10 is a lower bound and small by construction (most queries have one labelled relevant film; unlabelled good
neighbours count as misses). Diff = new - old, mean over queries; 95 % CI = paired bootstrap over queries
(10,000 resamples, seed 20261222).

| Relevance | Method | Metric | Queries | Old | New | Diff | 95 % CI | better / worse / same |
|---|---|---|---|---|---|---|---|---|
| strict | **fused (shipped)** | P@10 | 49 | 0.0735 | 0.0735 | 0 | [0, 0] | 0 / 0 / 49 |
| strict | **fused** | R@10 | 49 | 0.7007 | 0.7007 | 0 | [0, 0] | 0 / 0 / 49 |
| strict | **fused** | NDCG@10 | 49 | 0.5470 | 0.5470 | 0 | [0, 0] | 0 / 0 / 49 |
| strict | dense | NDCG@10 | 49 | 0.4008 | 0.3984 | -0.0024 | [-0.0080, 0.0009] | 1 / 1 / 47 |
| strict | bm25 | NDCG@10 | 49 | 0.4234 | 0.4236 | +0.0001 | [0, 0.0003] | 1 / 0 / 48 |
| lenient | **fused** | P@10 | 171 | 0.0825 | 0.0825 | 0 | [0, 0] | 0 / 0 / 171 |
| lenient | **fused** | R@10 | 171 | 0.5582 | 0.5582 | 0 | [0, 0] | 0 / 0 / 171 |
| lenient | **fused** | NDCG@10 | 171 | 0.4265 | 0.4262 | -0.0003 | [-0.0009, 0.0002] | 1 / 2 / 168 |
| lenient | dense | NDCG@10 | 171 | 0.3708 | 0.3702 | -0.0007 | [-0.0023, 0.0003] | 1 / 1 / 169 |
| lenient | bm25 | NDCG@10 | 171 | 0.3238 | 0.3238 | 0 | [0, 0.0001] | 1 / 0 / 170 |

Dense and BM25 P@10 / R@10 are also unchanged (strict: dense 0.0531 / 0.5306, BM25 0.0612 / 0.5782; lenient: dense
0.0702 / 0.4859, BM25 0.0626 / 0.4081; both builds). The NDCG differences are one-rank moves inside the top 10.
**n is too small for any of these differences to mean anything**; the CIs all include 0.

Pair counts (shipped lists, either direction): remake top 10 18/27, k = 50 20/27; remake_candidate 32/59, 42/59;
same_source 23/38, 30/38 — identical in both builds. Fused ranks changed for 7 remake, 16 remake_candidate,
4 same_source and 6 negative pairs (forward direction), by 1-8 places; **0 pairs crossed rank 10 or 50**.
Remake misses, old -> new (fwd/rev): Seven Samurai/The Magnificent Seven 103/124 -> 105/122; Pokiri/Wanted 189/139
-> 189/136; Singam/Singham 85/120 -> 87/121; Drishyam/Drishya 1,646/2,344 -> 1,643/2,336; Drishyam/Papanasam 93/99
-> 91/101; Drishyam/Drishyam (hi) 821/698 -> 826/701; Drishyam/Dharmayuddhaya 154/141 -> 152/138.

## 2. False positives (hard negatives; a high rank is bad)

Fused rank fwd/rev, old -> new. "-" = no fused score (outside both methods' top 1,000).

| Negative pair | Old | New |
|---|---|---|
| Jaws / Anaconda | **3 / 2** | **3 / 2** |
| Taken / Commando | **9 / 9** | **9 / 9** |
| The Shawshank Redemption / Escape from Alcatraz | **30 / 25** | **29 / 26** |
| Freaky Friday / Your Name. | 68 / 85 | 68 / 86 |
| Air Force One / Non-Stop | 76 / 81 | 77 / 81 |
| The Notebook / Titanic | 101 / 63 | 102 / 64 |
| Dirty Harry / Singham | 235 / 324 | 239 / 329 |
| Gladiator / Braveheart | 302 / 349 | 299 / 347 |
| Die Hard / Air Force One | 1,649 / 1,160 | 1,652 / 1,164 |
| Rocky / Chak De! India; Bourne Identity / Total Recall; Death Wish / Gladiator; The Conjuring / Bhoot | - | - |

Negatives in the shipped top 10: 2 of 13 in both; in k = 50: 3 of 13 in both. Unchanged, and still a known
weakness: scores cannot separate shared tropes from retellings (P1, P1S, P2A).

## 3. Cross-language

**Pairs with an Indian language on at least one side and different languages** (101 of the 140): counts identical.

| Relation | n | either top 10 (old / new) | either k = 50 (old / new) | pairs with any rank change |
|---|---|---|---|---|
| remake | 15 | 9 / 9 | 9 / 9 | 6 |
| remake_candidate | 51 | 26 / 26 | 36 / 36 | 19 |
| same_source | 29 | 16 / 16 | 22 / 22 | 8 |
| negative | 3 | 0 / 0 | 0 / 0 | 1 |
| influence | 2 | 1 / 1 | 1 / 1 | 0 |
| influence_contested | 1 | 0 / 0 | 1 / 1 | 1 |

**Author-made queries from P1** (`experiments/retrieval/p1/crosslang_queries.py`: 17 queries, Hindi/Tamil
translations and paraphrases plus 3 English twins; written by 03, an LLM, not checked by a native speaker). Encoded
once with the local Qwen3 model (no download), scored against each build's pool vectors. Rank of the target film:

| Query side | Lang / kind | n | Old ranks | New ranks |
|---|---|---|---|---|
| instruction | hi translation | 5 | 1, 1, 1, 1, 1 | 1, 1, 1, 1, 1 |
| instruction | ta translation | 4 | 1, 3, 23, 1 | 1, 3, 23, 1 |
| instruction | hi paraphrase | 3 | 1, 30, 5 | 1, 30, 5 |
| instruction | ta paraphrase | 2 | 2, 30 | 2, **29** |
| instruction | en paraphrase | 3 | 1, 4, 1 | 1, 4, 1 |
| plain | hi translation | 5 | 1, 1, 2, 1, 1 | 1, 1, 2, 1, 1 |
| plain | ta translation | 4 | 1, 1, 22, 1 | 1, 1, 22, 1 |
| plain | hi paraphrase | 3 | 1, 19, 25 | 1, 19, **26** |
| plain | ta paraphrase | 2 | 1, 10 | 1, 10 |
| plain | en paraphrase | 3 | 1, 11, 1 | 1, 11, 1 |

33 of 34 top-10 lists are identical. The two one-place moves come from films entering/leaving the sample, not from a
change in the query or target vectors (vectors are text-keyed and the targets' texts did not change).
These numbers are on 11.5 k pool films, not the 20,059-film P1 candidate set, so they differ from P1's.

## 4. Expected top results (BM25 queries)

Golden BM25 queries (`golden/bm25_proof_s50000.json` vs `golden/bm25_proof_s50000_2026_12_22.json`): **all 10 top-5
lists identical in order** (the Hindi and stopword-only queries return nothing in both). Films scored per query move
by a handful (e.g. shark query 3,023 -> 3,004).

Rank of an expected film (03-chosen target; the film the query describes; 3 golden queries + the 3 English
paraphrases of section 3). Full BM25 ranking over the lexical index of each build:

| Query (short) | Expected film | Old | New |
|---|---|---|---|
| great white shark terrorises a small beach town | Jaws (578) | 2 | 2 |
| short-term memory loss hunts the killer of his wife | Memento (77) / Ghajini (69636) | 1 / not scored | 1 / not scored |
| Mafia don's son takes over the family crime business | The Godfather (238) | 12 | **11** |
| poor farmers hire seven warriors ... | Seven Samurai (346) | 1 | 1 |
| newly married couple ... haunted family mansion | 84368 | 1 | 1 |
| gifted but short-tempered surgeon ... alcohol and drugs | 473234 | 98 | **95** |

(Ghajini's overview, unchanged, shares no query token under tokenizer v1: it says "amnesia" and "remember", not "memory".)

## 5. Search latency (same machine, both builds, Python reader)

The new build has not been exported by 07 yet, so browser timings are not possible. Measured instead on 03's
intermediate files with one reader for both builds (term postings in memory, numpy scoring, top 50 by score desc /
tmdb_id asc; its top 5 is checked against both golden files). 500 queries (10 golden + 490 overview prefixes of 12
words from films with the same text in both samples), 5 rounds, build order alternated. Neighbour lookup = binary
search in the sorted `neighbours.parquet` + 50 ids, 1,000 random films x 5 rounds; plus the parquet load.
Other jobs (another agent's Python) were running on the machine during both runs.

| | Run | Old | New |
|---|---|---|---|
| BM25 query, median / p95 (ms) | 1 | 0.256 / 0.577 | 0.257 / 0.566 |
| | 2 | 0.256 / 0.566 | 0.254 / 0.573 |
| Neighbour lookup, median / p95 (µs) | 1 | 1.33 / 1.79 | 1.33 / 1.83 |
| | 2 | 1.46 / 1.92 | 1.46 / 1.87 |
| `neighbours.parquet` load, median (ms) | 1 / 2 | 2.9 / 3.3 | 3.2 / 3.3 |
| BM25 index load (s) | 1 | 0.07 | 0.07 |

No latency difference beyond run-to-run noise (index sizes differ by < 0.2 %). These are not browser numbers; 09
re-measures the site after 07's export.

## 6. Similar-film list overlap (NOT a quality metric)

Per film with a list in both builds (11,423). Overlap says how much the lists moved, not whether they got better.

| Statistic | Jaccard@50 | Jaccard@10 | RBO (p = 0.9, extrapolated, k = 50) |
|---|---|---|---|
| mean | 0.9735 | 0.9708 | 0.9829 |
| 1st percentile | 0.8868 | 0.8182 | 0.7441 |
| 5th percentile | 0.9231 | 0.8182 | 0.9161 |
| 10th / 25th percentile | 0.9608 / 0.9608 | 0.8182 / 1.0 | 0.9606 / 0.9860 |
| median | 0.9608 | 1.0 | 0.9952 |
| min | 0.1364 | 0.1111 | 0.1611 |

- Identical lists (same order): 18. Same set of 50: 5,043. Same set of top 10: 9,652. Same rank-1 neighbour: 11,191.
- Jaccard@50 < 0.9: 144 films; RBO < 0.9: 464 films.
- 2,206 lists contain a film that was not in the old pool (new candidates); their mean RBO is 0.967 vs 0.987 for the
  other 9,217.
- 10 films in both pools have a new overview (`text_md5`); their lists moved most (RBO median 0.54, min 0.16), as
  they should: the film's own text changed. Example ids: 29817, 91751, 150782, 187383, 457420.
- Median Jaccard@50 0.9608 = one film swapped in and one out.

## Build facts for the new slice (Measured)

- Vectors: 11,472 pool films; 11,413 reused from the text-MD5 cache (same tmdb_id and text_md5), 2 reused from the P1
  vectors (same tmdb_id and text_md5), **57 newly embedded** (02 and 00 counted 59 missing from the cache; 2 of
  those were in P1's vector file). Encode 2.4 s (24.2 films/s, one small batch), model load 1.6 s, wall 12.4 s;
  drift check on the 2 reused P1 rows: cosine 1.0. Cache rows 11,485 -> 11,544. No text matched a cached vector
  under a different tmdb_id (checked: 0).
- BM25: N 40,472, avgdl 26.85, 73,180 terms, 1,006,447 postings, build 1.14 s; pool-only variant N 11,472.
- Neighbours: 11,472 x 50 = 573,600 rows; BM25 all-pairs 67.8 s, ranking 15.4 s, fusion 14.0 s, total 97.6 s,
  max RSS 2.56 GB (`/usr/bin/time -l`); re-run 86.5 s.
- `selftest.py`: ok. A third s5 run with the (tmdb_id, text_md5)-keyed vector loader (fixed by the P2B task after my
  cache append) gives the same sha256. Re-run of s4 + s5: all 7 parquet files and the golden file byte-identical (sha256).

## What was not checked

sfb-v1 (not built). Browser latency (no new export yet). Reranker. Instruction-side document vectors. Lists read by
hand beyond the pairs above. Whether the 294 swapped sample films change anything for queries outside the pairs.
Hindi/Tamil query wording (no native speaker).

## Commands

```sh
P=../cinematic-universe/.venv-embed/bin/python; export PYTHONDONTWRITEBYTECODE=1
cd experiments/retrieval/p1s; export SF_SLICE=proof-s50000-2026-12-22
HF_HUB_OFFLINE=1 $P s3_embed.py --side doc   # already_cached 11413, p1_reused 2, new 57
$P s4_bm25.py; /usr/bin/time -l $P s5_neighbours.py; $P selftest.py
$P s4_bm25.py; $P s5_neighbours.py; shasum -a 256 -c run1.sha   # all OK
$P pairs_check.py --no-inst                  # -> results/pairs_ranks_proof-s50000-2026-12-22.csv
cd ../p2a; HF_HUB_OFFLINE=1 $P snapshot_regression.py   # -> results/summary.json + CSVs (run twice)
```
Old-build pair ranks: `experiments/retrieval/p1s/results/pairs_ranks_proof-s50000.csv` (P2A-03 run, old lists
unchanged since). Outputs: `experiments/retrieval/p2a/results/` (`summary.json`, `query_metrics_*.csv`,
`pair_ranks_old_new.csv`, `crosslang_*_old_new.csv`, `list_overlap.csv`).
