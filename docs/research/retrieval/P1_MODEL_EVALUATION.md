# P1 model evaluation (agent 03, nlp-retrieval)

Date: 2026-12-22. Scripts: `experiments/retrieval/p1/`. Small outputs: `experiments/retrieval/p1/results/`. Large
artefacts (vectors, candidate table): `data/p1/` (gitignored, 255 MB). The source DB was opened read-only
(`file:...?mode=ro`). Nothing under `cinematic-universe/` was written.

**This is not a benchmark.** It uses 27 author-chosen positive pairs and 5 same-trope negatives from P0
(`experiments/retrieval/p0/pilot_pairs.py`), plus 13 rows from agent 01's draft list. One pair is worth 0.037 of
recall, so a difference of one or two pairs between methods is noise. The pairs are mostly famous films. Agent 01 is
validating them in `docs/research/cinema/P1_EVAL_PAIRS.md`. Their finding so far: pair 14 (*Män som hatar kvinnor* →
*Dragon Tattoo* 2011) is a same-novel adaptation, not a remake, and 9 of the 62 pilot films have overviews under
150 chars (outside the pool). Per-pair ranks below are keyed by tmdb_id pair so 01 can join them.

## 1. Setup

| Item | Value | Label |
|---|---|---|
| Pool | Movies, runtime > 40, `adult = 0`, `video = 0`, not genre 99, overview ≥ 150 chars: **287,278** films (305,122 before the ADR 0002 `video = 0` rule) | Measured (`build_candidates.py`) |
| Candidate set | Seeded random sample of 20,000 pool films (seed 20261222) + all 62 pilot and negative films = **20,059** films (3 pilot films were already in the sample) | Measured |
| Pilot films outside the pool | 9 of 62 (overview < 150 chars): 320, 670, 966, 1644, 8329, 18079, 47848, 53122, 965606. Kept as candidates anyway. | Measured (`results/candidates_summary.json`) |
| Text embedded | Overview only (no title, genres or keywords) for every method. This is the same text BM25 sees. P0's MiniLM vectors used `Genres + Themes + Story`, so P0 and P1 MiniLM numbers are not comparable. | Design |
| Queries | Each film's own overview, both directions (fwd = original as query, rev = remake as query): 54 queries | Design |
| Ranks | Dense: exact rank over all 20,058 other candidates. BM25 and RRF: rank inside a top-1000 list, "-" if absent. | Design |
| Effect of the 20k sample | Ranks are easier than over the full pool. If distractors are spread evenly, rank r here ≈ rank 14r in the 287k pool, so R@10 here is roughly R@140 pool-wide. P0 full-pool numbers confirm the direction (BM25 fwd R@10 0.370 at 415k vs 0.519 here). | Estimate |

### Models (all Sourced from the cached model cards / HF API, pinned by commit)

| Model | HF revision | Download | Dim | Languages | Licence |
|---|---|---|---|---|---|
| sentence-transformers/all-MiniLM-L6-v2 | `1110a243fdf4706b3f48f1d95db1a4f5529b4d41` (cached before P1) | already cached | 384 | English | apache-2.0 |
| sentence-transformers/all-mpnet-base-v2 | `e8c3b32edf5434bc2275fc9bab85f82640a19130` (cached before P1) | already cached | 768 | English | apache-2.0 |
| Qwen/Qwen3-Embedding-0.6B | `97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3` | **1,207,489,041 B** (model.safetensors 1,191,586,416 B, sha256 `0437e45c…48e23fd`) | 1024, MRL 32-1024 | 100+ | apache-2.0 |
| Qwen/Qwen3-Reranker-0.6B | `e61197ed45024b0ed8a2d74b80b4d909f1255473` | **1,207,488,344 B** (model.safetensors 1,191,588,280 B, sha256 `27cd75a4…c5e65b`) | – | 100+ | apache-2.0 |

Download: `huggingface_hub.snapshot_download(repo, revision=<sha>)` with `SSL_CERT_FILE` and `REQUESTS_CA_BUNDLE`
pointing at `~/.config/certs/ca-with-zscaler.pem`. TLS verification stayed on. It worked through Zscaler: 2 min 21 s
and 2 min 8 s (Measured). All later runs used `HF_HUB_OFFLINE=1`. Sizes are from the HF API `files_metadata` and
`ls -laL` on the snapshot. Licences are from the card YAML (`license: apache-2.0`, line 2 of each README).

**Dtype note.** Both Qwen3 checkpoints are stored in bfloat16 (`config.json` `torch_dtype: bfloat16`), and
sentence-transformers 6.3 loads them as bf16 by default. My first log line called this run "fp32". I corrected
`results/embed_runs.jsonl` and `embed.py`. bf16 output vectors had norms between 0.998 and 1.004, so I re-normalised
them in fp32 and re-ran every downstream step. Results moved by at most one pair (pre/post diff checked).

## 2. Retrieval results on the pilot (Measured: `evaluate.py`, `rerank.py`)

Commands: `python build_candidates.py`, `HF_HUB_OFFLINE=1 python embed.py {minilm,mpnet,qwen3}`,
`python evaluate.py`, `HF_HUB_OFFLINE=1 python rerank.py rrf_bm25+qwen3_inst 50` (run from
`experiments/retrieval/p1/` with `cinematic-universe/.venv-embed/bin/python`). Full table:
`results/pilot_summary.csv`. "either" = best of the two directions for each pair.

| Method | fwd R@10 | rev R@10 | either R@1 | either R@10 | either R@50 | either MRR |
|---|---|---|---|---|---|---|
| BM25 (FTS5, overview, P0 query builder) | 0.519 | 0.556 | 0.370 | 0.556 | 0.852 | 0.434 |
| MiniLM-L6 | 0.407 | 0.519 | 0.407 | 0.519 | 0.704 | 0.442 |
| mpnet-base | 0.370 | 0.593 | 0.296 | 0.593 | 0.741 | 0.394 |
| Qwen3-0.6B, no instruction (symmetric doc-doc) | 0.630 | 0.593 | 0.481 | 0.667 | 0.778 | 0.532 |
| Qwen3-0.6B, task instruction on the query side | 0.667 | 0.593 | 0.481 | 0.778 | 0.889 | 0.570 |
| RRF(BM25, MiniLM) | 0.630 | 0.667 | 0.481 | 0.741 | 0.815 | 0.566 |
| RRF(BM25, mpnet) | 0.630 | 0.741 | 0.519 | 0.741 | 0.852 | 0.597 |
| RRF(BM25, Qwen3 no instr.) | 0.704 | 0.778 | 0.481 | 0.815 | 0.852 | 0.598 |
| **RRF(BM25, Qwen3 instr.)** | **0.741** | **0.741** | 0.556 | **0.815** | **0.889** | 0.642 |
| Qwen3-Reranker-0.6B on RRF(BM25, Qwen3 instr.) top-50 | 0.741 | 0.778 | **0.630** | 0.815 | 0.889 | **0.682** |
| Qwen3-Reranker-0.6B on RRF(BM25, MiniLM) top-50 | 0.704 | 0.778 | 0.630 | 0.778 | 0.815 | 0.686 |

Instruction used: `Given a film plot synopsis, retrieve other films that tell the same or a very similar story`
(documents get no prompt, as the card says). Reranker instruction: `Given a film plot synopsis, judge whether the
document describes the same story, for example a remake or an adaptation of the same film`.

What this shows, on this small sample:

1. **Qwen3-Embedding is the best single dense model here.** Either-direction R@10: 0.778 vs 0.519 (MiniLM) and
   0.593 (mpnet). That is 7 and 5 more pairs out of 27. The instruction adds about 3 pairs at R@10 over no
   instruction (0.778 vs 0.667), but symmetric no-instruction vectors are what precomputed neighbour lists would use.
2. **Hybrid still beats any single method.** RRF(BM25, Qwen3) has fwd R@10 0.741 vs 0.667 for Qwen3 alone and
   0.519 for BM25 alone. BM25 and dense still fail on different pairs (BM25 1/1 on Ghajini and Bodyguard, dense 1/1
   on Oldboy).
3. **mpnet is not worth it.** It is 6× slower than MiniLM and only better in fusion by about 1 pair.
4. **The reranker sharpens the top, but does not add recall.** On the Qwen3 hybrid it raises either-R@1 from 0.556 to
   0.630 (2 pairs) and MRR from 0.642 to 0.682. R@10 and R@50 do not change. It also demotes some true partners:
   pair 25 fwd goes 4 → 35, pair 15 fwd 2 → 15. Positive-pair scores range from −6.7 to +8.5 (median 4.4), so the
   score is not a usable threshold either.
5. **Some pairs no method recovers.** Pair 26 (*Profumo di donna* → *Scent of a Woman*) is missed by every method in
   both directions. Pair 18 (*Pokiri* → *Wanted*) and pair 2 (*Drishyam* ml → hi) are only found far down. P0
   showed why: the TMDB blurbs share the archetype, not the plot details. This is a data limit, not a model limit.

### Per-pair ranks (fwd/rev; `results/per_pair_wide.csv`, Measured)

| # | ids | BM25 | MiniLM | mpnet | Qwen3 | Qwen3 instr. | Qwen3 instr. d256 | RRF BM25+MiniLM | RRF BM25+Qwen3 instr. | + rerank top-50 |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 244049→330421 | 14/8 | 1297/981 | 289/128 | 52/407 | 1/394 | 5/302 | 45/29 | 1/22 | 7/1 |
| 2 | 244049→352173 | -/- | 473/937 | 15/407 | 481/1137 | 208/1522 | 133/1047 | 927/- | 455/- | 455/- |
| 3 | 10775→1422 | 1/1 | 24/13 | 12/10 | 1/1 | 1/1 | 1/1 | 4/2 | 1/1 | 1/1 |
| 4 | 2671→565 | 1/2 | 1/1 | 79/3 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| 5 | 13310→41402 | 151/40 | 18/9 | 1788/623 | 10/5 | 13/4 | 27/9 | 16/3 | 9/4 | 6/1 |
| 6 | 11878→391 | 55/32 | 2/1 | 87/5 | 132/23 | 125/31 | 876/552 | 6/1 | 36/5 | 5/5 |
| 7 | 432139→851783 | 1/1 | 1/1 | 1/1 | 1/1 | 1/2 | 1/1 | 1/1 | 1/1 | 1/1 |
| 8 | 346→966 | 3/9 | 10/1 | 18/9 | 3/3 | 2/1 | 2/7 | 2/2 | 2/1 | 3/6 |
| 9 | 8740→1644 | 9/6 | 193/192 | 725/30 | 2/1 | 2/1 | 20/3 | 6/15 | 3/1 | 3/1 |
| 10 | 1902→1903 | 11/22 | 11/11 | 2/3 | 11/6 | 6/13 | 2/1 | 1/1 | 1/2 | 1/1 |
| 11 | 11838→1970 | -/- | 172/106 | 128/38 | 8/74 | 13/111 | 22/132 | 361/219 | 44/225 | 25/225 |
| 12 | 8329→13812 | 1/1 | 1/1 | 1/2 | 1/1 | 1/1 | 1/3 | 1/1 | 1/1 | 1/1 |
| 13 | 26610→320 | 1/3 | 17/9 | 1/3 | 1/20 | 8/3 | 8/24 | 1/3 | 2/3 | 1/5 |
| 14 | 15472→65754 (same novel, per 01) | 1/1 | 1/1 | 1/1 | 1/1 | 1/2 | 1/2 | 1/1 | 1/1 | 1/1 |
| 15 | 670→87516 | 16/12 | 18/3 | 1/1 | 1/1 | 1/1 | 2/1 | 4/1 | 2/1 | 15/2 |
| 16 | 69636→14070 | 1/1 | 1/2 | 118/27 | 1/4 | 2/5 | 1/2 | 1/1 | 2/1 | 2/1 |
| 17 | 473234→577328 | 1/1 | 4/1 | 13/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| 18 | 23381→22717 | -/- | 1265/1173 | 1133/1809 | 380/138 | 565/290 | 829/323 | -/- | -/587 | -/587 |
| 19 | 158773→73582 | 1/1 | 5/1 | 10/2 | 26/3 | 31/4 | 23/11 | 1/1 | 2/1 | 1/2 |
| 20 | 84368→19025 | 49/31 | 150/32 | 45/5 | 154/39 | 148/11 | 246/6 | 31/5 | 39/6 | 6/13 |
| 21 | 84368→53122 | 183/45 | 11/27 | 190/87 | 75/323 | 28/113 | 18/221 | 11/9 | 29/35 | 24/19 |
| 22 | 77338→440472 | 38/75 | 4287/7743 | 2/5 | 19/12 | 2/67 | 2/264 | 90/160 | 2/16 | 1/1 |
| 23 | 4484→11000 | 2/2 | 1/1 | 1/1 | 1/1 | 1/1 | 1/5 | 1/1 | 1/1 | 1/1 |
| 24 | 11239→4380 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 | 1/1 |
| 25 | 18079→14198 | 9/5 | 109/1383 | 478/1487 | 97/128 | 9/125 | 15/1052 | 12/22 | 4/3 | 35/9 |
| 26 | 47848→9475 | 791/- | 1562/3084 | 273/674 | 1488/758 | 1516/858 | 1595/1518 | -/- | -/- | -/- |
| 27 | 587030→965606 | 30/11 | 16/123 | 67/151 | 1/7 | 1/12 | 2/63 | 3/12 | 3/3 | 1/3 |

Small numbers (1-3) on pairs 7, 16, 17, 19 are partly explained by shared names or titles (01 flags pair 13 in their
numbering, Vikram Vedha, as "easy"). Titles are not indexed, but character names are in the overviews.

## 3. Negatives (Measured: `results/negatives.csv`, `results/extra_pairs.csv`)

Rank of film B when film A is the query (over the 20k candidate set). A small number means the negative looks like a
match.

| Pair (believed unrelated) | BM25 | MiniLM | mpnet | Qwen3 | Qwen3 instr. | RRF BM25+Qwen3 instr. | + rerank top-50 |
|---|---|---|---|---|---|---|---|
| Shawshank / Escape from Alcatraz | 14 | 48 | 6,145 | 1,916 | 4,313 | 48 | 33 |
| Taken / Commando | 950 | 214 | 20 | 15 | 14 | 30 | **11** |
| Die Hard / Air Force One | – | 538 | 424 | 2,837 | 4,138 | – | – |
| Gladiator / Braveheart | 448 | 6,346 | 176 | 2,879 | 6,341 | 887 | – |
| The Notebook / Titanic | 214 | 1,874 | 12,525 | 2,326 | 1,545 | 440 | – |

Agent 01's draft influence (I) and hard-negative (N) rows, fwd/rev. Their 18 films not in my candidate set were
embedded and appended in memory (20,077 candidates):

| 01 id | ids | BM25 | MiniLM | mpnet | Qwen3 | Qwen3 instr. | RRF BM25+Qwen3 instr. |
|---|---|---|---|---|---|---|---|
| I1 Godfather → Nayakan | 238→29971 | -/- | 984/1017 | 820/2603 | 89/920 | 67/597 | 153/1072 |
| I2 Godfather → Sarkar | 238→20968 | -/- | 2884/3362 | 1338/6142 | 4437/5639 | 2038/1724 | -/- |
| I3 Memento → Ghajini (ta) | 77→69636 | 2/2 | 7/4 | 3/17 | 2/10 | 5/12 | 1/4 |
| N1 Death Wish / Gladiator | 13939/98 | -/- | 14819/5804 | 18020/9976 | 13712/5043 | 14972/6476 | -/- |
| N2 Bourne Identity / Total Recall | 2501/861 | -/- | 1819/668 | 4582/2502 | 3110/1894 | 2397/1065 | -/- |
| N3 Shawshank / Escape from Alcatraz | 278/10734 | 14/17 | 48/10 | 6152/75 | 1922/225 | 4321/351 | 48/35 |
| N4 Air Force One / Non-Stop | 9772/225574 | -/- | 1009/367 | 49/210 | 86/151 | 220/178 | 455/362 |
| N5 Titanic / Poseidon Adventure | 597/551 | -/- | 1484/1089 | 25/783 | 50/563 | **5**/433 | 21/827 |
| N6 Rocky / Chak De! India | 1366/14163 | -/- | 2488/6184 | 5333/13531 | 2195/5007 | 1432/5971 | -/- |
| N7 Dirty Harry / Singham | 984/70590 | 596/483 | 307/575 | 903/2501 | 759/1983 | 404/615 | 444/488 |
| N8 Jaws / Anaconda | 578/9360 | 73/46 | 94/83 | 98/106 | **14/16** | **10/10** | **10/4** |
| N9 Freaky Friday / Your Name. | 10330/372058 | 46/27 | 2417/1272 | 1876/1721 | 85/235 | **6**/159 | **6**/19 |
| N10 The Conjuring / Bhoot | 138843/107937 | -/- | 11373/8601 | 1060/1653 | 3743/4643 | 2917/2478 | -/- |

Findings:

- **A better dense model also surfaces tropes more strongly.** Qwen3 ranks the creature-hunt pair (N8) at 10-16 and
  the body-swap pair (N9) at 6. MiniLM ranks them in the hundreds or thousands. The model that best finds remakes is
  also the one that puts shared-trope films near the top. This is the audit's risk 3, now measured. It is exactly why
  retrieval rank must never become a label: 04 and 06 have to separate trope from story.
- **The reranker does not fix this.** It moved Taken/Commando up from 30 to 11. Its score on that negative (−0.1)
  sits inside the range of true pairs (min −6.7).
- **Cosine cannot separate the classes in any model** (`results/cosine_stats.csv`). Qwen3: positives 0.437-0.932,
  median 0.655; negatives 0.359-0.601; 22 of 54 positive query directions score below the highest negative. MiniLM:
  14 of 54; mpnet: 30 of 54.
- **Influence cases are not retrievable from blurbs, except via shared plot devices.** Godfather → Sarkar is at rank
  1,700+ for every method. Memento → Ghajini is top-5, because both overviews describe short-term memory loss.

## 4. Cross-language test (Measured: `crosslang.py`, `results/crosslang.csv`)

Queries are **author-made by agent 03 (an LLM) and not checked by a native speaker**
(`experiments/retrieval/p1/crosslang_queries.py`). There are 9 close translations of English TMDB overviews (5 Hindi,
4 Tamil). There are also 7 name-free paraphrases (3 Hindi, 2 Tamil), each with an English twin. The target is the
film itself in the 20k English candidate set. I wrote the English paraphrases after reading the overviews, so they
share wording (BM25 finds all three at rank 1-3). Treat the English twins as an optimistic control.

| Query set | n | BM25 | MiniLM median rank | mpnet median rank | Qwen3 R@10 / median | Qwen3 instr. R@10 / median |
|---|---|---|---|---|---|---|
| Hindi translation | 5 | no match (different script) | 3,635 | 5,855 | 5/5, median 1 | 5/5, median 1 |
| Tamil translation | 4 | no match | 4,628 | 6,500 | 3/4, median 1 (Vikram Vedha 31) | 3/4, median 2 (Vikram Vedha 44) |
| Hindi paraphrase | 3 | no match | 2,009 | 4,850 | 1/3, median 39 | 2/3, median 9 |
| Tamil paraphrase | 2 | no match | 2,765 | 3,080 | 1/2 (2, 11) | 1/2 (8, 45) |
| English paraphrase (control) | 3 | 3/3 in top-3 | 3 | 2 | 2/3, median 2 | 3/3, median 2 |

The English models fail completely on Hindi and Tamil, as expected. Qwen3 handles translated synopses well and loose
paraphrases partly. The Manichitrathazhu paraphrase is the hardest: ranks 47 (hi) and 11 (ta), and 15 even in English.
Lexical search cannot serve non-English queries at all, because the catalogue text is English.

## 5. Matryoshka truncation and quantisation (Measured: `evaluate.py`)

Qwen3-Embedding supports output dims 32-1024 (card, Sourced). Truncation = first d dims, re-normalised.
int8 = per-dimension min/max scalar quantisation of the documents, calibrated on the 20k candidates; float query.
Binary = sign bit per dimension. "hamming" = binary query and documents. "asym" = float query · (±1) documents.

| Variant (Qwen3 instr. unless stated) | either R@10 | either R@50 | either MRR | Bytes per film |
|---|---|---|---|---|
| fp32, d1024 | 0.778 | 0.889 | 0.570 | 4,096 |
| int8, d1024 | 0.778 | 0.889 | 0.570 | 1,024 |
| binary asym, d1024 | 0.741 | 0.889 | 0.644 | 128 |
| binary hamming, d1024 (no instr.) | 0.667 | 0.741 | 0.483 | 128 |
| d512 | 0.778 | 0.852 | 0.554 | 2,048 fp32 / 512 int8 |
| d256 | 0.704 | 0.852 | 0.508 | 256 int8 |
| int8, d256 | 0.704 | 0.852 | 0.508 | 256 |
| binary asym, d256 | 0.667 | 0.778 | 0.469 | 32 |
| binary hamming, d256 (no instr.) | 0.444 | 0.630 | 0.213 | 32 |
| d128 | 0.593 | 0.815 | 0.465 | 128 int8 |
| d64 | 0.519 | 0.667 | 0.304 | 64 int8 |
| RRF(BM25, d256 int8) | 0.778 | 0.852 | 0.625 | 256 + BM25 |
| MiniLM int8 (384) vs fp32 | 0.556 vs 0.519 | 0.704 vs 0.704 | 0.442 vs 0.442 | 384 |

Does truncation hurt? **Yes, from d256 down.** d512 costs about nothing on this pilot. d256 loses 2 pairs at R@10 and
0.06 MRR. d128 loses 5 pairs. Fusion with BM25 hides most of the d256 loss (0.778 vs 0.815). int8 is lossless here.
Binary with a float query keeps R@10 within 1 pair at d1024. Binary on both sides loses clearly, and badly at d256.
Inference in bf16 vs fp16 weights changed nothing measurable (vectors' min cosine 0.9974; same metrics).

## 6. Cost (Measured on MPS, M4 Pro, batch 32, 20,059 overviews, median 68-69 tokens)

| Model | Inference dtype | docs/s | Peak MPS driver mem | Peak process footprint (`/usr/bin/time -l`) | Full pool 287,278 (Estimate = N / rate) |
|---|---|---|---|---|---|
| MiniLM-L6 | fp32 | 1,589 | 1.10 GB | 2.07 GB | 3.0 min |
| mpnet-base | fp32 | 254 | 3.24 GB | 4.11 GB | 18.9 min |
| Qwen3-Embedding-0.6B | bf16 (default) | 48.5 | 2.30 GB | 3.44 GB | **99 min** |
| " | fp16 | 48.8 | 2.30 GB | 3.33 GB | 98 min |
| " | fp32 (2,048-doc sample) | 47.3 | 3.90 GB | 4.16 GB RSS | 101 min |
| Qwen3-Reranker-0.6B | bf16 | 21.3 pairs/s, **2.35 s per query at k = 50** | 2.33 GB | – | Offline rerank of every pool film's top-50: 287,278 × 50 / 21.3 ≈ 187 h (Estimate) |

Single-query embedding on native CPU (4 threads, fp32, `query_latency.py`): MiniLM 4 ms, Qwen3 119 ms median
(196 ms max). This is a lower bound for in-browser WASM, which was not run. Search cost is negligible at this scale:
exhaustive dense scoring over 20k × 1024 takes 0.5 ms per query, and FTS5 BM25 5.5 ms (Measured, `evaluate.py`).

Vector storage per film (Measured arithmetic, `static_sizing.py`), and for the 287,278-film pool:

| Dim | fp32 | fp16 | int8 | binary |
|---|---|---|---|---|
| 1024 (Qwen3) | 4,096 B · 1,177 MB | 2,048 B · 588 MB | 1,024 B · 294 MB | 128 B · 36.8 MB |
| 768 (mpnet) | 3,072 B · 883 MB | 1,536 B · 441 MB | 768 B · 221 MB | 96 B · 27.6 MB |
| 512 | 2,048 B · 588 MB | 1,024 B · 294 MB | 512 B · 147 MB | 64 B · 18.4 MB |
| 384 (MiniLM) | 1,536 B · 441 MB | 768 B · 221 MB | 384 B · 110 MB | 48 B · 13.8 MB |
| 256 | 1,024 B · 294 MB | 512 B · 147 MB | 256 B · 73.5 MB | 32 B · 9.2 MB |
| 128 | 512 B · 147 MB | 256 B · 73.5 MB | 128 B · 36.8 MB | 16 B · 4.6 MB |

## 7. Recommendation (for 00 to decide; not adopted)

1. **Offline factory: Qwen3-Embedding-0.6B + BM25, RRF fusion.** It is the best pilot result and the only option
   that handles Hindi and Tamil queries. Cost: about 1 h 40 min on MPS for the pool (Estimate), and 294 MB of int8
   vectors with no measured loss. This is a direction, not a verdict, because n = 27.
2. **Precomputed neighbour lists should use symmetric (no-instruction) Qwen3 vectors fused with BM25, in both
   directions.** Direction asymmetry is still large (pair 1: 1 fwd vs 394 rev).
3. **Reranker: keep it optional and offline.** It improves the top-1 but not recall, sometimes demotes true pairs,
   and gives no usable threshold. At 2.35 s per query it is too slow for the whole pool (~187 h). It fits a curated
   subset, for example re-ordering the top-50 of a few thousand featured films (Estimate: 5,000 films ≈ 3.3 h).
4. **Never use a similarity score or rank as evidence.** The best retriever also ranks shared-trope negatives in its
   top-10 (N5, N8, N9).
5. **The next measurement needs 01's validated pairs** (remake, same-source, influence and hard negatives, by
   language and by vote band) and the full pool as candidates. Only lexical indexing was run on the full pool in P1.
