# P0 consolidated report (00 chief-orchestrator)

Date: 2026-12-22. Phase P0 Discovery & audit: **complete pending owner review.** No product code written. Nothing
under `cinematic-universe/` modified (all SQL `sqlite3 -readonly`; specialists used TEMP tables only).

## Objective
Map the repository, data, infrastructure and constraints; verify the prior draft audit (`docs/PHASE0_AUDIT.md`);
recommend an architecture and execution plan.

## Organisation set-up (Completed, verified)
- 11 role definitions `.agents/roles/00-10`, 11 Claude adapters `.claude/agents/` (YAML frontmatter parsed for all 11).
- `AGENTS.md`, `CLAUDE.md`, `PROJECT_STATUS.md`, `PROJECT_ROADMAP.md`, `docs/agents/FILE_OWNERSHIP.md`, ADR 0001.
- Controlled orchestration: 5 specialists (01, 02, 03, 06, 10) ran in parallel on disjoint files. No file conflicts
  (`git status` checked). 04, 05, 07, 08, 09 deliberately idle until P1.

## Specialist deliverables
| Agent | Deliverable | Report |
|---|---|---|
| 01 | `docs/research/cinema/P0_RESEARCH_SPEC.md` | `P0-01-cinema-research.md` |
| 02 | `docs/data/P0_DATASET_AUDIT.md` | `P0-02-dataset-intelligence.md` |
| 03 | `docs/research/retrieval/P0_RETRIEVAL_BASELINE.md`, `experiments/retrieval/p0/` | `P0-03-nlp-retrieval.md` |
| 06 | `docs/research/evidence/P0_EVIDENCE_FRAMEWORK.md` | `P0-06-evidence-verification.md` |
| 10 | `docs/architecture/P0_INFRA_ASSESSMENT.md`, `.gitignore` | `P0-10-devops-security.md` |

## Independent verification by 00
| Claim | Source | 00 check | Verdict |
|---|---|---|---|
| 1,287,230 films, 239,025 TV; overview ≥40/150/300 = 1,036,958 / 717,711 / 359,314 | prior audit | SQL | **Verified** |
| Empty overview 198,254 NULL; prior 198,494 = +240 space-only | 02 | SQL: 240 space-only | **Verified** |
| Narrative pool ≥150 chars = 305,122 | 02, 06 | SQL | **Verified** |
| Identical-overview groups in pool 767 / 1,891 films | 06 | SQL | **Verified** |
| 77,222 pool films have no genre row (Documentary filter leaks) | 02 | SQL | **Verified** |
| Same title+year dated groups 20,674 (case-insensitive) | 02 | SQL gives 19,039 case-sensitive; 02's evidence shows both | **Verified** (definition difference) |
| Existing MiniLM neighbours only include ≥25-vote titles (70,607 searchable) | 03 | read `build_story_embeddings.py` vote filter (`db = ... vote_count >= MIN_VOTES`) | **Verified** |
| Pilot R@200 0.889 / MRR 0.347 either-direction; negatives cos 0.45-0.59 | 03 | re-ran `eval_minilm_baseline.py`, identical output | **Verified** (pilot, n=27, author-chosen) |
| Ollama 0.32.3 with `qwen2.5:7b` installed | 10 | `ollama list` | **Verified** |
| `.gitignore` blocks data/models/.env, keeps `.env.example`, `src/`, `config/` | 10 | `git check-ignore` on 6 paths | **Verified** |
| 12 pilot-pair films exist; Ghilli = 2004 (tmdb 63647) | 01 | SQL | **Verified**; titles are ambiguous (CODA 2019/2021, Hera Pheri 1976/2000), so pairs must be pinned by tmdb_id |
| Literature citations, Wikidata property ids, legal cases | 01 | not re-checked | **Unverified by 00** (01 says retrieved via ACL/arXiv/search) |
| Wikipedia plot coverage ~40% (≥500 B) of Wikidata-linked pool | 02 | not re-checked (network sample) | **Estimate**, n=40, obscure-skewed |
| Spoiler rate 6.7%, non-narrative 18.3% | 02 | not re-checked (reading task) | **Estimate**, n=60, one reader; needs second reader |
| Embedding/LLM time estimates | 10 | not re-checked | **Estimate** (extrapolated from MiniLM/mpnet and 6 qwen samples) |

## Key findings
1. **Text is thin.** Avg overview 266 chars; ending/twist revealed in ~7% (est.). TMDB-only supports premise-level
   comparison. Structural similarity and scene resemblance cannot be assigned from it (01, 06 agree).
2. **The pool needs cleaning.** 305,122 films ≥150 chars, but ~18% (est.) are non-stories; 17.9% have no genre.
   Boilerplate: 4,074 texts / 11,573 films. Rule: text shared by ≥3 films = boilerplate; shared by 2 = flag
   "same-source synopsis" (often remakes/adaptations).
3. **The existing neighbour lists can't be reused as the retrieval layer.** They only return ≥25-vote titles (95% of
   films unreachable; kn/bn/mr <1% indexed). Exhaustive search is cheap: 6-9 ms brute force over 416k vectors.
4. **Hybrid helps (pilot).** BM25 + MiniLM RRF: R@10 0.481 / R@50 0.667 vs 0.333 / 0.444 dense-only on the same pool.
5. **Similarity score is not evidence.** Remake cosine 0.46-0.89 overlaps same-trope negatives 0.45-0.59. Element-level
   comparison with rarity weighting and the evidence rules from 06 are required.
6. **Second text source matters most.** Wikipedia plots could cover ~80k pool films (est., CI 54-114k), CC BY-SA.
7. **Everything runs locally.** M4 Pro 24 GB, 147 GB free, MPS works, FTS5 works (5-12 s build), qwen2.5:7b ~4.1 s/film.
   No multilingual embedding model or reranker is cached; downloads need owner approval and a Zscaler CA bundle.

## Recommended architecture (for P1 to confirm by ADRs)
```
cinematic.sqlite (read-only) ──build──> story-forensics/data/builds/<id>/  (+ current symlink for rollback)
  corpus.parquet   canonical records, provenance (snapshot, field, md5, build id), quality flags
  fts.sqlite       FTS5 BM25 over pool overviews (+ titles)
  dense/           exhaustive float16 matrix, cached by text md5; MiniLM baseline → mpnet → multilingual (approval)
  elements/        Story DNA via local qwen2.5:7b, versioned prompt; tier A (~34k) first, offline
  [P2+] wiki_plots/ Wikipedia Plot sections from dump, CC BY-SA, revision ids
Query: text → lang detect → Story DNA extraction (local LLM)
  → candidates: BM25 ∪ dense (both directions) ∪ metadata, RRF → ~200
  → element comparison + IDF/rarity weighting + trope catalogue (06)
  → optional cross-encoder rerank (approval) → label per 06 rules (influence only with external documented link)
  → report: similarities + differences + not-in-source, quoted spans, provenance
Serve: local FastAPI + web workspace; cache by input hash. Local-only until licence review.
```

## Execution plan
- **P1 (next, design only, ~1 session):** ADRs for corpus schema (02), retrieval (03), Story DNA schema (04), evidence
  schema + label rules (06), scene limits (05), API contract (07), investigation UI flow (08), benchmark spec (09,
  from 01's Wikidata P144/P4969 pairs pinned by tmdb_id + hard negatives). 00 integrates.
- **P2:** corpus build with non-narrative and boilerplate rules, tests, incremental rebuild.
- **P3:** exhaustive hybrid retrieval benchmarked against the MiniLM baseline.
- **P4-P8** as in `PROJECT_ROADMAP.md`.

## Owner decisions needed (blocking P1 choices)
1. TV in scope? (recommend: no for MVP)
2. Include `video=1` films? (pool 431,845 → 406,429 without)
3. Approve Wikipedia (enwiki dump, ~20+ GB download, CC BY-SA) as second text source?
4. Approve model downloads: one multilingual embedding model + one reranker (~0.5-2.3 GB, sizes to confirm).
5. Local LLM: keep qwen2.5:7b (installed) for extraction?
6. Private/local use only, or a public product later (licence review)?
7. Product name: Story Forensics (this repo) vs CineTrace (`../cinetrace/`, same draft audit). Retire one.
8. Review 01's pilot pair list (20 remakes, 3 influence cases, 10 hard negatives).

## Outstanding issues
Second reader for spoiler/non-narrative sample · test `non_narrative_suspect` rule · re-verify 01 citations and the
10 hard negatives against Wikidata · confirm model sizes on model cards · Zscaler + HF download path untested.

## Files modified by 00
`AGENTS.md`, `CLAUDE.md`, `PROJECT_STATUS.md`, `PROJECT_ROADMAP.md`, `.agents/roles/*`, `.claude/agents/*`,
`docs/agents/FILE_OWNERSHIP.md`, `docs/decisions/0001-*.md`, initial `.gitignore` (since rewritten by 10), this file.
