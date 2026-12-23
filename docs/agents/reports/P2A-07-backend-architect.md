# P2A-07 backend-architect: 50,000-film export (ADR 0005 families, schema 2)

Owner: 07. Date: 2026-12-22. Branch: `main` (working tree, nothing committed, nothing pushed).
Labels: **Measured** (command shown), **Sourced**, **Estimate**, **Unverified**.

## Objective

Export a local, unpublished 50K build under `data/site/<build_id>/` with the ADR 0005 families: title index and
film records for all 50,000 films, neighbours for pool films only, and BM25 over the 40,478 films with overview >= 40.
Shard counts must make per-shard bytes match the full 1.22 M build, and must be build parameters. Measure it and
project the full E1 build. Keep the s5000 behaviour working.

## Files inspected

`.agents/roles/07-backend-architect.md`, `AGENTS.md`, `PROJECT_STATUS.md`, `docs/decisions/0003-*.md`,
`docs/decisions/0005-*.md`, reports `P2A-00`, `P2A-02`, `P2A-03`, `P1S-07`, `docs/data/P2A_CORPUS_S50000.md`,
`docs/architecture/backend.md`, `config/site.toml` (read only), `infra/pages/check_site.py` and `assemble.sh` (read and
run only), `web/js/engine/store.js` and `search.js` (read only, for the reader notes), `experiments/retrieval/p1s/
p1s_lib.py` (scope lines), inputs under `data/corpus/proof-s50000/` and `data/index/proof-s50000/`.

## Files modified

| Path | Change |
|---|---|
| `src/storyforensics/export/build.py` | `Params` (schema, films_mod, nb_mod, bm25_shards, title_cap_bytes); profiles (`proof-s5000` = schema 1, `proof-s50000` = 84/21/160, `FULL_V2` = 2048/512/4096); schema 2 export (all films, pool flag, cards = pool, neighbours = pool, BM25 scope, titles kind, `partition`/`scope` in manifest); denied-string guard on `x` and BM25 terms |
| `src/storyforensics/export/titles.py` (new) | `title_norm_v1`, keys, greedy gzip-capped key-range leaves, `find_leaves` |
| `src/storyforensics/export/jsonfmt.py` | shard functions take a shard count; `shard_width`, `shard_stem` |
| `src/storyforensics/export/validate.py` | I4 scope fix (docs = films with overview >= min chars); golden file per slice (`golden_path`); pool flag; partition checks; E2 withheld counts; T1-T4 title checks |
| `src/storyforensics/export/reader.py` | paths from the kind index (as 08's `store.js`); `title_search`; `in_pool` |
| `src/storyforensics/export/measure.py` | schema-2 extras (per-record bytes, non-pool page, title keystroke, query with result rows) |
| `src/storyforensics/export/__main__.py` | partition overrides `--films-mod --nb-mod --bm25-shards --title-cap` |
| `tests/unit/export/test_export.py` | +8 tests (21 total) |
| `tests/unit/export/golden/title_norm_v1.json` (new) | 35 normalisation cases, film keys, range lookups for 08 |
| `docs/architecture/backend.md` | status line, new §2.8 (schema 2 contract), §5 point 9, note atop §6 |

Data (gitignored): `data/site/2026-12-15-d19561ee-s50000-dirty/`, `data/site/2026-12-15-cc8b7733-s5000-dirty/`,
`data/runs/<both ids>/`. I deleted only my own interim builds from this session. Nothing under `cinematic-universe/`
was written.

## Build

**Build id `2026-12-15-d19561ee-s50000-dirty`**, path `data/site/2026-12-15-d19561ee-s50000-dirty/`
(`public: false`, `test_only: true`). The id is `-dirty` because the worktree has uncommitted files. It changed
once during my run because 10 committed `f2d58ba` (HEAD is part of the id).

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src; PY=../cinematic-universe/.venv-embed/bin/python
$PY -m storyforensics.export all --slice proof-s50000 --allow-test   # S8 -> S9 (+E9) -> S10
$PY -m storyforensics.export measure --slice proof-s50000
/usr/bin/time -l $PY -m storyforensics.export build --slice proof-s50000   # 7.10 s real, 640 MB max RSS
```

## Results at 50,000 films (all Measured, `measure` output unless noted)

Partition: films `mod 84`, neighbours `mod 21`, BM25 160 term shards, title leaves <= 65,536 B gzip.

| Family | Files | Stored bytes | Per shard (stored) | Notes |
|---|---|---|---|---|
| films (50,000 records) | 84 + index | 8,509,733 | mean 101,283; p95 108,107; max 112,404 | 595 records per shard (545-657) |
| titles (70,991 entries) | 24 + index | 1,529,381 | median 65,526; max 65,536 | 1.42 entries per film; 21.52 B per entry |
| neighbours (11,485 lists) | 21 + index | 2,677,535 | ~127 KB | 233.1 B per pool film |
| bm25 (40,478 docs) | 160 + docs + index | 2,476,938 | term shard median 14,374, p95 18,200, max 21,858 | docs file 148,146 (3.66 B/doc); 2.308 B per posting |
| cards (pool, 11,485) | 1 | 173,643 | - | 15.1 B per pool film |
| lookup, audit, manifest | 3 | 44,245 | - | audit 41,357 |
| **Total** | **298** | **15,411,475** | | raw 30,043,577 |

**Film records, gzip bytes per record:** 170.2 mean (shard stored / records); over shards median 170.2, p95 175.0.
Apportioned per record (raw x its shard's ratio): median 154.6, p95 340.5, max 585.1. Raw per record mean 381.7,
p95 764. 02 measured 167.9 B on 596-film id-order chunks (P2A-02); mine is on `mod 84` shards.

**Request costs (stored bytes, cold cache):**

| Action | Files | Bytes |
|---|---|---|
| Pool film page (Jaws 578): manifest, films index + shard, neighbours index + shard, cards, genres | 7 | 421,404 |
| Non-pool film page (2856): manifest, films index + shard | 3 | 100,335 |
| Title keystroke "the godf": titles index + 1 leaf | 2 | 67,049 |
| 3-term BM25 query "shark beach town": index, docs, 3 term shards | 5 | 205,554 |
| ... plus films shards of the top 20 result rows (16 non-pool; 17 distinct shards) | 23 | 1,928,984 |

**Checks.**
- S9: 50K **49/49 pass**, s5000 **44/44 pass** (incl. E9 full re-export byte-identical, G1 golden queries from the
  exported shards). Re-run after the last edit by calling `validate()` on both promoted trees: 49/49, 44/44.
- Cross-process determinism: a fresh `build` of the 50K slice vs the promoted tree, `shasum -a 256` over all 298 files:
  identical.
- s5000 regression: the new s5000 build `2026-12-15-cc8b7733-s5000-dirty` has all **5,119 data files byte-identical**
  to the committed clean build `2026-12-15-8150f71e-s5000` (`find ... ! -path './v1/builds/*' ! -name manifest.json |
  xargs shasum -a 256`, then `diff`). Only the manifest (id, commit, dirty) and the audit file differ.
- Unit tests: `$PY -m unittest tests/unit/export/test_export.py -v` -> **21 tests OK** (the 13 old ones, incl. the
  s5000 golden and tamper tests, plus 8 new: shard width/params, title-norm golden, synthetic leaves with every
  prefix of every key found, 50K manifest/partition, pool vs non-pool films, title search, s50000 golden from shards,
  titles tamper caught by E7/E1/E2).
- `check_site.py --mode test` on `assemble.sh web <50K build> <scratch>/_site50 --noindex` (341 files,
  15,852,621 B): **exit 1, two errors**: `schema_version 2 not in [1]` and `build_id missing or dirty`. With a
  scratch copy of `site.toml` that only adds `2` to `supported_schema` and a `titles` row, the only error left is
  the dirty build id. `config/site.toml` itself was not edited.

**Found in the data.** One overview (film 1859725, outside the pool) contains an IMDb id (`tt36983916`). My E2
check failed on it. The exporter now withholds `x` (sets it to `""`) when the cut overview matches a
`[deny] string_patterns` entry, and drops BM25 terms that match (1 term). Both are counted in the kind indexes.
03's BM25 parquet still holds that term. 02 may want to flag such overviews at corpus level.

## Projection to full E1 (1,219,849 films; 279,624 pool; 987,546 BM25 docs)

BM25 docs: E1 films with overview >= 40 = 1,219,849 - 183,175 (none) - 49,128 (< 40) = 987,546, from 02's band
table (Measured by 02). The sample check: `ov_band` >= 40 equals `len(overview) >= 40` (40,478 both). The
"~1.04 M" in the brief is the all-films count (1,036,958), not E1.

All rows are **Estimate**: measured 50K per-unit bytes x full counts, at full-scale moduli (2,048 / 512 / 4,096).

| Family | Basis (Measured at 50K) | Full bytes | Files | Per file |
|---|---|---|---|---|
| films | 170.2 B/record x 1,219,849 | 207.6 MB | 2,049 | ~101 KB |
| neighbours | 233.1 B/pool film x 279,624 | 65.2 MB | 513 | ~127 KB |
| bm25 term shards | 2.308 B/posting x 24.6 M postings (24.88 postings/doc x 987,546; agrees with 03's Heaps Estimate) | 56.7 MB | 4,096 | ~13.8 KB |
| bm25 docs file | 3.66 B/doc x 987,546 | 3.6 MB | 1 | **3.6 MB, fetched on the first query** |
| titles | 21.52 B/entry x 1.42 entries/film x 1,219,849 | 37.3 MB | ~587 | <= 64 KB |
| cards (pool) | 15.1 B x 279,624 | 4.2 MB | 1 | 4.2 MB |
| indexes, manifest, audit, genres | ~19.5 B/hash; 139 B/audit entry | ~1.2 MB | ~8 | films index ~40 KB, bm25 ~79 KB |
| site code + fonts | assembled `web/` measured 441 KB | 0.4 MB | ~43 | |
| **Total** | | **≈ 376 MB** | **≈ 7,300** | |

Against the limits: 376 MB of 700 MB (54 %), ~7,300 of 10,000 files. Fits, with ≈ 324 MB and ≈ 2,700 files of
headroom for later families (DNA, pairs, vectors, browse). ADR 0005 said ~300-360 MB, ~7,700 files; the difference
is films (207.6 vs ~178 MB, as 02 found) and the title index (587 files, not ~1,000).

Full-scale request costs (**Estimate**): non-pool film page ≈ 144 KB / 3 files; title keystroke ≈ 105-170 KB
(index ~39 KB + 1-2 leaves); cold pool film page ≈ 4.5 MB / 7 files (4.2 MB is cards: C12 still open);
3-term query ≈ **3.7 MB** (docs file 3.6 MB) and ≈ 5.6 MB with 18 result-row films shards.

What is representative and what is not:
- Per-shard bytes for films, neighbours and BM25 term shards and title leaves are at full-scale size (Measured).
- Not representative at 50K: the cards file (174 KB vs 4.2 MB), the BM25 docs file (148 KB vs 3.6 MB) and the kind
  indexes (2-4 KB vs 40-79 KB). Their full sizes above are Estimates.
- Title-range spans (scratch script, Estimate, each sample entry weighted 24.4x): for 2-character queries, 70 % of
  entries sit under prefixes that span more than 2 leaves at full scale ("th" ≈ 53 leaves); for 3 characters 13 %;
  for 4, 8 % ("the " ≈ 49 leaves).

## What 08 must change (reader, `web/`)

1. `SUPPORTED_SCHEMA` -> `[1, 2]`; `MAX_FORMAT.films` -> 3; add `MAX_FORMAT.titles = 1`. Do not hard-code `v1/`
   (store.js already derives paths from the index path and uses `ix.shards` and `String(ix.shards - 1).length`
   padding; that already matches schema 2).
2. **Pool flag:** `inPool = films index pool_tiers.includes(rec.tr)`. Non-pool films: no neighbours (the id is not
   in the neighbours shard; do not treat that as an error), not in cards; show "outside the analysed pool".
   `x` may be `""`: show "no synopsis", not an empty quote.
3. **Title search** from `kinds.titles` (backend.md §2.8): implement `title_norm_v1` exactly (lowercase, U+03C2 ->
   U+03C3, NFKD, remove `\p{M}`, non-`[\p{L}\p{N}]` -> space, collapse, trim); compare strings by **code points**
   (not UTF-16 units) for the leaf binary search; match if any recomputed key starts with the query. Test against
   `tests/unit/export/golden/title_norm_v1.json` (Python 3.14.3, unicodedata 16.0; JS ICU versions may differ on rare
   code points). Suggested: search from 3 characters (2 for CJK/Hangul), read at most 2 leaves, show "keep typing"
   when the range spans more. Cards are no longer a full title list in schema 2.
4. **BM25 result rows:** cards do not contain non-pool films (16 of the top 20 for "shark beach town"). Titles must
   come from the films record. Fetching a films shard per row costs ~1.7-1.9 MB per query (Measured at 50K, same per
   shard at full). Load records only for visible rows, or see proposal B below.
5. `bm25` index `N` is the docs count, not the film count.

## What 10 must change (`infra/`, `config/`)

1. `config/site.toml [deploy] supported_schema = [1, 2]`.
2. Add `[fields] titles = ["id", "t", "ot", "y"]` so `check_site.py` applies an allow-list to `data/v2/titles/*`
   (today it only gets the deny checks; my validator falls back to the films list).
3. `check_site.py` (line 346 after f2d58ba): `is_meta = rel.startswith("v1/builds/")` should accept any `v<N>/builds/`.
4. The `-dirty` rule still blocks any local build (expected; needs a commit and rebuild).
5. `max_total_bytes_test` (50 MB) holds the 50K build (15.9 MB assembled).

## Proposals (need owners; not implemented)

- **A. BM25 docs file (03 + 08 + 07).** At full it is ~3.6 MB on every first query. Option: inline into postings
  `(varint tmdb_id gap, u8 tf, varint dl)` and drop the docs file (BM25 format 2). Measured at 50K (scratch
  script): 4.19 vs 2.31 B per posting, so ≈ 103 MB instead of ≈ 60 MB at full, but a first 3-term query drops from
  ≈ 3.7 MB to ≈ 0.15 MB. Scores are unchanged (exact dl).
- **B. Result-row labels (08 + 00).** A `labels` family `id,t,y,l,p` per `tmdb_id mod films_mod`: 37.85 B/film
  (Measured at mod 84, 22.5 KB per shard) -> ≈ 46 MB and 2,048 more files at full (≈ 9,350 files total: tight
  against 10,000). Cheaper alternative: 08 loads film records only for rows on screen.
- **C. Cards (C12, 00 + 08 + 10).** 4.2 MB on the first pool film page at full. Unchanged by this work.

## Outstanding issues and what I did not check

- No JS reader was run on the 50K build (08). No browser timings (09). No Pages deploy (10).
- Title normalisation agreement between Python and JS is defined by the golden file only; not run in JS.
- The BM25 per-posting bytes at full may be slightly lower (more postings per term). The posting count is a linear
  scale of the 50K docs, so a stratified-sample bias carries over.
- Dirty build ids do not track code edits (P1S-07 problem 3); the 50K partition and title rules are in `export_fp`.
- Leaf `lo` strings are full keys (some long); shortening them would shrink the titles index a little. Not done.
- Ranking of title results is a reference only (exact key, then newest year); 08 owns the UX ranking.

## Completed / Pending / Blocked

- **Completed:** schema 2 export with all four families, parameterised moduli recorded in the manifest; I4 scope fix
  and per-slice golden in `validate.py`; 50K build promoted locally; S9 49/49 (50K) and 44/44 (s5000); E9 and
  cross-process determinism; s5000 data files byte-identical to the committed build; 21 unit tests OK; measurements;
  full E1 projection; `backend.md` §2.8; `check_site.py` run.
- **Pending:** 08 reader changes (above); 10 config/check_site changes (above); decisions on proposals A-C; 02/03 on
  the IMDb-id overview; commit (owner approval); clean rebuild after commit.
- **Blocked:** a passing `check_site.py` needs a clean (committed) build and 10's schema-2 config.

## Dependencies

02 `corpus.parquet` (`in_pool`, `tier`, `overview`, titles, `poster_path`), 03 `bm25/` (`index.json`
`min_overview_chars`), `neighbours.parquet`, golden `bm25_proof_s50000.json`; 10 `config/site.toml`. If any input
changes: rerun `python -m storyforensics.export all --slice proof-s50000 --allow-test`.
