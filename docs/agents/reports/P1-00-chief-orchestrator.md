# P1 consolidated report (00, chief-orchestrator)

Date: 2026-12-22. Phase P1 Architecture. Owner decisions from the P0 review recorded in ADR 0002.

## Deliverables (all written; design only, no product code)
| # | Deliverable | Owner | File |
|---|---|---|---|
| 1 | Final system architecture | 00 | `docs/architecture/OVERVIEW.md` |
| 2 | Static hosting architecture | 10 | `docs/architecture/deployment.md` |
| 3 | Dataset and processing architecture | 02 | `docs/data/P1_DATA_ARCHITECTURE.md` |
| 4 | Model evaluation | 03 | `docs/research/retrieval/P1_MODEL_EVALUATION.md` |
| 5 | Search and retrieval architecture | 03 | `docs/research/retrieval/P1_SEARCH_ARCHITECTURE.md` |
| 6 | Story DNA specification | 04 | `docs/architecture/narrative.md` |
| 7 | Browser-side investigation architecture | 08 | `docs/architecture/frontend.md` |
| 8 | Storage and performance estimates | 03, 07, 00 | `P1_SEARCH_ARCHITECTURE.md` §6, `backend.md`, `OVERVIEW.md` §3 |
| 9 | Licensing and attribution | 10 | `docs/architecture/licensing.md` |
| 10 | Updated roadmap | 00 | `PROJECT_ROADMAP.md` |
| + | Eval pairs, evidence schema, scene, acceptance criteria, build pipeline | 01, 06, 05, 09, 07 | see `OVERVIEW.md` §2 |

## Verified by 00
- R@10 / R@1 per method recomputed from `experiments/retrieval/p1/results/per_pair_wide.csv`: match 03's report
  exactly (BM25 0.556, MiniLM 0.519, mpnet 0.593, Qwen3-inst 0.778, RRF 0.815; reranked R@1 0.630).
- 02's exclusion waterfall sums to 1,287,230; pool 279,624 also reproduced independently by 07.
- Throughput extrapolations re-computed (48.5 docs/s × 279,624 ≈ 96 min; 12.4 s × 37,841 ≈ 130 h).
- GitHub Pages limits checked against GitHub docs. TMDB terms page: blocked by Zscaler; not read.

## Not verified
Browser performance (nothing built), Pages compression and deploy time, full-pool retrieval quality, ONNX vector
agreement, TMDB clause wording, native-speaker check of translated queries.

## Completed / Pending / Blocked
- **Completed:** all P1 documents; ADRs 0002, 0003; roles 07/08/10 updated; ownership table updated.
- **Pending:** owner review; decisions 1-7 in `PROJECT_STATUS.md`; 01's pair fixes applied by 03; Story DNA v2.
- **Blocked:** public launch on TMDB terms confirmation + legal review.

## Files modified by 00 in P1
`PROJECT_STATUS.md`, `PROJECT_ROADMAP.md`, `docs/decisions/0002-*.md`, `docs/decisions/0003-*.md`,
`docs/architecture/OVERVIEW.md`, `docs/agents/FILE_OWNERSHIP.md`, `.agents/roles/{07,08,10}-*.md`,
`.claude/agents/backend-architect.md`, this file.
