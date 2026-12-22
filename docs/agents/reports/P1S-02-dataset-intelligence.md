# P1S-02 dataset-intelligence: proof-slice sample (step S1)

Owner: 02. Date: 2026-12-22. Branch: `p1-proof-slice` (worktree, nothing committed).
Labels: **Measured** (command below), **Sourced** (citation), **Estimate**, **Unverified**.

## Objective

Choose 5,000 films from the comparison pool for the P1 proof slice. Put every in-pool evaluation-pair member in the
sample. Write a small corpus, pair list and genre lookup for 03, 07, 08 and 09. Make the selection reproducible.

## Files inspected

`.agents/roles/02-dataset-intelligence.md`, `AGENTS.md`, `PROJECT_STATUS.md`, `docs/data/P1_DATA_ARCHITECTURE.md`
(DA), `docs/architecture/backend.md` §1 and §2.3, `docs/research/cinema/P1_EVAL_PAIRS.md` (EVAL) §0-§7,
`experiments/retrieval/p0/pilot_pairs.py`, `pipelines/corpus/p1/pool_flags.sql`, `pipelines/corpus/p1/site_sample.py`,
`.gitignore` (read only), source schema (`movies`, `crew`, `people`, `genres`, `movie_genres`, `_meta`).

## Files written

| Path | What |
|---|---|
| `pipelines/corpus/p1s/select_sample.py` | selection + corpus writer |
| `pipelines/corpus/p1s/eval_pairs.py` | pairs copied from EVAL §2-§5, §6b-§6d and `pilot_pairs.py` (01 owns the relations) |
| `pipelines/corpus/p1s/check_sample.py` | self-check, exits non-zero on failure |
| `data/corpus/proof-s5000/corpus.parquet` | 5,000 rows, one per film (gitignored) |
| `data/corpus/proof-s5000/pairs.csv` | 179 evaluation pairs (gitignored) |
| `data/corpus/proof-s5000/genres.json` | 19 genre names (gitignored) |
| `data/corpus/proof-s5000/manifest.json` | build id, seed, strata table, excluded members, file sha256 (gitignored) |
| `data/work/pool_flags.db` | flag tables from `pool_flags.sql`, 1.2 GB, reused when source and SQL are unchanged (gitignored) |

No file outside my paths was changed. The source DB was only attached as `file:...?mode=ro`.

## How the sample is built

1. Run `pipelines/corpus/p1/pool_flags.sql` unchanged into `data/work/pool_flags.db`. The script swaps the relative
   `ATTACH` path for the absolute read-only URI and drops the CLI dot-commands. Pool = `primary_reason = 'in_pool'`.
2. Pair members (EVAL §2-§4, `pilot_pairs.py` with the EVAL §5 fix, EVAL §6b/§6c/§6d) that are in the pool are
   forced in. `sample_reason` precedence: `pilot` > `eval_pair` > `indian_pair`.
   `15472 -> 65754` is recorded as `same_source`, not `remake` (EVAL §5).
   I also added the chain members that EVAL names in notes: 346 -> 333484 (P15 correction), the §4 "known positives"
   395990, 64635, 1234731, and the "also ->" members of X5, X9, X16, X17, X20, X24, X28, Y3.
3. Fill to 5,000 from the rest of the pool. Strata = language (hi, ta, te, ml, kn, bn, mr, other) x has-genre /
   no-genre, 16 strata. Each Indian stratum gets at least `ceil(pool share x 5000)` films in total. The other
   strata share the remaining budget in proportion to `pool share x 5000 - already forced`, largest remainder.
   Within a stratum, films are taken in ascending `sha256("p1s-5000:<tmdb_id>")[:8]`.
4. Fields per film: `id, title, original_title, year, release_date, original_language, genre_ids` (TMDB order),
   `runtime` (0 -> null), `director_names` (up to two, distinct, `crew` rowid order), `overview` (normalised as DA §1:
   NFC, CR/NBSP to space, whitespace collapsed, trimmed; full text, 07 cuts to 600), `overview_raw_differs`,
   `overview_len`, `text_md5` (MD5 hex of `overview` UTF-8), `tier` (DA §3), `vote_count` (internal only, never
   export), `in_pool`, `sample_reason`, `stratum`, `snapshot_date`, `build_id`, `builder_git_sha`.
   `overview` is already the normalised text, so there is no separate `overview_norm` column.

## Results

### Sample composition (Measured, `select_sample.py` output and `manifest.json`)

| sample_reason | films |
|---|---|
| pilot | 53 |
| eval_pair | 32 |
| indian_pair | 123 |
| fill | 4,792 |
| **total** | **5,000** |

Pool size reproduced: 279,624. Tier: `dense_dna` 738, `dense` 4,262 (pool: 37,841 / 241,783).

### Languages (Measured, `manifest.json` "language")

| Language | Pool | Pool share | Sample | Sample share |
|---|---|---|---|---|
| hi | 4,960 | 1.77 % | 90 | 1.80 % |
| ta | 3,196 | 1.14 % | 58 | 1.16 % |
| te | 2,285 | 0.82 % | 42 | 0.84 % |
| ml | 2,755 | 0.99 % | 50 | 1.00 % |
| kn | 1,521 | 0.54 % | 29 | 0.58 % |
| bn | 2,080 | 0.74 % | 38 | 0.76 % |
| mr | 689 | 0.25 % | 14 | 0.28 % |
| other | 262,138 | 93.75 % | 4,679 | 93.58 % |

Every Indian language is at or above its pool share. Genre-less films: pool 13.97 %, sample 14.02 % (701 films).
Top other languages in the sample: en 2,134, ja 405, fr 247, es 246, de 181. The full 16-stratum table (pool, forced,
fill, shares) is in `manifest.json` "strata".

### Pair members not in the pool (Measured; not added)

Pilot members (9; matches EVAL §5's list of 9 pairs):

| tmdb_id | Film | Reason |
|---|---|---|
| 320 | Insomnia (en 2002) | overview 149 < 150 |
| 670 | Oldboy (ko 2003) | overview 123 |
| 966 | The Magnificent Seven (en 1960) | overview 88 |
| 1644 | The Vanishing (en 1993) | overview 86 |
| 8329 | [REC] (es 2007) | overview 148 |
| 18079 | Nine Queens (es 2000) | overview 118 |
| 47848 | Profumo di donna (it 1974) | overview 95 |
| 53122 | Chandramukhi (ta 2005) | overview 112 |
| 965606 | Bholaa (hi 2023) | overview 119 |

EVAL §2-§4 members (4): 551 The Poseidon Adventure (86), 29971 Nayakan (136), 150768 Ramji Rao Speaking (123),
395990 Death Wish 2018 (109); all `overview_lt_150`.

EVAL §6d members (8): 10549 Hamlet 1996 (149), 49031 Duet (84), 136627 Devdas 1955 (118), 280795 Haider (144):
`overview_lt_150`. 279299 Veta, 401948 Karmayogi, 1115734 Devadas 1989: `runtime_missing` (runtime = 0).
11362 The Count of Monte Cristo 2002: `boilerplate` (its overview is shared by >= 3 films).

All EVAL §6b/§6c members are in the pool, as 01 stated.

### Evaluation pairs (Measured, `pairs.csv`)

| relation | pairs | both in sample |
|---|---|---|
| remake (EVAL §2, §4 known positives, pilot kept in §5) | 39 | 28 |
| remake_candidate (EVAL §6b/§6c, not validated) | 60 | 60 |
| same_source (EVAL §5 fix, §6d) | 62 | 38 |
| influence (EVAL §3) | 3 | 2 |
| influence_contested (77 -> 14070, EVAL §3 note) | 1 | 1 |
| negative (EVAL §4 + pilot negatives) | 14 | 13 |
| **total** | **179** | **142** |

Pilot positives fully inside: 17 of 26 remakes, plus the 1 same-source pair; all 5 pilot negatives. `remake_group`
(connected component over remake + remake_candidate edges, 74 groups) lets 09 count chain members as mutual
positives (EVAL §1 rules 2-3). `same_overview` = 1 when both overviews normalise to the same text.

## Evidence (commands)

Run from the worktree root, Python = `cinematic-universe/.venv-embed/bin/python`, `PYTHONDONTWRITEBYTECODE=1`.

```sh
python -I pipelines/corpus/p1s/select_sample.py        # ~18 s incl. flag pass; prints build_id, pool_size, counts
python -I pipelines/corpus/p1s/check_sample.py         # 29 checks -> ALL PASS
S=<scratch>
python -I pipelines/corpus/p1s/select_sample.py --out $S/rerun                       # same flag db
python -I pipelines/corpus/p1s/select_sample.py --out $S/rebuild --work $S/flags2.db # flags rebuilt from scratch
shasum -a 256 data/corpus/proof-s5000/{corpus.parquet,pairs.csv,genres.json} $S/{rerun,rebuild}/*  # identical
```

`check_sample.py` checks: 5,000 rows; ids unique and sorted; pool = 279,624; every film in pool; reason counts
match manifest; `text_md5` correct; every normalised overview >= 150 chars (0 below); director lists <= 2;
provenance filled; every in-pool pair member present; `both_in_sample` consistent; excluded list = pair members
outside pool (21); each Indian language at or above pool share; genre-less share within 1 point; 19 genres; every
genre id in the lookup; source DB size and mtime unchanged; file sha256 = manifest. Result: ALL PASS.

Determinism: `corpus.parquet` sha256 `9e46fe35...`, `pairs.csv` `81ed4265...`, `genres.json` `442178a7...`, the same
in all three runs. **Measured.** Build id: `2026-12-15-52a43b31-s5000-dirty`.

## Problems 00 must know

1. **X31 leaks.** Chhello Divas (369865) and Days of Tafree (496635) have the identical overview. Any retriever
   finds it trivially. 01 should drop it or mark it; it is flagged `same_overview = 1` in `pairs.csv`.
2. **Proof-slice scores are not full-pool scores.** Neighbours are computed among 5,000 films, about 56 times fewer
   distractors than the pool. Most fill films are obscure. 09 must not compare these recall numbers with the
   `sfb-v1` full-pool targets. **Estimate** (ratio 279,624 / 5,000).
3. **The build id ends in `-dirty`** because the p1s scripts are uncommitted. After a commit, a rerun selects the
   same ids but `build_id` and `builder_git_sha` change, so the parquet bytes change.
4. **`indian_pair` also covers non-Indian rows**: EVAL §6c Y11-Y18 and the non-Indian members of §6d groups (the
   enum was fixed by the task). `source_ref` in `pairs.csv` gives the exact section.
5. **`remake_candidate` and §6d `same_source` pairs are not validated by 01** (EVAL §6, "candidates only").
6. Three §6d members are out only because `runtime = 0` (owner decision 3). The Monte Cristo 2002 anchor is out as
   boilerplate: TMDB copies one synopsis across adaptations (EVAL §6a caveat 3).
7. `vote_count` is in the parquet for internal use. 07's allow-list must not export it.

## What I did not check

- Director order: I used `crew` rowid order. That it matches TMDB credit order is **Unverified**.
- The transcription of EVAL ids: I printed every pair's DB titles, languages and years and read them against EVAL.
  All matched. No second reader.
- 287 sample films have no director and 195 have no year (**Measured**); I did not check whether TMDB has them.
- 337 sample overviews change under normalisation (`overview_raw_differs`, **Measured**). I did not inspect them;
  none drops below 150 chars.
- No unit tests beyond `check_sample.py`; the allocation function is checked only through this one run.
- I did not check whether the fill contains near-duplicates of pair films (other versions with the same overview).
- EVAL §6e influence candidates (Z1-Z5) were not added; the task did not ask for them.

## Completed / Pending / Blocked

- **Completed:** selection script, pair list, self-check; outputs written and checked; determinism shown.
- **Pending:** 01 decision on X31; 03 neighbours (k = 50) on this sample; 07 export; 09 use of `pairs.csv`;
  commit of `pipelines/corpus/p1s/` (owner approval needed).
- **Blocked:** nothing.

## Dependencies

03 reads `corpus.parquet` (`id`, `overview`, `text_md5`). 07 reads `corpus.parquet` + `genres.json`. 09 reads
`pairs.csv` (use `both_in_sample = 1`, group by `relation`, use `remake_group` for chains). 01 owns the relations in
`eval_pairs.py`; any change there needs a rerun.

## P1S addendum: posters and full-catalogue counts (2026-12-22)

Owner decisions of 2026-12-22 (relayed by 00): posters are shown, hot-linked from `image.tmdb.org`, never rehosted;
the final site lets visitors explore all films, lazy-loaded; comparison still needs a usable overview.

### Task 1: `poster_path` in the sample

Change in `select_sample.py`: reads `nullif(movies.poster_path, '')`, checks it against
`^/[A-Za-z0-9_\-]+\.(jpg|jpeg|png|webp|svg)$` (one leading slash, no other slash, no scheme, no whitespace). An invalid
path would be set to null and listed in `manifest.json` `poster_path.invalid_dropped`; there are none. New column
`poster_path` (string, nullable) after `director_names`. Manifest gains a `poster_path` block (pattern, counts,
`url_template` `https://image.tmdb.org/t/p/{size}{poster_path}`, `rehosted: false`). `genres.json` and `pairs.csv`
are byte-identical to before. `check_sample.py` gains 4 checks (format; counts = manifest; none dropped; value =
source). Result: 33 checks, ALL PASS. **Measured.**

| Sample (5,000) | Films |
|---|---|
| with `poster_path` | 4,589 (91.8 %) |
| null | 411 (all `fill`; 398 `other` language, ta 4, mr 3, ml 3, kn 2, te 1) |
| invalid format | 0 |

Selection unchanged (**Measured**, before/after compare of the parquet with pyarrow): same 5,000 ids in the same
order, same `text_md5`, every other old column equal except `build_id` and `builder_git_sha`.
**The build id changed**: `2026-12-15-52a43b31-s5000-dirty` -> `2026-12-15-a271380c-s5000-dirty`, because the
script hash is part of it. `corpus.parquet` sha256 is now `ead8edd1a3225d58...` (was `9e46fe35...`). A rerun into
scratch gave identical sha256 for all three files. Consumers (03, 07) keyed on `id` / `text_md5` are unaffected; any
cache keyed on `build_id` must be refreshed.

Catalogue-wide poster format (**Measured**): all 993,147 non-null paths are `/` + 27-31 base62 chars + `.jpg`
(length 29-32); 0 empty strings, 0 not starting with `/`, 0 with `://` or whitespace, exactly one `/` each. The 24
values matching `LIKE '%http%'` are random base62 substrings (e.g. `/pGDnNEAhttpXLO9ihFmQ44XQhO4.jpg`), not URLs.

```sh
sqlite3 -readonly $DB "select count(*), sum(poster_path is null), sum(poster_path=''), sum(poster_path<>''),
  sum(poster_path not like '/%'), sum(poster_path like '%http%'), sum(poster_path glob '*[ \t]*'),
  sum(length(poster_path)-length(replace(poster_path,'/',''))<>1) from movies"
# 1287230|294083|0|993147|0|24|0|0
sqlite3 -readonly $DB "select lower(substr(poster_path,instr(poster_path,'.'))), count(*), min(length(poster_path)),
  max(length(poster_path)) from movies where poster_path<>'' group by 1"          # .jpg|993147|29|32
python -I pipelines/corpus/p1s/select_sample.py && python -I pipelines/corpus/p1s/check_sample.py   # ALL PASS
```

### Task 2: full-catalogue counts for "explore all films"

Source opened `?mode=ro`, joined to `data/work/pool_flags.db` table `fr` (also `?mode=ro`). Overview length =
`length(trim(overview))` (the pool rule uses the DA §1 normalised text; the >= 150 band total matches the verified
717,711). "Year" = first four characters of `release_date` are digits. Script: `<scratch>/cat.sql`, `cat2.sql`
(queries reproduced below). All **Measured**, 2.8 s.

Whole catalogue (1,287,230 films):

| Measure | Films |
|---|---|
| total | 1,287,230 |
| with `poster_path` (00's 993,147 re-checked: same) | 993,147 (77.2 %) |
| `adult = 1` | 1 (the snapshot is effectively adult-free) |
| `video = 1` | 67,380 (51,364 of them have a poster) |
| no title (null or blank) | 0 |
| no year | 139,226 |
| documentary (`r_doc`) | 247,546 |
| runtime missing (0) / runtime 1-40 | 297,784 / 443,047 (`fr` flags) |
| in comparison pool | 279,624 (256,222 with poster, 91.6 %) |

Overview length bands (whole catalogue):

| Overview chars | Films | with poster | in pool |
|---|---|---|---|
| 0 | 198,494 | 132,114 | 0 |
| 1-39 | 51,778 | 29,461 | 0 |
| 40-149 | 319,247 | 241,082 | 0 |
| >= 150 | 717,711 | 590,490 | 279,624 |

Candidate "explorable" sets (options only, not a decision). Columns: size, with poster, in pool, outside pool, with
overview >= 40, with overview >= 150.

| Option | Rule | Films | Poster | In pool | Outside pool | Ov >= 40 | Ov >= 150 |
|---|---|---|---|---|---|---|---|
| E1 | not adult, not video, has title | 1,219,849 | 941,782 | 279,624 | 940,225 | 987,570 | 682,353 |
| E2 | E1 + has year | 1,092,862 | 881,504 | 269,535 | 823,327 | 900,413 | 627,851 |
| E3 | E1 + any overview (> 0 chars) | 1,036,691 | 820,887 | 279,624 | 757,067 | 987,570 | 682,353 |
| E4 | E1 + (poster or overview >= 40) | 1,136,330 | 941,782 | 279,624 | 856,706 | 987,570 | 682,353 |
| E5 | E2 + (poster or overview >= 40) | 1,031,395 | 881,504 | 269,535 | 761,860 | 900,413 | 627,851 |
| E6 | E1 minus runtime 1-40 (shorts) | 788,211 | 629,097 | 279,624 | 508,587 | - | - |

Notes: E1 has 62,263 films with neither poster nor overview (title-only cards). E1 by pool primary reason: runtime
<= 40 350,589; in pool 279,624; documentary 239,130; runtime missing 223,701; overview < 150 119,151; non-narrative
suspect 6,949; boilerplate 596; duplicate 109 (E1 = all films minus the 67,380 video and 1 adult). Inside E1,
flags overlap: runtime 1-40 431,638, documentary 239,130, runtime missing 271,729. The pool itself has 10,089 films
with no year, so E2/E5 would hide some comparable films; any "has year" rule needs a pool exception.

TV: yes, table `tv_shows` (plus 24 `tv_*` tables). 239,025 shows (= `_meta.tv_shows`), 175,310 with poster,
101,531 with overview >= 150 chars (trimmed), 0 adult. Owner decision (ADR 0002) is movies only; not used.

```sql
-- cat.sql (sqlite3 -readonly $DB < cat.sql)
ATTACH 'file:<worktree>/data/work/pool_flags.db?mode=ro' AS w;
CREATE TEMP TABLE c AS SELECT m.tmdb_id, coalesce(m.adult,0)=1 adult, coalesce(m.video,0)=1 video,
  (m.title IS NULL OR trim(m.title)='') notitle,
  NOT (substr(coalesce(m.release_date,''),1,4) GLOB '[0-9][0-9][0-9][0-9]') noyear,
  length(trim(coalesce(m.overview,''))) ol, (m.poster_path IS NOT NULL AND m.poster_path<>'') poster,
  f.primary_reason='in_pool' inpool, f.r_doc doc, f.r_nonnarr nonnarr FROM movies m JOIN w.fr f USING(tmdb_id);
-- then one SELECT count(*), sum(poster), sum(inpool), sum(NOT inpool), sum(ol>=40), sum(ol>=150) FROM c WHERE <rule>
-- per option; bands: GROUP BY CASE WHEN ol=0 .. <40 .. <150 .. END
SELECT count(*), sum(poster_path<>''), sum(length(trim(coalesce(overview,'')))>=150), sum(coalesce(adult,0)=1)
  FROM tv_shows;                                                    -- 239025|175310|101531|0
```

### Not checked

- Whether every TMDB poster path still resolves on the CDN (no network fetch; not approved). Paths are snapshot
  2026-12-15; TMDB replaces posters over time, so some will 404 later. 08 should show a placeholder on error.
- Poster content (language, quality, NSFW). `adult` is nearly unused in this snapshot, so it is not an NSFW filter
  for an all-films browse; 10/06 may want a review of that.
- Size of a lazy-loaded all-films index (07 owns that estimate).

### Addendum status

- **Completed:** `poster_path` in sample (selection unchanged, verified); self-check extended, ALL PASS;
  full-catalogue counts above.
- **Pending:** owner/00 choice of explorable set; 07 allow-list must add `poster_path`; 08 placeholder on 404.
- **Blocked:** nothing.

## P1S addendum 2: copied-overview tags (EVAL §1 rule 6)

Owner decision relayed by 00: films only, explorable set E1. Task: tag copied-overview pairs per 01's rule 6.

`select_sample.py` (which writes `pairs.csv`) gains `lnorm()` (= `norm()`, NFKC, casefold, `[^\w\s]` -> space,
whitespace collapsed) and `overview_copy()`. It runs on the raw TMDB overviews of both members of all 179 pairs,
including members outside the pool. New `pairs.csv` columns: `overview_copy` (`identical` / `near_identical` / empty)
and `overview_ratio` (4 decimals; `1.0000` for identical; empty only if a member is missing from the snapshot, which
happens for 0 pairs). `same_overview` is **kept** for compatibility; it always equals `overview_copy == identical`
(checked). New checks in `check_sample.py`: the columns are recomputed from the source and must match, and the two
known pairs must be tagged. This uses the same function, so it guards the file, not the formula. ALL PASS.
**Measured.**

| Result (179 pairs) | Count |
|---|---|
| identical | 1: X31 369865 -> 496635 (remake_candidate), both in sample |
| near_identical (>= 0.90) | 1: 11239 -> 4380 Shall We Dance? (remake), ratio 0.9729, both in sample |
| untagged | 177; highest ratios: 0.7146 (848451 -> 320262 Devdas, same_source), 0.5924, 0.5903 |

These match 01's figures (1.000, 0.973, 0.715). Selection unchanged: same ids, order and `text_md5` as before. The
build id changed again, to `2026-12-15-79ae37ac-s5000-dirty`, because the script hash changed. `corpus.parquet`
sha256 is `5d532f564fb5e6e0...` and `pairs.csv` sha256 is `9e94a67bfb359e28...`.
