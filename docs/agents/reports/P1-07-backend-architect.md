# P1 report: 07 backend-architect

Date: 2026-12-22. Phase P1 wave 2. Design only; no code, no commit.

## Objective
Write `docs/architecture/backend.md`: offline build pipeline (resumable, idempotent, hash-keyed stages), static data
contract (layout, formats, shards, manifest, versioning), pre-export validation, module layout. Role under ADR 0002:
no server.

## Files inspected
`AGENTS.md`, `PROJECT_STATUS.md`, `.agents/roles/07-backend-architect.md`, `docs/decisions/0002-static-site-and-p1-scope.md`,
`docs/data/P1_DATA_ARCHITECTURE.md`, `docs/research/retrieval/P1_SEARCH_ARCHITECTURE.md`, `docs/architecture/narrative.md`
(§1, §4-7), `docs/architecture/deployment.md`, `docs/architecture/licensing.md`, `docs/agents/FILE_OWNERSHIP.md` (grep),
`.gitignore`, `pipelines/corpus/p1/pool_flags.sql` (header), `docs/agents/reports/P1-10-devops-security.md` (format).

## Findings
- 12 conflicts between input docs, each with one proposed answer (backend.md §2.1). Main ones: pool size 279,624
  (02) vs 287,278 (03/04); build-id directories (10) vs content-hashed names (02/03), resolved for hashed names; one
  large manifest (10) vs a small entry manifest + kind indexes + audit file; range blocks (03) vs `tmdb_id mod 512`.
- Range shard keys are very uneven; `mod 512` is even (Measured, below).
- A global titles file (~5.1 MB, Estimate) is needed to render neighbour lists. With the app shell, it goes over 10's
  5 MB first-visit ceiling. 10/08 decide.
- Estimated total published ≈ 310 MB, about 6,170 files. Whether Pages can deploy that many files in 10 minutes is
  Unverified.

## Evidence
`sqlite3 $S/work.db < pipelines/corpus/p1/pool_flags.sql` (scratch dir; source attached `mode=ro`), then
`select primary_reason, count(*) from fr group by 1` gave in_pool 279,624 (matches 02). Shard spread over in-pool
films (min / max / mean films per shard): mod 256 1,022 / 1,191 / 1,092.3; mod 512 471 / 611 / 546.1; mod 1024
223 / 317 / 273.1; range /5000 30 / 2,795 / 743.7; range /2000 7 / 1,366 / 298.1. tmdb_id range 3-1,879,062.

## Files modified
`docs/architecture/backend.md` (new), this report. Nothing else.

## Tests performed
The SQL measurement above only. No code exists, so there was nothing else to test. Size figures are Estimates
scaled from 02/03/04 measurements.

## Outstanding issues / dependencies
03: shard key, `src` byte, score definition. 08: reader contract, `DecompressionStream`. 10: hashed names, manifest
split, titles-file budget, `config/site.toml` allow-list. 04/06: pair schema, k for precomputed pairs. 00: replace
`api/` with `export/` in FILE_OWNERSHIP; assign `config/build.toml`. Owner: licensing acceptance, opt-in dense.

## Completed
backend.md §1-5; shard-spread measurement.

## Pending
Confirmations listed above. Implementation after the ADR.

## Blocked
Nothing blocked for design. Publishing `x`, DNA and pairs is blocked until the owner accepts the licensing document.
