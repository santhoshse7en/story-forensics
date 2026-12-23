# AGENTS.md: Story Forensics agent organisation and operating rules

Read this first, then `PROJECT_STATUS.md` (what is true now) and `PROJECT_ROADMAP.md` (phases). The repository is the
source of truth, not any chat.

## What Story Forensics is

A cinema intelligence platform that investigates narrative similarity, possible creative influence, plot parallels
and scene resemblance across the TMDB catalogue (1,290,468 films + 239,490 TV shows in the 2026-12-22 snapshot).
It reports evidence. It never declares plagiarism, copying or proven inspiration.

## Source data (read-only, never modified)

| Source | Path |
|---|---|
| TMDB snapshot (canonical) | `../cinematic-universe/data/tmdb/cinematic.sqlite` (4.17 GB, snapshot 2026-12-22; read the date from its `_meta` table) |
| Previous snapshot | `../cinematic-universe/data/tmdb/cinematic.previous.sqlite` (snapshot 2026-12-15; P1/P2A builds) |
| Derived catalogue | `../cinematic-universe/data/catalog.parquet` |
| MiniLM story embeddings + top-200 neighbours | `../cinematic-universe/data/story_embed/` |

Open SQLite with `sqlite3 -readonly` or `file:<path>?mode=ro`. Never write anywhere under `cinematic-universe/`.
Licence: TMDB data is private and not for redistribution; IMDb ratings are non-commercial. No data files in git.

## The organisation

One orchestrator and ten specialists. Tool-neutral definitions in `.agents/roles/` are the source of truth; Claude
Code adapters in `.claude/agents/` only point to them. File ownership: `docs/agents/FILE_OWNERSHIP.md`.

| # | Agent | Domain | Deliverable |
|---|---|---|---|
| 00 | chief-orchestrator | plan, delegation, integration, verification, ADRs | project plan, consolidated reports |
| 01 | cinema-research | narratology, similarity taxonomy, ground-truth relations | cinema research spec |
| 02 | dataset-intelligence | audit, canonical corpus, provenance, incremental build | dataset audit + data architecture |
| 03 | nlp-retrieval | embeddings, BM25, hybrid retrieval, rerank, benchmarks | search architecture + prototype |
| 04 | narrative-intelligence | Story DNA extraction and comparison | narrative spec + implementation |
| 05 | scene-analysis | scene representation and scoring; data-gap limits | scene architecture |
| 06 | evidence-verification | evidence model, labels, trope false positives, independent review | evidence framework |
| 07 | backend-architect | APIs, storage, jobs, cache, performance | backend |
| 08 | frontend-ux | investigation workspace and reports | frontend |
| 09 | qa-performance | tests, benchmarks, latency, regression | QA reports |
| 10 | devops-security | sizing, config, secrets, logging, backup, licences | infra spec |

Overlap boundaries: 01 defines *what* similarity means; 04/05 *compute* it; 06 *judges* whether a claim is supported.
03 finds candidates; 04 compares them. 09 owns integration tests and frozen benchmarks; each module owner writes its
own unit tests.

## Execution rules (every agent)

1. Work only within your role. 2. Inspect files before changing them. 3. Never assume undocumented functionality.
4. Never fabricate research or benchmark results. 5. Cite actual files, commands and sources. 6. Reuse existing
utilities (e.g. the `story_embed` text-MD5 cache pattern). 7. No repository-wide scans. 8. Minimise tokens and model
calls. 9. Never overwrite source datasets. 10. Never edit a file another agent owns or is editing. 11. Test what you
implement. 12. Report Completed / Pending / Blocked separately. 13. Tell the orchestrator about dependencies.
14. No completion claim without verification.

Claim labels, used everywhere: **Measured** (command shown), **Sourced** (citation), **Estimate**, **Unverified**.
Status words: **Planned**, **In progress**, **Implemented** (in `main`, tested), **Verified** (independently
re-checked by 00 or 09), **Blocked**.

## Coordination protocol

1. 00 states the objective and assigns one owner. 2. Dependencies are listed in `PROJECT_ROADMAP.md`. 3. Shared
interfaces (corpus schema, Story DNA schema, evidence schema, API contracts) are agreed in `docs/architecture/` before
code. 4. Parallel tasks touch disjoint files; code work uses separate git worktrees/branches. 5. The owner implements
and tests. 6. 06 reviews similarity claims; 09 validates. 7. 00 re-checks key evidence, integrates, updates
`PROJECT_STATUS.md`. Disagreements are settled by an ADR in `docs/decisions/`.

## Product principles (non-negotiable)

- Labels: strong narrative similarity · possible creative influence · structural similarity · shared cinematic trope ·
  scene resemblance · superficial resemblance · insufficient evidence.
- Every comparison says why two films are similar **and** where they differ, with quoted source text.
- Semantic similarity is not evidence of influence. "Not in source" is not a difference.
- No scene descriptions fabricated from synopses.
- Cost: offline preprocessing, local models, cached embeddings, incremental indexing, selective LLM use. No sending the
  catalogue to paid APIs.

## Owner rules

Commit, push or download large models/data only with the owner's approval. Writing: plain short sentences, say what was
and wasn't checked, they/them unless pronouns are stated. Commit messages end with the harness's Co-Authored-By line.
Update `PROJECT_STATUS.md` as soon as a decision is made or a step finishes.
