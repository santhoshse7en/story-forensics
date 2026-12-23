# P2A-02 dataset-intelligence: 50,000-film E1 sample

Owner: 02. Date: 2026-12-22. Branch: `main` (nothing committed). Labels: **Measured** (command below), **Sourced**,
**Estimate**, **Unverified**.

## Objective
Build a deterministic 50,000-film sample of the explorable set E1 for the 50K engineering proof (P2A wave 1). It
contains all 5,000 proof-slice films and matches E1's marginals on pool membership, poster, overview band, decade and
language. Measure gzip-9 bytes per film record for comparison with ADR 0005.

## Files inspected
`.agents/roles/02-dataset-intelligence.md`, `AGENTS.md`, `PROJECT_STATUS.md`, `docs/agents/reports/P2A-00-chief-orchestrator.md`,
`docs/agents/reports/P1S-02-dataset-intelligence.md`, `pipelines/corpus/p1s/{select_sample,check_sample}.py`,
`data/corpus/proof-s5000/manifest.json`, `docs/decisions/0005-two-branch-deploy.md` (facts table, film-records row),
`docs/data/P1_DATA_ARCHITECTURE.md` §3 (tiers), `config/site.toml`, `src/storyforensics/export/build.py`
(`film_record`, `poster_re`), `src/storyforensics/export/jsonfmt.py` (`dumps`, `gz`, `cut_overview`).

## Files written
| Path | What |
|---|---|
| `pipelines/corpus/p2a/select_e1_sample.py` | selection + corpus writer; imports pool flags, `norm`, poster rule, `hkey`, git/source fingerprint from `p1s/select_sample.py` (not copied) |
| `pipelines/corpus/p2a/check_e1_sample.py` | self-check, 37 checks, recomputes E1 and strata from the source |
| `pipelines/corpus/p2a/test_allocate.py` | 6 unit tests (allocation, band and decade helpers) |
| `pipelines/corpus/p2a/measure_records.py` | gzip-9 bytes per record using 07's `film_record`/`dumps`/`gz` unchanged |
| `docs/data/P2A_CORPUS_S50000.md` | format changes vs `proof-s5000` |
| `data/corpus/proof-s50000/{corpus.parquet,pairs.csv,genres.json,manifest.json}` | outputs (gitignored) |

No other file changed. `proof-s5000` and `data/work/pool_flags.db` were only read (flag db reused: fingerprint matched).
The source DB was only attached as `file:...?mode=ro`.

## How the sample is built
1. E1 = `coalesce(adult,0)=0 and coalesce(video,0)=0 and trim(coalesce(title,''))<>''` (includes the 7 `video IS NULL`
   films). Joined to `fr` (pool flags, `pool_flags.sql` unchanged). 1,219,849 films; pool 279,624. **Measured.**
2. Forced: all 5,000 `proof-s5000` films (base manifest sha256 verified first) + the 21 eval-pair members outside the
   pool (all 21 are in E1; e.g. Oldboy 670, Insomnia 320). Now all 179 pairs have both members in the sample.
3. Joint cells: pool x poster x overview band (normalised length; none, <40, 40-149, 150-299, 300+) x decade
   (<1900, 1900s..2010s, 2020s+, none) x language (top 10 in E1: en es fr ja de pt zh ru it ko; + other).
   2,119 non-empty cells. Fill per cell = `max(0, E1 share x 50,000 - forced)`, scaled to 44,979, largest
   remainder, capped at free films. Within a cell: ascending `sha256("p2a-e1-50000:<tmdb_id>")[:8]`.
4. Records: every `proof-s5000` column, plus `primary_reason`, `in_s5000`, `ov_band`, `decade`, `lang_group`
   (see `docs/data/P2A_CORPUS_S50000.md`). Non-pool tiers per DA §3: `lexical` / `none`.

## Results (all Measured)

Composition: `s5000_fill` 4,792, pilot 53, eval_pair 32, indian_pair 123, `pair_nonpool` 21, fill 44,979 = 50,000.
Tiers: dense 9,905, dense_dna 1,580, lexical 3,808, none 34,707. Posters 38,603, null 11,397, 0 invalid.
Build id `2026-12-15-009635ca-s50000-dirty` (dirty: the worktree has uncommitted files, mine and others').
`corpus.parquet` 14,150,098 B, sha256 `3cf9dec727e59683...`; `pairs.csv` `773ba4ae0a70f98f...`; `genres.json`
identical to proof-s5000.

### Representativeness: E1 share vs sample share
Largest gap on any level of any dimension: 0.047 points (pool).

| Dimension | Level | E1 | E1 share | Sample | Sample share |
|---|---|---|---|---|---|
| pool | in pool | 279,624 | 22.92 % | 11,485 | 22.97 % |
| | not in pool | 940,225 | 77.08 % | 38,515 | 77.03 % |
| poster | yes | 941,782 | 77.20 % | 38,603 | 77.21 % |
| | no | 278,067 | 22.80 % | 11,397 | 22.79 % |
| overview | none | 183,175 | 15.02 % | 7,510 | 15.02 % |
| | < 40 | 49,128 | 4.03 % | 2,012 | 4.02 % |
| | 40-149 | 305,287 | 25.03 % | 12,503 | 25.01 % |
| | 150-299 | 344,268 | 28.22 % | 14,119 | 28.24 % |
| | 300+ | 337,991 | 27.71 % | 13,856 | 27.71 % |
| decade | < 1900 | 2,227 | 0.18 % | 89 | 0.18 % |
| | 1900s | 4,164 | 0.34 % | 168 | 0.34 % |
| | 1910s | 16,231 | 1.33 % | 664 | 1.33 % |
| | 1920s | 17,194 | 1.41 % | 711 | 1.42 % |
| | 1930s | 20,867 | 1.71 % | 857 | 1.71 % |
| | 1940s | 19,029 | 1.56 % | 776 | 1.55 % |
| | 1950s | 28,542 | 2.34 % | 1,169 | 2.34 % |
| | 1960s | 43,573 | 3.57 % | 1,785 | 3.57 % |
| | 1970s | 57,697 | 4.73 % | 2,368 | 4.74 % |
| | 1980s | 66,392 | 5.44 % | 2,725 | 5.45 % |
| | 1990s | 76,232 | 6.25 % | 3,128 | 6.26 % |
| | 2000s | 132,991 | 10.90 % | 5,453 | 10.91 % |
| | 2010s | 270,635 | 22.19 % | 11,087 | 22.17 % |
| | 2020s+ | 337,088 | 27.63 % | 13,814 | 27.63 % |
| | no year | 126,987 | 10.41 % | 5,206 | 10.41 % |
| language | en | 575,504 | 47.18 % | 23,580 | 47.16 % |
| | es | 79,726 | 6.54 % | 3,262 | 6.52 % |
| | fr | 79,484 | 6.52 % | 3,261 | 6.52 % |
| | ja | 55,659 | 4.56 % | 2,288 | 4.58 % |
| | de | 54,793 | 4.49 % | 2,248 | 4.50 % |
| | pt | 42,554 | 3.49 % | 1,746 | 3.49 % |
| | zh | 33,476 | 2.74 % | 1,373 | 2.75 % |
| | ru | 29,836 | 2.45 % | 1,223 | 2.45 % |
| | it | 28,645 | 2.35 % | 1,179 | 2.36 % |
| | ko | 15,726 | 1.29 % | 633 | 1.27 % |
| | other | 224,446 | 18.40 % | 9,207 | 18.41 % |

Dimensions not stratified, checked after the fact: Indian-7 languages E1 2.93 % (35,773) vs sample 2.91 % (1,454);
no genre 25.33 % vs 25.34 %; vote_count >= 10 8.88 % vs 9.03 %. In the pool: dense_dna 13.53 % vs 13.76 %;
the 5,000 forced films vs the 6,485 new pool fill: vote_count >= 10 26.8 % vs 24.8 % (pool 24.9 %), en 42.7 % vs
43.8 % (pool 43.4 %), poster 91.8 % vs 91.4 % (pool 91.6 %). So the forced 5,000 skew slightly toward better-known
films. 8 tiny cells hold more forced films than their target (manifest `cells_forced_over_target`).

### gzip-9 bytes per film record (07's film-record format)
`measure_records.py` builds each record with 07's `film_record` (overview cut to 600, `p`, `d`, `g`, `tr`, `m`, ...)
and compresses with 07's `gz` (gzip-9, mtime 0). "One array" = all records in one JSON array; "chunks" = runs of
596 records in id order (≈ 1,219,849 / 2,048, ADR 0005's full-scale shard).

| Set | n | Variant | Raw B/film | gzip-9 one array | gzip-9 596-chunks | ADR 0005 |
|---|---|---|---|---|---|---|
| proof-s50000 | 50,000 | full record | 381.8 | 165.9 | 167.9 | 145.8 |
| | | without overview (`x`) | 159.6 | 65.1 | 66.2 | 46.8 |
| | | id + title + year | 48.9 | 17.7 | 18.7 | 17.5 |
| E1 `tmdb_id % 61 = 7` (ADR's sample, same code) | 19,938 | full | 379.4 | 165.9 | 167.9 | 145.8 |
| | | without overview | 159.4 | 65.8 | 66.9 | 46.8 |
| | | id + title + year | 48.9 | 18.2 | 19.3 | 17.5 |
| sample, pool only | 11,485 | full / no overview | 524.5 / 175.9 | 229.9 / 73.3 | 232.0 / 74.5 | - |
| sample, non-pool only | 38,515 | full / no overview | 339.2 / 154.8 | 146.2 / 62.5 | 148.2 / 63.5 | - |

Reading: the 50K sample and ADR's own 1/61 sample give the same bytes per film in 07's format (165.9 vs 165.9),
so the sample is representative for size. The ADR figures are lower (one-array basis: full 12 % lower, no-overview 28 % lower). The
ADR's 1/61 row matches n = 19,938 exactly, so the gap comes from the record shape, not from the sample. The ADR's
exact field list and packing are **Unverified** (not stated in the ADR). With 07's current record and 2,048 shards,
film records for E1 would be about 1,219,849 x 167.9 B ≈ 205 MB (**Estimate**; ADR 0005 says ~178 MB), or
≈ 81 MB without overviews.

## Evidence (commands)
Run from the repo root, `PY=../cinematic-universe/.venv-embed/bin/python`, `PYTHONDONTWRITEBYTECODE=1`.
```sh
$PY -I pipelines/corpus/p2a/select_e1_sample.py          # 11 s; prints build_id, e1_size 1219849, pool 279624, counts
$PY -I pipelines/corpus/p2a/check_e1_sample.py           # 37 checks -> ALL PASS (7.6 s)
$PY -I pipelines/corpus/p2a/test_allocate.py             # Ran 6 tests, OK
$PY -I pipelines/corpus/p2a/select_e1_sample.py --out <scratch>/rerun
shasum -a 256 data/corpus/proof-s50000/{corpus.parquet,pairs.csv,genres.json} <scratch>/rerun/*   # identical
$PY -I pipelines/corpus/p2a/measure_records.py           # table above (7 s)
```
`check_e1_sample.py` checks: 50,000 unique sorted ids; contains every proof-s5000 film with unchanged `text_md5`;
E1 = 1,219,849 recomputed; every film in E1; `in_pool`, `primary_reason`, `poster_path`, `ov_band`, `decade`,
`lang_group`, top-10 languages recomputed from the source; `text_md5`, `overview_len`; pool films >= 150 chars; tier
rule; provenance; every marginal level within 0.2 points of E1 and equal to the manifest; `pairs.csv` same rows as
proof-s5000 with correct in-sample flags; every E1 pair member present; source DB size/mtime unchanged; file sha256
= manifest.

## Outstanding issues and what I did not check
1. The joint-cell targets come from E1 itself, so the marginals match by construction; the table shows rounding
   only. Representativeness on other axes (genre, runtime, vote count) is checked above for a few measures only.
2. The forced 5,000 are slightly more popular than a random pool draw (see above). Not corrected; it is small.
3. `-dirty` build id: a rerun after a commit keeps the same ids but changes `build_id`/`builder_git_sha` and the
   parquet bytes. Caches keyed on `id`/`text_md5` are unaffected.
4. New tiers `lexical`/`none` and `in_pool = false` rows: 03 and 07 must filter (03 embeds pool films only; BM25
   over overviews >= 40 chars per the P2A plan, which covers `lexical` too). 07's exporter has not been run on this
   corpus by me.
5. ADR 0005's 145.8 / 46.8 B figures do not match 07's record format; 00 owns the ADR. 07 should use the measured
   figures above.
6. Director order (`crew` rowid) remains **Unverified**, as in P1S. 6,669 sample films have no director, 5,206 no
   year (**Measured**); not checked against TMDB.
7. Poster URLs not fetched (no network check; Zscaler blocks image.tmdb.org).

## Completed / Pending / Blocked
- **Completed:** 50,000-film E1 sample with all 5,000 proof-slice films and all 21 out-of-pool pair members;
  representativeness table; self-check ALL PASS; 6 unit tests OK; determinism shown; record-size measurements.
- **Pending:** 03 embeddings/neighbours/BM25 on the sample; 07 export; 00 decision on the ADR 0005 byte figures;
  commit of `pipelines/corpus/p2a/` and `docs/data/P2A_CORPUS_S50000.md` (owner approval).
- **Blocked:** nothing.

## Dependencies
03 reads `corpus.parquet` (`id`, `overview`, `text_md5`, `in_pool`, `tier`); the 5,000 proof-slice films keep their
`text_md5`, so the Qwen3 cache applies; 6,485 new pool films need vectors. 07 reads `corpus.parquet` + `genres.json`
(`CORPUS_COLUMNS` all present). 09 reads `pairs.csv` (now 179/179 pairs both in sample).

## Snapshot 2026-12-22 (added 2026-12-23)

### Objective
The owner pulled a new TMDB snapshot (`cinematic.sqlite` = 2026-12-22; old file kept as `cinematic.previous.sqlite`).
Make the snapshot explicit in pipelines, report the diff, build a new 50K sample on it, check it.

### Files modified / written
| Path | Change |
|---|---|
| `pipelines/corpus/p1s/select_sample.py` | `source_meta()`, `default_work()` (flag db `data/work/pool_flags-<snapshot>.db`), `check_flags_fp()`; `--work` default keyed by snapshot; manifest adds `source_path`, `work_db`. `source_fp()` keys unchanged (build ids and flag-db reuse stay stable). |
| `pipelines/corpus/p2a/select_e1_sample.py` | same work default; base films that left E1 are dropped and listed (only allowed when the base is from another snapshot); pair members forced from `pairs.csv`; `pairs.csv` source columns recomputed from the current source; manifest adds `source_path`, `work_db`, `base.snapshot`, `base.dropped_not_in_e1`, `base.text_md5_changed`. |
| `pipelines/corpus/p1s/check_sample.py`, `pipelines/corpus/p2a/check_e1_sample.py` | no hard-coded 2026-12-15, 279,624, 1,219,849 or source path. `--db`, `--snapshot`; default source = manifest `source_path`; check source `_meta` snapshot and fingerprint = manifest, work db fingerprint = source; stop early if not. E1 checker also checks dropped base films, changed `text_md5` list, and recomputes `in_pool`/rule-6 columns of `pairs.csv`. |
| `pipelines/corpus/p2a/measure_records.py` | `--db`; uses the snapshot-keyed flag db. |
| `pipelines/corpus/p2a/test_snapshot.py` | new, 5 unit tests (snapshot from `_meta`, frozen fp keys, work db naming, mixed-snapshot and changed-SQL detection). |
| `data/work/pool_flags.db` -> `data/work/pool_flags-2026-12-15.db` | renamed (fp checked = 2026-12-15 first); `pool_flags-2026-12-22.db` built. |
| `data/corpus/proof-s50000-2026-12-22/` | new sample (gitignored). `proof-s5000/` and `proof-s50000/` untouched. |
| `docs/data/SNAPSHOT_2026-12-22.md` | new: diff report. `docs/data/P2A_CORPUS_S50000.md`: new section. |
Not changed: `pipelines/corpus/p1/site_sample.py` (P1 measurement script; still has the source path hard-coded and
uses a scratch work.db; not used by any current pipeline).

### Results (Measured)
Diff (details in `docs/data/SNAPSHOT_2026-12-22.md`): 00's counts confirmed exactly (4,133 new, 895 removed, 1,483
overviews / 1,107 now >= 150, 878 titles, 4,604 posters, 738 runtimes, 45,554 vote counts). E1 1,219,849 ->
1,222,899; E1 with poster 941,782 -> 944,187. Pool 279,624 -> 280,123: 726 enter, 227 leave, 305 stay with a
changed overview.

Eval pairs: no member removed, no overview changed, no pool change. 1 title change (1699756) and 1 year change
(411088), both on `remake_candidate` pairs. Rule-6 pairs unchanged (X31 identical; 11239/4380 0.9729).

New sample `proof-s50000-2026-12-22` (build `2026-12-22-1ec7b2b5-s50000-dirty`, `corpus.parquet` sha256
`982b0bfd...`): s5000_fill 4,789, pilot 53, eval_pair 32, indian_pair 123, pair_nonpool 21, fill 44,982. Tiers dense
9,892, dense_dna 1,580, lexical 3,804, none 34,724. Posters 38,597 / null 11,403 / invalid 0.
- Overlap with `proof-s50000`: 49,706 (294 differ each way; 33 of the 294 old-only films were removed from TMDB).
  52 overlapping films have a new `text_md5`; 17 changed pool membership.
- Of the 5,000 proof-s5000 films: 3 dropped (removed from TMDB), 4 left the pool (overview now < 150), 9 new
  `text_md5`. All fill films.
- Largest marginal gap vs new E1: 0.038 points (pool). Table:

| Dimension | Level | E1 2026-12-15 | E1 2026-12-22 | E1 share | Sample | Sample share |
|---|---|---|---|---|---|---|
| pool | pool | 279,624 | 280,123 | 22.91 % | 11,472 | 22.94 % |
|  | not in pool | 940,225 | 942,776 | 77.09 % | 38,528 | 77.06 % |
| poster | yes | 941,782 | 944,187 | 77.21 % | 38,597 | 77.19 % |
|  | no | 278,067 | 278,712 | 22.79 % | 11,403 | 22.81 % |
| overview | none | 183,175 | 183,700 | 15.02 % | 7,514 | 15.03 % |
|  | < 40 | 49,128 | 49,306 | 4.03 % | 2,014 | 4.03 % |
|  | 40-149 | 305,287 | 305,930 | 25.02 % | 12,502 | 25.00 % |
|  | 150-299 | 344,268 | 345,335 | 28.24 % | 14,126 | 28.25 % |
|  | 300+ | 337,991 | 338,628 | 27.69 % | 13,844 | 27.69 % |
| decade | < 1900 | 2,227 | 2,227 | 0.18 % | 89 | 0.18 % |
|  | 1900s | 4,164 | 4,175 | 0.34 % | 168 | 0.34 % |
|  | 1910s | 16,231 | 16,242 | 1.33 % | 667 | 1.33 % |
|  | 1920s | 17,194 | 17,238 | 1.41 % | 709 | 1.42 % |
|  | 1930s | 20,867 | 20,878 | 1.71 % | 853 | 1.71 % |
|  | 1940s | 19,029 | 19,038 | 1.56 % | 776 | 1.55 % |
|  | 1950s | 28,542 | 28,575 | 2.34 % | 1,168 | 2.34 % |
|  | 1960s | 43,573 | 43,636 | 3.57 % | 1,784 | 3.57 % |
|  | 1970s | 57,697 | 57,822 | 4.73 % | 2,365 | 4.73 % |
|  | 1980s | 66,392 | 66,502 | 5.44 % | 2,721 | 5.44 % |
|  | 1990s | 76,232 | 76,361 | 6.24 % | 3,123 | 6.25 % |
|  | 2000s | 132,991 | 133,248 | 10.90 % | 5,451 | 10.90 % |
|  | 2010s | 270,635 | 271,041 | 22.16 % | 11,073 | 22.15 % |
|  | 2020s+ | 337,088 | 338,656 | 27.69 % | 13,841 | 27.68 % |
|  | no year | 126,987 | 127,260 | 10.41 % | 5,212 | 10.42 % |
| language | en | 575,504 | 576,452 | 47.14 % | 23,564 | 47.13 % |
|  | es | 79,726 | 80,206 | 6.56 % | 3,278 | 6.56 % |
|  | fr | 79,484 | 79,723 | 6.52 % | 3,258 | 6.52 % |
|  | ja | 55,659 | 55,931 | 4.57 % | 2,293 | 4.59 % |
|  | de | 54,793 | 54,905 | 4.49 % | 2,244 | 4.49 % |
|  | pt | 42,554 | 42,706 | 3.49 % | 1,750 | 3.50 % |
|  | zh | 33,476 | 33,515 | 2.74 % | 1,373 | 2.75 % |
|  | ru | 29,836 | 29,863 | 2.44 % | 1,220 | 2.44 % |
|  | it | 28,645 | 28,712 | 2.35 % | 1,181 | 2.36 % |
|  | ko | 15,726 | 15,751 | 1.29 % | 634 | 1.27 % |
|  | other | 224,446 | 225,135 | 18.41 % | 9,205 | 18.41 % |

Qwen3 vectors: cache `data/cache/embed/10eadc5018d5/text_md5.npy` has 11,485 rows / 11,483 distinct md5 (read only).
Pool films in the new sample: 11,472; **59 need new vectors** (38 new to the sample, 17 in the old sample with a new
text, 4 in the old sample with the same text but now in the pool). Every pool film of the old sample was in the cache
(0 missing), which cross-checks the method.

gzip-9 per film record (07's format, `measure_records.py --no-calibration`): 165.9 B (full), 65.1 B (no overview),
17.7 B (id + title + year): same as the 2026-12-15 sample.

### Tests and evidence
```sh
PY=../cinematic-universe/.venv-embed/bin/python; export PYTHONDONTWRITEBYTECODE=1
PREV=../cinematic-universe/data/tmdb/cinematic.previous.sqlite
$PY -I pipelines/corpus/p2a/select_e1_sample.py --out data/corpus/proof-s50000-2026-12-22    # 31 s incl. flag db
$PY -I pipelines/corpus/p2a/check_e1_sample.py data/corpus/proof-s50000-2026-12-22 --snapshot 2026-12-22  # 43 checks, ALL PASS
$PY -I pipelines/corpus/p2a/check_e1_sample.py --db $PREV                                     # old proof-s50000: ALL PASS
$PY -I pipelines/corpus/p1s/check_sample.py --db $PREV --snapshot 2026-12-15                  # old proof-s5000: ALL PASS
$PY -I pipelines/corpus/p1s/check_sample.py      # no --db: stops with "source _meta snapshot ... 2026-12-22 vs manifest 2026-12-15", exit 1
$PY -I pipelines/corpus/p2a/test_snapshot.py     # Ran 5 tests, OK
$PY -I pipelines/corpus/p2a/test_allocate.py     # Ran 6 tests, OK
$PY -I pipelines/corpus/p1s/select_sample.py --db $PREV --out <scratch>/repro-s5000      # = proof-s5000 (content, pairs, genres)
$PY -I pipelines/corpus/p2a/select_e1_sample.py --db $PREV --out <scratch>/repro-s50000  # = proof-s50000 (same)
$PY -I pipelines/corpus/p2a/select_e1_sample.py --out <scratch>/rerun-new                # byte-identical to the new sample
```
"Content identical" = every column equal except `build_id`/`builder_git_sha` (they depend on git HEAD and the script
hash); `pairs.csv`, `genres.json` byte-identical.

### Outstanding issues
1. Old manifests have no `source_path`, so checking `proof-s5000`/`proof-s50000` needs `--db $PREV`; without it the
   checker fails early with a clear message (by design).
2. `in_s5000` refers to the 2026-12-15 proof-s5000; 3 of those films are not in the new sample. A 2026-12-22
   `proof-s5000` was not built (not asked).
3. No sha256 of the 4 GB source is recorded (size + mtime + `_meta.built_utc` only). A rename keeps mtime, so the
   fingerprint still matched after `cinematic.sqlite` -> `cinematic.previous.sqlite`; a copy that resets mtime would not.
4. 03 must embed 59 texts before neighbours on the new sample; 07 must re-export from the new corpus.

### Completed / Pending / Blocked
- **Completed:** snapshot made explicit (read from `_meta`, recorded, checked); flag db keyed by snapshot; old samples
  reproducible from `cinematic.previous.sqlite`; diff report; new 50K sample with checks ALL PASS; 11 unit tests OK.
- **Pending:** 03 vectors (59) and neighbours/BM25 on the new sample; 07 export; owner approval to commit.
- **Blocked:** nothing.
