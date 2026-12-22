# ADR 0001: Agent organisation, read-only source data, repository layout

Status: **Accepted** (2026-12-22, 00). Layout part: **Proposed**, confirmed in P1.

## Context
Story Forensics starts empty. The data lives in the sibling project `cinematic-universe`, which has its own owners,
frozen artefacts and release rules. An earlier draft audit (`docs/PHASE0_AUDIT.md`, written under the working name
"CineTrace") exists in this repo and in `../cinetrace/` (identical file).

## Decision
1. Eleven agents (00-10) as defined in `.agents/roles/`, with single-owner file paths (`docs/agents/FILE_OWNERSHIP.md`).
2. `cinematic-universe` is a read-only upstream. Story Forensics reads `cinematic.sqlite` through a configured path
   and writes its own build outputs under `story-forensics/data/` (gitignored).
3. Proposed layout: Python package `src/storyforensics/` (data, retrieval, narrative, scene, evidence, api, storage,
   jobs), `pipelines/`, `experiments/`, `benchmarks/`, `tests/{unit,integration,e2e}/`, `web/`, `infra/`, `config/`.
4. `docs/PHASE0_AUDIT.md` is kept unchanged as an input; its claims are re-verified, not inherited.

## Consequences
Story Forensics can't break the live Cinematic Universe site. Snapshot changes upstream require a corpus rebuild,
tracked by snapshot date and text hashes.
