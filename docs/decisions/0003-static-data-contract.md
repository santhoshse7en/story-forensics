# ADR 0003: Static data contract and P1 conflict resolutions

Status: **Accepted by 00** (2026-12-22), pending owner review of P1. Contract detail: `docs/architecture/backend.md`.

## Context
P1 designs from 02, 03, 04, 07, 08 and 10 disagreed on twelve points (`backend.md` §2.1, C1-C12).

## Decision
1. C1-C11 as proposed by 07: 02's `in_pool` (279,624) is canonical; 02's `tier` column decides Story DNA scope;
   content-hashed immutable file names; three-level manifest; `shard = tmdb_id mod 512`; every shard pre-gzipped;
   V1 publishes the pool only; overviews cut at 600 characters with out-of-cut DNA elements dropped and counted;
   25 MB per-file ceiling; k = 50 neighbours for all pool films and precomputed comparisons for the top 20 of
   `dense_dna` films; one optional source-flag byte per neighbour.
2. C12: the 5 MB first-visit ceiling applies to the landing page. The global `cards` file (~5.1 MB, Estimate) loads
   lazily on the first film page or first keystroke and is cached.
3. No `api/` module. Planned modules: `src/storyforensics/{export,storage,jobs}/` (07).

## Consequences
Unchanged shards keep their URL across builds, so repeat visitors re-download only what changed. Any change to these
rules needs the affected owners to agree and a new ADR.
