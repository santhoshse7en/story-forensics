# Project status

Last updated: 2026-12-22 by 00. Phase: **P1 complete; proof slice approved by owner (2026-12-22), runs in a separate session.** P0 approved by the owner.

## Current state
- Organisation: 11 agents defined (`.agents/roles/`, `.claude/agents/`), ownership and ADR 0001 in place.
- P0 deliverables from 01, 02, 03, 06, 10 written; key numbers independently verified by 00.
  Consolidated report: `docs/agents/reports/P0-00-chief-orchestrator.md`.
- No product code. Experiments only in `experiments/retrieval/p0/`. Nothing committed yet.
- Source DB untouched (read-only access only).

## Verified facts (00)
- Films 1,287,230; TV 239,025; snapshot 2026-12-15. Overview ≥ 40 / 150 / 300 chars: 1,036,958 / 717,711 / 359,314.
- Narrative pool (runtime > 40, not adult, not genre 99, overview ≥ 150): 305,122. 77,222 pool films have no genre.
- Existing MiniLM top-200 lists only contain ≥ 25-vote titles; not usable as the retrieval layer.
- Pilot (n = 27): hybrid BM25 + MiniLM beats either alone; cosine can't separate remakes from shared tropes.

## Decisions (owner, 2026-12-22; ADR 0002)
Name final: Story Forensics. Public static site on GitHub Pages, no backend; offline intelligence factory builds all
data. Movies only; `video = 1`, extras and non-narrative entries excluded (reasons kept). Wikipedia conditional on a
licensing assessment. Benchmark Qwen3-Embedding-0.6B + Qwen3-Reranker-0.6B (downloads approved); qwen2.5:7b for
offline extraction. Pilot pairs validated before benchmark use.

## P1 wave 1 results (done 2026-12-22)
- 03 (pilot n = 27, 20,059-film candidate sample, not a benchmark; R@10 re-computed by 00 from
  `experiments/retrieval/p1/results/per_pair_wide.csv`): BM25 0.556, MiniLM 0.519, mpnet 0.593, Qwen3-Embedding
  (instruction) 0.778, RRF BM25+Qwen3 0.815; reranker lifts R@1 0.556 -> 0.630, R@10 unchanged, 2.35 s/query.
  Hard negatives still rank high (e.g. Jaws/Anaconda at 10): scores cannot separate tropes from remakes.
  Hindi/Tamil queries (author-translated): Qwen3 8/9 in top 2, others 0. int8 lossless; <= 256 dims hurts.
  Static sizing: full-pool BM25 17.9 MB (Measured), k=50 neighbours 44.4 MB, recommended site ~153 MB of 1 GB.
  Browser query model >= 567 MB: dense free-text search must be opt-in.
- 01: 33 items resolved; 7 Indian remakes Wikipedia-only; fixes listed in `P1_EVAL_PAIRS.md` section 5.
- 02: pool 279,624 (above). Site subset 8.9 MB (no text) / 40.7 MB (full overview) brotli.
- 04: Story DNA prompt v1 not batch-ready (premise recall 0/10, 9/78 unsupported claims, 0/10 invented endings);
  12.4 s/film.
- 10: deployment (private data repo default) and licensing (owner precedent; 6 owner questions) written.

## P1 wave 2 results (done 2026-12-22)
- 05 scene: catalogue has no scene text (overviews capped at 1,000 chars); scenes only from user-pasted text.
- 06 evidence schema v0.2 (labels L0-L7); blind re-check of Story DNA v1: 88.5 % agreement, κ 0.77 (n = 78);
  influence: I3 possible creative influence, I2 provisional, I1 insufficient evidence.
- 07 build pipeline + static data contract; 12 conflicts settled in ADR 0003; ~310 MB, ~6,170 files (Estimate).
- 08 browser engine + UX; site works with no model; dense search opt-in, desktop-only, from HF Hub.
- 09 benchmark `sfb-v1` spec (300 remake / 300 hard-negative pairs) and acceptance targets.
- 00: `docs/architecture/OVERVIEW.md`, ADR 0003, roadmap P2-P8 revised, consolidated report P1-00.

## Next
Owner review of P1, then the P1 proof slice (5,000-film export + minimal page + private test deploy), then P2.

## Owner decisions needed
1. Full-pool Qwen3 embedding run (~96 min) now, or after P1 sign-off?
2. Download one Qwen3 ONNX file (~567 MB) to measure browser speed and vector agreement?
3. 60,275 films with missing runtime (3,033 Indian-language): keep excluded or add back?
4. Data repo for deploys: private data repo (10's default) or other?
5. TMDB terms: confirm §2.A wording and the ML-use clause (page blocked on this network).
6. Accept 09's targets; name a reference laptop and phone; native Hindi/Tamil reviewers.
7. ~~Approve the proof slice~~ Approved 2026-12-22 (commit d18d63a is the P1 baseline).
