# Story Forensics: system architecture (P1)

Status: **Proposed for owner review** (2026-12-22, 00). Basis: ADR 0002, ADR 0003 and the P1 documents linked below.
Labels: **Measured**, **Sourced**, **Estimate**, **Unverified**, as in `AGENTS.md`.

## 1. Shape

Two systems, never coupled at runtime.

```
 OFFLINE INTELLIGENCE FACTORY (owner's Mac, 24 GiB, MPS)            PUBLIC SITE (GitHub Pages, static)
 ─────────────────────────────────────────────────────            ──────────────────────────────────
 cinematic-universe/cinematic.sqlite  (read-only)                  web/ app shell (HTML/CSS/JS, ~2 MB)
        │                                                          data/manifest.json  (no-cache)
        ▼                                                          data/v1/<kind>/<shard>.<hash>.gz
 corpus (movies only, pool + exclusion reasons)                            │
        ▼                                                                  ▼
 Qwen3-Embedding-0.6B vectors ─► k=50 neighbour lists       Visitor's browser (Web Worker):
 BM25 index (term shards)                                     • films like film X  (precomputed)
 Story DNA (qwen2.5:7b, Ollama)                               • synopsis search    (BM25 shards)
 evidence precompute (top-20 pairs, dense_dna tier)           • opt-in dense search (model from HF Hub)
        ▼                                                     • comparison report  (Story DNA + evidence)
 validate (allow-list, sizes, hashes) ─► export data/site/    Cache API (shards) · IndexedDB (saved work)
        │
        └─► private data repo ─► manual GitHub Actions deploy ─► Pages
```

The site works fully without any model. Nothing on the site calls a server we run. The only optional third party is
the Hugging Face Hub, for visitors who switch dense search on.

## 2. Components and owners

| Component | Owner | Design doc |
|---|---|---|
| Corpus, pool, tiers, incremental rebuild, site subset | 02 | `docs/data/P1_DATA_ARCHITECTURE.md` |
| Retrieval models, BM25, neighbours, static index sizing | 03 | `docs/research/retrieval/P1_MODEL_EVALUATION.md`, `P1_SEARCH_ARCHITECTURE.md` |
| Story DNA schema, extraction, comparison | 04 | `docs/architecture/narrative.md`, `prompts/narrative/story_dna_v1.md` |
| Scene comparison (user-supplied text only) | 05 | `docs/architecture/scene.md` |
| Evidence schema, labels L0-L7, independent review | 06 | `docs/research/evidence/P1_EVIDENCE_SCHEMA.md` |
| Build pipeline, static data contract, validation | 07 | `docs/architecture/backend.md` |
| Browser engine and investigation UX | 08 | `docs/architecture/frontend.md` |
| Benchmark `sfb-v1`, acceptance criteria, test plan | 09 | `docs/qa/P1_ACCEPTANCE_CRITERIA.md` |
| Deployment, budgets, licensing | 10 | `docs/architecture/deployment.md`, `licensing.md` |
| Evaluation pairs | 01 | `docs/research/cinema/P1_EVAL_PAIRS.md` |

## 3. Key numbers

| Item | Value | Label |
|---|---|---|
| Films in snapshot | 1,287,230 | Measured (P0, 00) |
| Comparison pool (movies, all exclusion rules) | 279,624 | Measured (02; reproduced by 07) |
| Pool films in hi/ta/te/ml/kn/bn/mr | 17,486 | Measured (02) |
| Story DNA tier (`dense_dna`) | 37,841 | Measured (02) |
| Pilot R@10, either direction, n = 27, 20,059-film sample: MiniLM / BM25 / Qwen3 / BM25+Qwen3 | 0.519 / 0.556 / 0.778 / 0.815 | Measured (03; recomputed by 00 from `per_pair_wide.csv`). Not a benchmark. |
| Qwen3 embedding throughput, MPS bf16 | 48.5 docs/s → ~96 min for the pool | Measured / Estimate |
| Story DNA v1 latency | 12.4 s/film → ~130 h for `dense_dna` | Measured / Estimate (scaled to 37,841) |
| Story DNA v1 element support (78 elements, 2 readers) | agreement 88.5 %, κ 0.77; 7-9 unsupported | Measured (04, 06) |
| Published data, recommended configuration | ~153 MB (03) to ~310 MB with DNA and pairs (07) | Estimate |
| Published file count | ~6,170 | Estimate (07) |
| Bytes fetched per BM25 query | 55-218 KB | Measured (03, full pool) |
| Browser query model (opt-in) | ≥ 567 MB | Sourced (HF file listing) |
| Pages limits | 1 GB site, 100 GB/month soft, 10 min deploy | Sourced (GitHub docs) |

## 4. Decisions taken in P1 (ADR 0003)
Data contract conflicts C1-C12 from `backend.md` §2.1 are settled as 07 proposed, with C12 resolved as: the 5 MB
first-visit ceiling covers the landing page; the ~5.1 MB `cards` file loads on first film page or first keystroke.
Overviews are published cut at 600 characters (if the owner confirms licensing); Story DNA elements whose quote ends
past the cut are dropped at export and counted. Dense free-text search is opt-in, desktop-only in V1, model from the
HF Hub at a pinned revision.

## 5. Known limits (documented, not hidden)
- **Scores cannot separate remakes from shared tropes.** Hard negatives rank in the top 10 (Jaws/Anaconda at 10).
  Labels come from 06's evidence rules, never from a score threshold.
- **Remake recall is not influence detection.** Influence cases are few (3 pilot, 1 Indian Wikidata link) and judged
  case by case.
- **TMDB overviews rarely contain endings or scenes.** No scene comparison for catalogue films; only for text a
  visitor pastes on both sides.
- **Story DNA v1 is not batch-ready** (premise recall 0/10). Prompt v2 must pass 09's gate first.
- **No server means no submitted-story history, accounts or shared investigations** beyond what the visitor saves in
  their own browser.
- **Licensing:** TMDB clause wording (§2.A, ML use) unverified on this network; public launch also needs a legal
  review. Images are not used in V1.

## 6. Not yet measured
Real-browser load time and latency; ONNX vs PyTorch vector agreement; whether Pages compresses `.json`/binary; deploy
time for ~6,170 files; full-pool retrieval quality; phone memory limits.
