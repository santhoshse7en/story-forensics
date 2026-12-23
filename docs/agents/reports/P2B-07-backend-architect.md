# P2B-07 backend-architect: payload fixes A (BM25 docs file), B (row labels), C (cards)

Owner: 07. Date: 2026-12-23. Branch `main`, working tree. Nothing committed, pushed or published.
Labels: **Measured** (command shown), **Sourced**, **Estimate**, **Unverified**.

## Objective

Owner approval 2026-12-23: fix three payload issues from P2A-07 as one schema-2 format revision, in
`src/storyforensics/export/` (extended, not forked). A: a cold BM25 query must not download a full-catalogue docs
file. B: row titles and posters must not cost a ~100 KB films shard each, and the full E1 build must stay well under
10,000 files. C: the pool film page must not fetch the single cards file. Rebuild the 50K proof under a new build id,
keep the old one, validate, check byte-identical re-export, keep s5000 passing, and measure before and after.
Limits kept: no full export, nothing published, source data read-only, two-branch architecture, 700 MB / 10,000 files.

## Files inspected

Role file, `AGENTS.md`, `PROJECT_STATUS.md` (P2A), reports `P2A-00` (gate report §1-§4, §7.3), `P2A-07`, `P2A-08`,
`P2A-09`, `docs/qa/P2A_50K_RESULTS.md` (F1-F4), `docs/architecture/backend.md` §2.2-2.8 and §6, all of
`src/storyforensics/export/`, `tests/unit/export/test_export.py`, `config/site.toml` and `infra/pages/check_site.py`
(read and run only), `web/ui/views/explore.js` and `investigate.js` (read only: which row fields the UI renders),
03's `data/index/proof-s50000/bm25/` inputs. One read-only query on the source DB: `select max(tmdb_id) from movies`
= 1,887,664.

## Design and why

### A. BM25 format 2: postings carry tmdb_id and doc length; no docs file

Per term: `varint df`, then `df` varint **tmdb_id** gaps, then `df` u8 tf, then `df` varint dl (columns, not
interleaved). Results are tmdb ids directly, and the exact doc length is in each posting, so the docs file (doc id ->
tmdb_id, dl) is gone. Scores are exact and unchanged (G1 golden passes).

Layouts compared (scratch script `bm25_variants.py`, Measured on 03's 50K postings, 1,006,939 postings, gzip -9):

| Layout | B/posting, 160 shards | B/posting, 80 shards |
|---|---|---|
| format 1: doc-id gap + tf (+ separate docs file) | 2.308 | 2.279 |
| tmdb gap + tf + dl, interleaved, real 50K ids | 4.192 | 4.169 |
| tmdb gap + tf + dl, interleaved, full-scale id density | 3.465 | 3.441 |
| **gaps / tfs / dls columns, full-scale id density (chosen)** | 3.252 | **3.227** |
| same, dl folded with a tf>1 flag | 3.214 | 3.191 |

"Full-scale id density": the 50K sample is sparse in tmdb-id space, so its id gaps are ~24x larger than at full
scale. I simulated full-scale gaps as doc-id gap x 1.911 (1,887,664 max id / 987,546 E1 BM25 docs). That is an
**Estimate**; the real 50K build (3.936 B/posting, Measured) is the upper bound. The tf-flag variant saves 1 % and
is harder to read, so I kept plain columns. A quantised length norm would save at most ~0.25 B/posting and lose
exact scores; not worth it.

Shard count: with the docs file gone the term shards grow, so I halved them (full 4,096 -> **2,048**; 50K 160 ->
**80**). A cold 3-term query at full is then ≈ 41 KB index + 3 x 39 KB ≈ 157 KB; at 4,096 shards it would be
≈ 79 KB + 3 x 19 KB ≈ 139 KB for 2,048 more files. The 2,048 files freed pay for labels (B).

### B and C. One `labels` family; cards removed

`labels` format 1: columnar `{"id","t","y","l","p","tr"}` per shard `tmdb_id mod labels_mod`, every film, same
values as the films record (`tr` gives the pool flag via `pool_tiers`). Full scale 2,048 shards (≈ 22.9 KB each),
50K 84 shards (Measured median 22,910 B, so per-shard bytes match full scale). It serves neighbour rows, BM25 rows,
title-result posters, compare picks and the Explore wall. Cards (pool-only, single file) are removed from schema 2,
which fixes C: nothing on any page needs a full-pool file.

Alternatives (scratch `labels_variants.py`, Measured at 50K):

| Option | Bytes | Full E1 (Estimate) | Verdict |
|---|---|---|---|
| labels `t,y,l,p` mod 84 | 37.85 B/film | 46.2 MB, 2,048 files | |
| **labels `t,y,l,p,tr` mod 84 (chosen)** | 38.45 B/film, shard 22.9 KB | 46.9 MB, 2,048 files | pool flag for +0.6 B |
| labels mod 168 (4,096 at full) | 39.70 B/film, shard 11.8 KB | 48.4 MB, +4,096 files | over the file budget |
| pool-only labels `t,y,l` mod 21 (512 at full) | 18.39 B/film, shard 10.0 KB | 5.1 MB, +512 files | option B2 below |
| top-10 labels inline in each neighbour list | ≈ 228 B/list | ≈ 64 MB | no |
| all 50 labels inline in each neighbour list | ≈ 851 B/list | ≈ 238 MB | no |

Random access to ~10-50 labels out of 1.22 M has no locality (neighbours and BM25 hits are spread over all ids), so
bytes per row ≈ shard size. A mod-2,048 family costs ≈ 23 KB per row instead of ≈ 101 KB, and the file count
stays at ≈ 7,294 because BM25 drops 2,048 files.

## Results (Measured at 50K unless marked)

Build **`2026-12-15-c8467f76-s50000-dirty`** (`data/site/`, `public: false`, `test_only: true`). Old build
`2026-12-15-d19561ee-s50000-dirty` kept untouched. Partition: films 84, neighbours 21, bm25 80, labels 84, title cap
65,536.

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src; PY=../cinematic-universe/.venv-embed/bin/python
/usr/bin/time -l $PY -m storyforensics.export all --slice proof-s50000 --allow-test   # 36.4 s, 1.22 GB max RSS (incl. E9 re-export)
$PY -m storyforensics.export measure --slice proof-s50000
# BEFORE on the old tree, same action definitions:
$PY -c "from pathlib import Path; from storyforensics.export.measure import actions; from storyforensics.export.reader import Site; t=Path('data/site/2026-12-15-d19561ee-s50000-dirty'); print(actions(t, Site(t)))"
```

### Actions, cold cache, stored bytes (all data files of the action, incl. manifest and kind indexes)

| Action | Before 50K (d19561ee) | After 50K (c8467f76) | Before full E1 (Estimate) | After full E1 (Estimate) |
|---|---|---|---|---|
| Pool film page, Jaws 578, first 10 neighbour rows titled | 7 files / 421,404 B | 17 / 479,669 | 7 / ≈ 4.50 MB | 17 / ≈ 550 KB |
| ... all 50 rows titled | 7 / 421,404 | 47 / 1,165,939 | 7 / ≈ 4.50 MB | ≈ 56 / ≈ 1.45 MB |
| Non-pool film page, 2856 | 4 / 100,643 | 4 / 100,686 | 4 / ≈ 144 KB | 4 / ≈ 144 KB |
| Explore first screen, data only | 21 / 1,993,618 (cards + 17 films shards for 18 posters; 08 measured 22 / 1,925,281 in Chrome) | 3 / 26,022 (manifest, labels index, labels shard 0: 147 pool tiles) | ≈ 21 / ≈ 6.09 MB | 3 / ≈ 66 KB |
| Title keystroke "the godf" (index + leaf) | 2 / 67,049 | 2 / 67,049 | 2 / ≈ 103 KB | 2 / ≈ 103 KB |
| ... with posters of the top 6 results | 5 / 282,760 | 5 / 116,372 | ≈ 9 / ≈ 751 KB | ≈ 9 / ≈ 280 KB |
| 3-term query "shark beach town", list only | 5 / 205,554 (docs 148,146) | 4 / 164,139 | 5 / ≈ 3.74 MB | 4 / ≈ 157 KB |
| ... plus labels of the first 10 rows | 15 / 1,129,827 | 14 / 373,504 | 16 / ≈ 4.79 MB | 15 / ≈ 426 KB |
| **Total** | 298 files / 15,411,475 B | **301 / 18,651,356 B** | ≈ 7,295 / ≈ 376 MB | **≈ 7,294 / ≈ 438 MB** (upper ≈ 455 MB) |

Read this table with care:
- At 50K the cards file (174 KB) and docs file (148 KB) are small, because they scale with the catalogue. Label,
  films, neighbour and term shards are already full-scale sized. So at 50K the pool page with 10 titled rows got
  **heavier** (+58 KB), and the 50-row page much heavier; at full scale both are far lighter than the 4.2 MB cards
  file. The full-scale columns are the ones that matter.
- 50-row pages: every row costs about one labels shard. 08 should title rows as they come into view (as BM25 rows
  already do), not all 50 at once.
- Explore "after" assumes the wall is one labels shard's pool films (see "08 must change").
- Full-scale per-file inputs (Estimate): films shard 101 KB, neighbours shard 127 KB, labels shard 22.9 KB, term
  shard 38.7 KB (3.227 B x 24.57 M postings / 2,048), films/labels/bm25 index ≈ 40 KB each, neighbours index
  ≈ 10 KB, titles index ≈ 39 KB, title leaf ≤ 64 KB. Expected distinct shards for 50 random ids over 2,048: 49.4.

### Size delta at 50K (Measured)

| Kind | Before | After | Delta |
|---|---|---|---|
| bm25 (shards + docs + index) | 162 files / 2,476,938 | 81 / 3,965,626 | +1,488,688 (term shards 3.936 B/posting; docs file gone) |
| labels | - | 85 / 1,924,295 | +1,924,295 (38.45 B/film) |
| cards | 1 / 173,643 | - | -173,643 |
| films, neighbours, titles, lookup | unchanged bytes | unchanged | 0 |
| audit + manifest | 43,937 | 44,478 | +541 |
| **Total** | 298 / 15,411,475 | 301 / 18,651,356 | **+3,239,881 (+21 %)** |

### Full E1 projection (Estimate; per-unit bytes Measured at 50K)

films 207.6 MB / 2,049 files; neighbours 65.2 MB / 513; bm25 79.3 MB / 2,049 (2,048 shards + index; upper 96.7 MB
at the 50K-measured 3.936 B/posting); labels 46.9 MB / 2,049; titles 37.3 MB / ~588; indexes, manifest, audit,
genres ~1.2 MB / 3; site code + fonts 0.4 MB / ~43. **Total ≈ 438 MB (≤ 455 MB), ≈ 7,294 files.** Before: ≈ 376 MB,
≈ 7,295 files. Headroom: ≈ 262 MB and ≈ 2,700 files under the 700 MB / 10,000-file limits (DNA + pairs + vectors
were sized at ≈ 154 MB and ~1,030 files in backend.md §6.3).

## Checks and tests (Measured)

- S9 on the new 50K build: **54/54 pass** (49 before + 5 new: kinds present, bm25 format/docs file, E1 labels keys,
  L1-L3). Includes G1 golden BM25 queries scored from the format-2 shards, and E9 full re-export byte-identical.
- Cross-process determinism: a fresh `build` of the 50K slice vs the promoted tree, `shasum -a 256` over all 301
  files: identical. Staging copy deleted afterwards.
- Build id moved once: 10 edited `config/site.toml` at 07:40Z, after my first build (`9d570d72`, 07:36Z). The
  build id hashes `site.toml`, so I rebuilt as `c8467f76` (S9 54/54 again). All 299 data files (all files except
  manifest and audit) are byte-identical between the two builds. I then deleted my two interim builds
  (`9d570d72` and the s5000 `ccf5ffa0`) and their `data/runs/` entries. Measurements above come from `9d570d72`; data
  bytes are identical. If 10 edits `site.toml` again, the ids move again (dirty ids, P1S-07 problem 3).
- s5000 (schema 1): new build `2026-12-15-9c54226c-s5000-dirty`, S9 **46/46**; all **5,119 data files
  byte-identical** to the committed clean build `2026-12-15-8150f71e-s5000` (`find . -type f ! -path './v1/builds/*'
  ! -name manifest.json | sort | xargs shasum -a 256`, then `diff`).
- Unit tests: `$PY -m unittest tests/unit/export/test_export.py` -> **26 tests OK** (21 old, updated where the
  partition changed, + 5 new: bm25 v2 round trip and byte layout, labels object, labels vs corpus and films record,
  a cold query reads no docs file and ≤ 3 files, labels tampering caught by E7/E1/L1/L2).
- `check_site.py --mode test` on `assemble.sh web <new build> <scratch> --noindex` (347 files): only error
  `build_id missing or dirty` (expected for a local build), with the real `config/site.toml` and with a scratch copy
  that adds a `labels` row. A scratch labels file with `p = "https://evil.example/x.jpg"` was caught only by the
  size/hash checks, not by a value check (see 10's list).
- 08's suite: `node web/test/run.mjs` (newest build of each slice) now **stops** on the new build: `DataError:
  manifest has no kind cards` (store.js:305). Expected until 08 implements §2.9. On the old builds
  (`node web/test/run.mjs data/site/2026-12-15-8150f71e-s5000 data/site/2026-12-15-d19561ee-s50000-dirty`):
  1088 passed, 0 failed.

## Files modified

| Path | Change |
|---|---|
| `src/storyforensics/export/binfmt.py` | `write_bm25_shard_v2`; `read_bm25_shard` dispatches on header format (2 -> `(df, tmdb ids, tfs, dls)`) |
| `src/storyforensics/export/build.py` | `FORMATS_V2` (bm25 2, labels 1, no cards); `Params.labels_mod`; `FULL_V2` bm25 2,048 + labels 2,048; proof-s50000 bm25 80 + labels 84; `LABEL_KEYS`, `label_of`, `labels_obj`; labels kind; bm25 format 2 without docs file; manifest `kinds.labels`, `scope.labels`, `counts.labels`; schema 1 untouched |
| `src/storyforensics/export/reader.py` | labels kind, `label(id)`; BM25 search for format 1 and 2 |
| `src/storyforensics/export/validate.py` | kinds-present and bm25-format checks; E1 labels allow-list; `labels_checks` L1-L3; E8/I4 for format 2; counts |
| `src/storyforensics/export/measure.py` | layout-aware action lists; new `actions()` (both layouts); labels and postings stats |
| `src/storyforensics/export/__main__.py` | `--labels-mod` |
| `tests/unit/export/test_export.py` | 5 new tests, partition expectations updated |
| `docs/architecture/backend.md` | status line; new §2.9 (the reader contract for 08); open item 10 |

Data (gitignored): `data/site/2026-12-15-c8467f76-s50000-dirty/`, `data/site/2026-12-15-9c54226c-s5000-dirty/`,
`data/runs/<both ids>/`. Scratch scripts (not product code) in the session scratchpad. Nothing under
`cinematic-universe/` was written. I did not edit `PROJECT_STATUS.md` (00's file).

## What 08 must change (`web/`; contract in backend.md §2.9)

1. `store.js`: schema 2 must not require `cards`; require `labels` when `kinds.bm25.format_version >= 2`.
   `MAX_FORMAT.bm25 = 2`, `MAX_FORMAT.labels = 1`. Supporting the P2A layout (cards + bm25 1) as well is optional;
   it exists only in local test builds.
2. BM25 format 2 decoder: per term `df`, `df` varint id gaps (first absolute), `df` u8 tf, `df` varint dl. Results are
   tmdb ids. Do not fetch a docs file. `N` and `avgdl` from the index. Golden: `bm25_proof_s50000.json` (10/10 in
   Python from these shards).
3. Labels reader: shard `id mod shards` from the labels index, path `<dir>/<s zero-padded>.<h16>.json.gz`, binary
   search in `id`, same position in every column. Pool flag: `pool_tiers.includes(tr)`. Cache shards.
4. Use labels for neighbour rows (title rows as they come into view: 10 first), BM25 rows (title, year, language,
   poster, "outside the pool" chip), title-result posters, compare picks. Labels have no `x`, `d`, `g`, `ot`: the
   BM25 row snippet and director need the films record. Suggestion: load it on demand (expand) or only for the top
   few rows. That is a UX decision, and it changes what the evidence rows show first.
5. Explore wall: there is no cards file. Proposed: wall page k = pool films of labels shard k (≈ 136-147 per page,
   titles and posters in one ~23 KB file). Whole-pool language/decade filters and sorting cannot be served from data
   any more; apply them to loaded pages or drop them until a browse family exists (backend.md §6).
6. `web/test/run.mjs`: the default run picks the new build and now fails at manifest check; update the schema-2 tests
   (cards membership checks become labels checks).

## What 10 must change (`config/`, `infra/`; exact)

1. `config/site.toml [fields]`: add `labels = ["id", "t", "y", "l", "p", "tr"]` (today labels files get the deny
   checks only; my validator falls back to these films keys). The `cards` row stays for schema 1.
2. `infra/pages/check_site.py`, the per-kind block near line 457: for `kind == "labels"` (not meta), check every
   non-null element of the `p` array against `[validate] film_p_pattern`, as it does for films records' `p`. Optional:
   arrays of equal length. Today a bad `p` in labels is caught only by the audit hash.
3. `infra/pages/synth_site.py --faithful`: generate the §2.9 layout (labels shards, bm25 format 2 term shards, no
   docs file, no cards) for the next live test. At full E1 shape: ≈ 7,294 files, ≈ 438 MB.
4. No change needed for `supported_schema` (still 2), file-count or size limits.

## Outstanding issues and what I did not check

- No browser run (08 must implement first); no 09 timings; no deploy.
- The full-scale BM25 size uses simulated id gaps (Estimate, ≈ 79 MB; upper bound 97 MB from the real 50K ids).
- 50 titled neighbour rows still cost ≈ 1.45 MB at full (Estimate). **Option B2** (not built): an extra pool-only
  `t,y,l` family mod 512 (+512 files, +5.1 MB) would make it ≈ 100 KB for 10 rows and ≈ 0.5 MB for 50 rows. Needs 00.
- Kind indexes with 2,048 hashes are ≈ 40 KB plain each; a pool page reads three of them (films, labels,
  neighbours). Gzipping kind indexes (backend.md §6.3, ~55 %) is a later format change.
- Explore wall order is "by labels shard", not meaningful to a viewer; a real browse order needs §6's browse family
  and a licensing view on ordering (§6.5).
- The `-dirty` build id still does not track code edits; the new format is in `export_fp` (formats, partition),
  so the id did change.

## Completed / Pending / Blocked

- **Completed:** A (bm25 format 2, no docs file), B (labels kind), C (cards removed) in the exporter; 50K rebuild
  `c8467f76` (S9 54/54, E9 and cross-process byte-identical); s5000 46/46 and 5,119 data files byte-identical; 26
  unit tests OK; before/after measurements and full projection; backend.md §2.9; check_site run.
- **Pending:** 08 reader (above); 10 config/check_site/synth changes (above); 00 decisions on option B2 and on the
  Explore wall without whole-pool filters; 06 review of any new row strings; 09 re-run; commit (owner approval).
- **Blocked:** a passing `check_site.py` needs a clean (committed) build, as before.

## Dependencies

02 `corpus.parquet`; 03 `bm25/{docs,terms,postings}.parquet`, `neighbours.parquet`, golden `bm25_proof_s50000.json`
(unchanged; the browser no longer needs 03's doc ids); 10 `config/site.toml`. Rebuild after any input change:
`python -m storyforensics.export all --slice proof-s50000 --allow-test`.

## Addendum: option B2 `poollabels` (00 decision, 2026-12-23)

**Built.** New kind `poollabels` format 1: columnar `{"id","t","y","l"}` for pool films only, `tmdb_id mod
pool_labels_mod` (21 at 50K, 512 at full, same scaling as neighbours). No `p`: 18.39 vs 39.90 B per pool film
(Measured, `labels_variants.py`), and the neighbour table shows no posters. Contract and the "which kind for which
rows" table: backend.md §2.9.

**Build `2026-12-15-8f9d318f-s50000-dirty`** (323 files, 18,866,622 B). S9 **57/57** (+ E1 poollabels keys, PL1,
PL2). All data files except `v2/poollabels/*` are byte-identical to `c8467f76`. A fresh cross-process build is
byte-identical over all files. s5000 rebuilt as `2026-12-15-39136e2a-s5000-dirty`: 46/46, 5,119 data files
byte-identical to `8150f71e`. Unit tests **27 OK** (+1: every neighbour of 578 and 238 is titled from poollabels
with the films values, and a non-pool id is absent; the tamper test now also catches a PL2 change).
Build ids moved twice during the session for reasons outside the data: 10 edited `site.toml`, then 02/03 committed
(HEAD a531795, e991cfb). My inputs (`data/corpus/proof-s50000`, `data/index/proof-s50000` parquet files) were not
modified (mtimes 2026-12-22). I deleted my interim builds `9d570d72`, `228b5615`, `ccf5ffa0` and `9c54226c`, and kept
`c8467f76` (verified by 00), `d19561ee` and all older builds.

**Measured at 50K** (`python -m storyforensics.export measure --slice proof-s50000`): poollabels 21 shards,
211,887 B, median 9,977 B, max 10,999 B; index 646 B.

| Pool film page, Jaws 578 | Before (d19561ee, cards) | labels only (c8467f76) | **poollabels (8f9d318f)** | Before full (Est.) | labels only full (Est.) | **poollabels full (Est.)** |
|---|---|---|---|---|---|---|
| 10 neighbour rows titled | 7 / 421,404 B | 17 / 479,669 | **15 / 329,418** | ≈ 4.50 MB | ≈ 550 KB | **≈ 391 KB** |
| all 50 rows titled | 7 / 421,404 | 47 / 1,165,939 | **27 / 449,942** | ≈ 4.50 MB | ≈ 1.45 MB | **≈ 770 KB** |

At 50K, 50 rows touch 20 of the 21 poollabels shards, which is almost the whole family. At full scale they touch
≈ 47.7 of 512 shards x ≈ 10.0 KB. Full = manifest 2.6 + films index 40 + films shard 101 + neighbours index 10 +
neighbours shard 127 + genres 0.3 + poollabels index ≈ 10 KB + rows (Estimate). The other actions in the main table
are unchanged.

**Full E1 projection (Estimate):** previous ≈ 438 MB / 7,294 files, plus poollabels 18.39 B x 279,624 = 5.1 MB and
513 files, gives **≈ 443 MB (upper ≈ 460 MB) and ≈ 7,807 files**. Limits are 700 MB and 10,000: ≈ 257 MB and
≈ 2,190 files of headroom.

**10, additions for this kind (exact):**
1. `config/site.toml [fields]`: `poollabels = ["id", "t", "y", "l"]`, next to
   `labels = ["id", "t", "y", "l", "p", "tr"]`.
2. `check_site.py`: for `kind == "poollabels"` (not meta), the keys must be exactly the allow-list. Its arrays must
   be the same length. `y` values must be int or null. There is no `p`, so no URL check, but any key `p` must fail
   through the allow-list. For `labels`: every non-null `p` element must match `film_p_pattern`.
3. `synth_site.py --faithful`: add `v2/poollabels/` (512 shards at full shape).

**08, which rows read what:** neighbour rows read `poollabels` (t, y, l). BM25 rows, title-result posters, compare
picks and the Explore wall read `labels`. The header, snippet and director read `films`.
