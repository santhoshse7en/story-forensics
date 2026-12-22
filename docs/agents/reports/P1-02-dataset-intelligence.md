# P1 report: 02 dataset-intelligence

Date: 2026-12-22. Deliverable: `docs/data/P1_DATA_ARCHITECTURE.md`.

## Objective
Data architecture for the offline factory feeding the static site: movies-only corpus schema, pool with recorded
exclusion reasons and measured counts, tiers, incremental rebuild, site subset with measured sizes, Wikipedia data
model (no download).

## Files inspected
`AGENTS.md`, `PROJECT_STATUS.md`, `docs/decisions/0002-static-site-and-p1-scope.md`, `.agents/roles/02-dataset-intelligence.md`,
`docs/data/P0_DATASET_AUDIT.md`, `docs/agents/FILE_OWNERSHIP.md`, `.gitignore`,
`cinematic-universe/data/story_embed/meta.json`, `cinematic-universe/scripts/model/build_story_embeddings.py` (grep only),
schema of `movies`, `movie_genres`, `movie_keywords`, `keywords`, `genres`, `external_ids`, `crew`, `people`.

## Files modified (all new, all owned by 02)
- `docs/data/P1_DATA_ARCHITECTURE.md`
- `pipelines/corpus/p1/pool_flags.sql`: flag + waterfall SQL; source attached `?mode=ro`, output to a scratch DB
- `pipelines/corpus/p1/site_sample.py`: 10k-film site-subset serialisation and gzip sizing
- this report

## Evidence
```
sqlite3 $S/work.db < pipelines/corpus/p1/pool_flags.sql
sqlite3 $S/work.db "select primary_reason, count(*) from fr group by 1"
1_adult|1  2_video|67380  3_documentary|239130  4_runtime_missing|223701  5_runtime_le_40|350589
6_overview_lt_150|119151  7_boilerplate|596  8_duplicate|109  9_non_narrative_suspect|6949  in_pool|279624
python3 -I pipelines/corpus/p1/site_sample.py $S   -> L0 824629/293225 ... L4 5170049/2285913 (raw/gzip, 10k films)
brotli: node zlib quality 11 -> L0 226672 ... L4 1681448
```
Source DB file size/mtime unchanged (4161826816 bytes, Dec 15 12:13) after all runs.

## Tests performed
- Reproduction: the SQL gives the P0 numbers exactly (305,122; 287,278; 5,263 boilerplate films; 799 duplicate pairs).
- Clean re-run of the saved scripts from the repo root into a fresh scratch dir: identical counts and sizes.
- Rule 9 precision, n = 60: 90.0% (CI 79.9-95.3) strict, 93.3% lenient. Residual non-narratives in the pool,
  n = 60: 5.0% (CI 1.7-13.7). One reader. **Estimate.**
- No unit tests: no product code written.

## Key results
Pool 279,624; Indian-7 17,486. Tiers: dense_dna 37,841, dense 241,783, lexical <= 93,124. Site subset L1 (no text)
8.9 MB brotli for the pool; L3 (full overview) 40.7 MB brotli, 134.4 MB raw.

## Outstanding issues
- 60,275 runtime-unknown films that pass every other rule are excluded (owner/00 decision).
- Rule 9 recall unmeasured; title cues cause the false positives.
- Pages brotli support, TMDB redistribution terms, Wikipedia licence: 10.

## Dependencies
04: Story DNA throughput to size `dense_dna`. 07: shard/manifest contract. 10: licence flags in section 5,
Wikipedia questions in section 6. 00: runtime-unknown decision; promote schema to `docs/architecture/contracts/`.
