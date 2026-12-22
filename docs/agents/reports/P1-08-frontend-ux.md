# P1 report: 08 frontend-ux

Date: 2026-12-22. Phase P1 wave 2.

## Objective
Write `docs/architecture/frontend.md`: browser-side investigation engine and UX flows for the static GitHub Pages
site (ADR 0002): four investigation modes, engine design, browser support, proposed acceptance tests, UX rules.

## Files inspected (read only)
`AGENTS.md`, `PROJECT_STATUS.md`, `.agents/roles/08-frontend-ux.md`, `docs/decisions/0002-static-site-and-p1-scope.md`,
`docs/research/retrieval/P1_SEARCH_ARCHITECTURE.md`, `docs/research/retrieval/P1_MODEL_EVALUATION.md` (§4-7),
`docs/architecture/deployment.md`, `docs/architecture/licensing.md`, `docs/architecture/narrative.md` (§1, §3-7),
`docs/data/P1_DATA_ARCHITECTURE.md` (§3, §5), `docs/research/evidence/P0_EVIDENCE_FRAMEWORK.md` (§1.3, §2, §4),
`docs/agents/FILE_OWNERSHIP.md`, `../cinematic-universe/site/sw.js` (reference only).

## Findings
1. Default site needs no model: title search, precomputed neighbours (k = 50) and English BM25 cover modes A, B, D.
2. Dense search proposed as opt-in, model loaded from the Hugging Face Hub at a pinned revision, hash-checked,
   desktop-only in V1; ONNX runtime self-hosted and loaded only on opt-in. All latency/memory figures Unverified.
3. Gap: licensing allows overviews ≤ 600 chars, but Story DNA spans index the full overview; 33,214 pool films have
   overviews ≥ 600 chars (02, Measured). Spans past the cut cannot be quoted. Needs 04/06/07.
4. Proposed Cache API (service worker) for shards instead of an IndexedDB shard cache, to avoid two copies;
   IndexedDB for saved investigations and the decoded vector buffer.
5. Free text kept in the URL fragment so it is never sent to the server.

## Evidence
`node --version` → v24.13.1 (Measured). All other numbers cited from the input documents with section references.

## Files modified
- `docs/architecture/frontend.md` (new)
- `docs/agents/reports/P1-08-frontend-ux.md` (new)

## Tests performed
None: design only, no code. 16 acceptance tests proposed (frontend.md §3.2) for 09.

## Outstanding issues and dependencies
See frontend.md §6-7. 06 evidence schema and 07 data contract are pending; owner approvals for HF opt-in and the
~0.6 GB ONNX measurement download.

## Completed / Pending / Blocked
- Completed: frontend.md design.
- Pending: alignment with 06 schema and 07 contract; 09 formalising tests; browser compatibility versions checked.
- Blocked: dense measurement (§3.4) on owner download approval; any public data on licensing acceptance.
