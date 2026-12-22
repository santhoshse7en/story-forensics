# Project roadmap

Phases run in order; inside a phase, tasks without a dependency arrow run in parallel. A phase closes only when its exit
criterion is **Verified** by 00 (and 09 from P2 on) and the owner has reviewed it.

| Phase | Goal | Lead | Contributors | Exit criterion |
|---|---|---|---|---|
| P0 Discovery & audit | Know the repo, data, tech, constraints | 00 | 01, 02, 03, 06, 10 | Consolidated P0 report with verified numbers; owner decisions listed |
| P1 Architecture | Contracts and designs | 00 | all | ADRs accepted: corpus, retrieval, Story DNA, evidence, API, UI flow; benchmark spec |
| P2 Data foundation | Clean versioned corpus | 02 | 07, 09, 10 | `corpus.parquet` with exclusion reasons built reproducibly; build checks pass; incremental diff proven on `cinematic.previous.sqlite` |
| P3 Semantic discovery | Hybrid, multilingual retrieval | 03 | 02, 09 | Frozen `sfb-v1` (09) on the full 279,624 pool: BM25+Qwen3 beats MiniLM on R@10/R@50/MRR with bootstrap CI; neighbours + BM25 shards exported |
| P4 Narrative intelligence | Story DNA + comparison | 04 | 01, 06, 09 | Prompt v2 passes 09's gate on a blind 50-film sample; 06 sign-off; `dense_dna` tier extracted (~130 h GPU) |
| P5 Scene intelligence | Scene comparison on user-supplied text | 05 | 06, 08 | Works client-side; data-gap messages M1-M8 tested |
| P6 Static site | Browser engine, investigation UI, reports | 08, 07 | 06 | End-to-end in three browser engines from a local static build; works without WebGPU; budgets met |
| P7 Verification | Independent quality | 09 | 06 | Benchmarks, false-positive suite, latency and regression reports reproducible |
| P8 Public launch | Deploy, monitor, licence | 10 | 07, 09 | Owner confirms TMDB terms + legal review; private test deploy measured; rollback rehearsed; owner approval |

## Dependency graph

```
P0: 01 research ─┐   02 data audit ─┐   03 retrieval baseline (needs 02 pool def) ─┐   06 evidence ─┐   10 infra ─┐
                 └──────────────────┴──────────────────────────────────────────────┴───────────────┴──────────┴─> 00 consolidated P0
P1: 02 corpus schema ─> 03 index design ─> 07 API contract ─> 08 UI flow
    01 taxonomy ─> 06 label rules ─> 04 Story DNA schema ─> 05 scene schema
    01 ground-truth pairs ─> 09 benchmark spec
P2 ─> P3 ─> P4 ─> P5 ;  P6 can start on mock shards built to ADR 0003; P1 proof slice (below) comes first.
```

## P0 task assignments (2026-12-22)

| Task | Owner | Output | Depends on |
|---|---|---|---|
| Repository + infra discovery, verify prior audit headline numbers | 00 | `docs/agents/reports/P0-00-chief-orchestrator.md` | — |
| Close prior-audit gaps: duplicate groups, twist/spoiler rate, boilerplate, Wikidata→Wikipedia plot coverage estimate | 02 | `docs/data/P0_DATASET_AUDIT.md` | — |
| Similarity methodology + taxonomy + ground-truth relation sources | 01 | `docs/research/cinema/P0_RESEARCH_SPEC.md` | — |
| Baseline quality of existing MiniLM neighbours on known pairs; environment + model options | 03 | `docs/research/retrieval/P0_RETRIEVAL_BASELINE.md` | pair list (self-sourced from Wikidata/DB) |
| Evidence model, label rules, generic-trope false-positive risks | 06 | `docs/research/evidence/P0_EVIDENCE_FRAMEWORK.md` | — |
| Compute/storage/cost, secrets, licences | 10 | `docs/architecture/P0_INFRA_ASSESSMENT.md` | — |

Agents 04, 05, 07, 08, 09 have no P0 work beyond reviewing the consolidated report; they start in P1. This is
deliberate: their designs depend on P0 findings and the owner's decisions.

## P1 task assignments (2026-12-22, after ADR 0002)

Hosting is a static GitHub Pages site fed by an offline intelligence factory (ADR 0002). P1 produces designs,
measured prototypes on small samples, and acceptance criteria. No full-catalogue processing in P1.

Wave 1 (parallel, disjoint files):

| # | Deliverable | Owner | Output |
|---|---|---|---|
| E | Evaluation pairs validated (20 remakes, 3 influence, 10 negatives) + multilingual/Indian expansion candidates | 01 | `docs/research/cinema/P1_EVAL_PAIRS.md` |
| 3 | Dataset and data-processing architecture (movies-only pool, exclusion reasons, export of site subset) | 02 | `docs/data/P1_DATA_ARCHITECTURE.md` |
| 4 | Model evaluation (MiniLM, mpnet, Qwen3-Embedding-0.6B, Qwen3-Reranker-0.6B) | 03 | `docs/research/retrieval/P1_MODEL_EVALUATION.md` |
| 5 | Search and retrieval architecture for static hosting (sizes measured) | 03 | `docs/research/retrieval/P1_SEARCH_ARCHITECTURE.md` |
| 6 | Story DNA specification (schema, extraction prompt, static export form) | 04 | `docs/architecture/narrative.md` |
| 2, 9 | Static hosting architecture; licensing and attribution assessment | 10 | `docs/architecture/deployment.md`, `docs/architecture/licensing.md` |

Wave 2 (after wave 1): 06 evidence schema for static reports + review of 04 · 07 offline build pipeline and static
data contract (`docs/architecture/backend.md`) · 08 browser-side investigation architecture
(`docs/architecture/frontend.md`) · 05 scene scope and data-gap limits (`docs/architecture/scene.md`) · 09 benchmark
spec and acceptance criteria (`docs/qa/P1_ACCEPTANCE_CRITERIA.md`).

Close-out: 00 writes the final system architecture (`docs/architecture/OVERVIEW.md`), storage/performance summary and
the updated roadmap, then re-checks key numbers.

## P1 close-out (2026-12-22)

All ten P1 deliverables written (index: `docs/architecture/OVERVIEW.md`; consolidated report:
`docs/agents/reports/P1-00-chief-orchestrator.md`). Before full-catalogue processing, the owner asked P1 to prove the
architecture works. Proposed **proof slice** (needs owner approval, then P2 starts):
1. 02 + 07: export ~5,000 pool films (incl. all pilot and Indian-language pairs) to the ADR 0003 format.
2. 08: minimal `web/` page that loads those shards: film-to-film neighbours + BM25 search, no model.
3. 10: private test deploy on Pages; measure compression, cache headers, deploy time, real bytes.
4. 09: run 08's acceptance tests on a laptop and a phone.

Result (2026-12-22): steps 1, 2 and 4 (laptop + emulation) done locally; step 3 prepared, not run (owner approval).
Posters added on owner request. New owner scope: explore all films, lazy-loaded; needs an ADR and P2 design
(`backend.md` §6 sizing). Details: `docs/agents/reports/P1S-00-chief-orchestrator.md`.
