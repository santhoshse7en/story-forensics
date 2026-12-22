# P1 data architecture: corpus, pool, tiers, incremental build, site subset

Owner: 02 dataset-intelligence. Date: 2026-12-22. Status: **design + measurements; nothing built at scale.**
Inputs: ADR 0002 (static site, movies only, `video=1` excluded, Wikipedia conditional), `docs/data/P0_DATASET_AUDIT.md`.
Source: `../cinematic-universe/data/tmdb/cinematic.sqlite`, snapshot 2026-12-15, attached with `?mode=ro` only.

Labels: **Measured** (command below), **Sourced** (citation), **Estimate**, **Unverified**.

Reproduce every Measured number in sections 2, 3 and 5 from the repo root:

```sh
S=<scratch dir>   # never inside cinematic-universe
sqlite3 $S/work.db < pipelines/corpus/p1/pool_flags.sql       # ~12 s, builds flag tables in $S/work.db
sqlite3 $S/work.db "select primary_reason, count(*) from fr group by 1"
python3 -I pipelines/corpus/p1/site_sample.py $S                # 10k-film JSON samples + gzip sizes
```

The SQL attaches the source as `file:...cinematic.sqlite?mode=ro` and writes only to the scratch `work.db`.
Sanity check: the SQL reproduces the P0 numbers exactly (P0 pool >= 150 chars = 305,122; with `video = 0` =
287,278; boilerplate 919 texts / 5,263 films; 799 duplicate-candidate pairs). **Measured.**

## 1. Corpus schema (movies only)

One row per TMDB film (all 1,287,230, none dropped), `data/corpus/<build_id>/corpus.parquet` (gitignored). TV tables
are not read. Exclusion is a flag, not a deletion (ADR 0002 decision 2).

| Group | Column | Type | Rule / source |
|---|---|---|---|
| Identity | `record_id` | string | `tmdb:movie:<tmdb_id>` |
| | `tmdb_id` | int64, unique | `movies.tmdb_id` |
| | `imdb_id` | string, nullable | `movies.imdb_id` (join key only; IMDb ratings never read into the corpus) |
| | `wikidata_id` | string, nullable | `external_ids.wikidata_id`, kept only if `^Q\d+$` |
| | `title`, `original_title` | string | `movies` |
| | `original_language` | string (ISO 639-1; TMDB also uses `cn`) | `movies` |
| | `release_date` | date, nullable; `year` int16 nullable | `movies`; `year` NULL when no date |
| Metadata | `runtime_min` | int16, nullable | `movies.runtime`; **0 stored as NULL** (missing, not short) |
| | `genre_ids` | list<int16> | `movie_genres` ordered by `order` |
| | `keyword_ids` | list<int32> | `movie_keywords` ordered |
| | `director_ids`, `writer_ids` | list<int64> | `crew` (job = Director; department = Writing) |
| | `country_codes` | list<string> | `movie_countries` |
| | `collection_id` | int64, nullable | `movies` |
| | `vote_count`, `popularity` | int32, float32 | `movies` (internal ranking only, see section 5) |
| | `video`, `adult` | bool, nullable | `movies`; `video` NULL for 7 films |
| Text | `overview_raw` | string | `movies.overview` unchanged |
| | `overview_norm` | string | NFC; CR and NBSP to space; collapse all Unicode whitespace; trim |
| | `overview_len` | int32 | characters of `overview_norm` |
| | `overview_md5` | binary(16) | MD5 of `overview_norm` UTF-8 |
| | `tagline_norm`, `tagline_md5` | string, binary(16) | same rules |
| | `embed_input_md5` | binary(16) per model input template | MD5 of the exact string given to an embedder (section 4) |
| Provenance | `source` | string | `tmdb` |
| | `source_fields` | string | `movies.overview,movies.tagline` |
| | `snapshot_date` | date | `_meta.snapshot` = 2026-12-15 |
| | `source_built_utc` | timestamp | `_meta.built_utc` = 2026-12-15T04:15:51+00:00 |
| | `source_db_size`, `source_db_mtime` | int64, timestamp | of `cinematic.sqlite` (cheap); full SHA-256 optional |
| | `build_id`, `build_utc`, `builder_git_sha`, `schema_version` | string/timestamp | the build run |
| Quality | `text_tier` | enum | `none` / `lt40` / `40_149` / `150_299` / `300_599` / `600p` |
| | `shared_overview_count` | int32 | films with the same `overview_md5` |
| | `dup_canonical_id` | int64, nullable | set on the non-canonical member (section 2, rule 8) |
| | `non_narrative_suspect` | bool | section 2, rule 9 |
| | `stage_recording` | bool | informational (opera/theatre/ballet keywords); **not** an exclusion |
| | `exclusion_reasons` | list<enum> | **every** rule that fires, not just the first |
| | `primary_exclusion` | enum, nullable | first reason by the fixed precedence in section 2; NULL = in pool |
| | `in_pool` | bool | `primary_exclusion IS NULL` |
| | `tier` | enum | `dense_dna` / `dense` / `lexical` / `none` (section 3) |

Build checks (fail the build if violated): row count = `_meta.films`; `tmdb_id` unique; every non-empty
`overview_raw` has an `overview_md5`; same text gives the same hash across builds; P0/P1 counts reproduce for this
snapshot; no row dropped.

## 2. Pool definition and exclusion reasons

Rules are evaluated for every film; all firing reasons are stored. The waterfall below assigns each film to its
**first** reason in this fixed order so the counts add up to the catalogue.

| # | Reason (enum) | Rule | Films, primary reason | Films, any reason |
|---|---|---|---|---|
| 1 | `adult` | `adult = 1` | 1 | 1 |
| 2 | `video` | `video = 1` (ADR 0002) | 67,380 | 67,380 |
| 3 | `documentary` | genre 99 | 239,130 | 247,546 |
| 4 | `runtime_missing` | `runtime = 0` | 223,701 | 297,784 |
| 5 | `runtime_le_40` | `runtime` 1-40 | 350,589 | 443,047 |
| 6 | `overview_lt_150` | trimmed overview < 150 chars (incl. NULL) | 119,151 | 569,520 |
| 7 | `boilerplate` | trimmed overview (>= 40 chars) shared by >= 3 films | 596 | 5,263 |
| 8 | `duplicate` | same `lower(title)` + known year AND (shared director OR identical overview >= 40), not the canonical member | 109 | 786 |
| 9 | `non_narrative_suspect` | see below | 6,949 | 27,677 |
| | **in pool** | none of the above | **279,624** | |
| | total | | 1,287,230 | |

All **Measured** (`select primary_reason, count(*) from fr group by 1`; "any reason" = `sum(r_*)` over `fl`).
Canonical member for rule 8: has IMDb id, then higher `vote_count`, then `runtime > 0`, then lower `tmdb_id`.
"Trimmed" in SQL strips space, tab, CR, LF and NBSP at the ends only; the Python build will also collapse inner
whitespace and NFC-normalise, so rules 6-7 may move by a few films. **Unverified** until the build exists.

Effect relative to P0: P0 pool >= 150 chars was 305,122; with `video = 0` 287,278; after boilerplate, duplicate and
non-narrative rules 279,624 (-7,654). **Measured.**

### Rule 9: `non_narrative_suspect`

Fires only when the film has **no story-bearing genre** (all its genres are in {Music, TV Movie, Comedy, Action}, or
it has none) AND at least one cue:
- keyword ids for concerts, live performance, stand-up, wrestling events, behind the scenes / making of, music video,
  compilations, fitness/workout (36 ids, listed in `pool_flags.sql`);
- title contains `live at`, `live in`, `in concert`, `concert`, ` tour`, `wwe `, `wrestlemania`, `making of`, `workout`;
- overview contains `live concert`, `concert film`, `recorded live`, `stand-up special`, `comedy special`,
  `pay-per-view`, `wrestling event`, `behind the scenes`, `workout`, `setlist`/`set list`, `tracklist`/`track list`.

The genre gate keeps narrative films that merely carry a cue keyword (e.g. a Drama tagged `wrestling`).

**Precision test** (one reader, this agent; fixed hash order `(tmdb_id*2654435761) % 2^32`; n = 60 films whose
primary reason is rule 9):

| Verdict | n | tmdb_ids |
|---|---|---|
| Non-narrative (concert, stand-up special, wrestling event, behind-the-scenes, retrospective) | 54 | e.g. 54730, 20905, 359244, 1604970, 1628459, 32694 |
| Ambiguous | 2 | 1486305 Mind Melters 27 (short compilation), 960753 Chop Chop Show (mockumentary) |
| Narrative, wrongly flagged | 4 | 1042077 Kunioka Gaiden, 1666232 The Making of 'Jesus Diabetes', 341012 Popstar: Never Stop Never Stopping, 571721 The Last Hangover |

Precision 54/60 = 90.0% (95% Wilson CI 79.9-95.3) counting ambiguous as wrong; 56/60 = 93.3% (84.1-97.4) counting
them as right. **Estimate.** False positives come from title cues ("making of", "tour") on comedies.

**Residual check** (same method, different hash `(tmdb_id*2246822519) % 4294967291`, n = 60 in-pool films): 3 clear
non-narratives remain (490615 Christmas Tree Lighting, 1760615 undeclared documentary, 1731150 Wynton Marsalis
performance) = 5.0% (CI 1.7-13.7); 1 ambiguous (1742348 Thomas & Friends compilation); 3 staged opera/theatre
recordings (1079353, 1766214, 796182), which are narrative and stay in. **Estimate.** P0 measured 18.3% non-stories in
a comparable sample before this rule (different sample frame: overview >= 300), so the rule helps, but this is not a
like-for-like comparison. Recall was not measured on a labelled set.

### Open items for 00 / owner (not decided here)
- **Runtime unknown.** 60,275 films have `runtime = 0` but pass every other rule (3,033 in the 7 Indian languages;
  503 with >= 10 votes). A 12-film read shows most are narrative features. Option: admit them as
  `runtime_unknown` instead of excluding. **Measured** (count) / **Estimate** (read).
- `video = 1`: 30,499 of the 67,380 have an overview >= 150 and no Documentary genre; 9,901 also match rule 9.
  Excluded per ADR 0002; recorded so the decision can be revisited. **Measured.**

### Indian-language counts in the final pool (Measured)

| Language | Pool | Overview >= 300 | >= 10 votes | >= 10 votes and >= 300 |
|---|---|---|---|---|
| hi | 4,960 | 2,137 | 1,295 | 391 |
| ta | 3,196 | 750 | 533 | 91 |
| ml | 2,755 | 659 | 575 | 98 |
| te | 2,285 | 635 | 415 | 113 |
| bn | 2,080 | 737 | 95 | 38 |
| kn | 1,521 | 333 | 42 | 9 |
| mr | 689 | 237 | 24 | 12 |
| **7 total** | **17,486** (6.3% of pool) | 5,488 | 2,979 | 752 |

Language is `original_language`, so Hindi-dubbed or multilingual releases count once. A vote-count gate removes
most Indian films (752 of 17,486 survive >= 10 votes and >= 300), so tiers below do not rely on votes alone.

## 3. Tiers

| Tier | Definition | Films | What it gets |
|---|---|---|---|
| `dense_dna` (V1) | in pool AND overview >= 300 AND (>= 10 votes OR one of the 7 Indian languages) | 37,841 | dense embedding + BM25 + Story DNA |
| `dense` | in pool, rest | 241,783 | dense embedding + BM25 + precomputed neighbours |
| `lexical` | passes rules 1-5 but overview 40-149 chars | 93,124 (5,412 Indian-7) | BM25 / title search only; never a comparison candidate |
| `none` | everything else | 914,482 | kept in corpus for audit; not published |

Counts **Measured** (`dense` = 279,624 - 37,841; `none` = 1,287,230 - 279,624 - 93,124; the `lexical` count
does not apply rules 7-9, so it is an upper bound). Pool sub-counts for planning: overview >= 300: 143,187;
>= 600: 33,214; >= 10 votes: 69,667; >= 25: 40,426. **Measured.**

Story DNA tier is the expensive one (qwen2.5:7b, local). Its throughput on this machine is **not measured**; 04
must time a 100-film batch before the tier size is fixed. Expanding `dense_dna` to all in-pool films with overview
>= 300 would be 143,187 films. Note (P0): overviews are mostly premise-only (ending present in 6.7% of a sample), so
Story DNA from TMDB text alone will be thin; Wikipedia plots (section 6) would change that.

## 4. Incremental rebuild

Pattern reused from `cinematic-universe/scripts/model/build_story_embeddings.py` (read, not modified): vectors are
stored with parallel `tmdb_ids.npy` and `text_md5.npy` (S16); a run reuses the cached row for every
`(tmdb_id, md5)` pair, wherever it now sits, and discards the cache when `meta.json` shows a different model or
max sequence length (lines 62-72, 91-95). **Sourced** (file). Its MD5 is over the composed input
("Genres ... Themes ... Story ..."), so a genre edit forces a re-embed. We keep that property explicitly.

Design:

1. **Snapshot gate.** Read `_meta.snapshot`, `_meta.built_utc`, file size and mtime. Unchanged: stop.
2. **Corpus build** (full, cheap): recompute all rows and flags. Flags 7-9 are global (depend on other films), so
   they are always recomputed; the full flag pass took ~12 s in SQL. **Measured** (`.timer`, ~11.6 s wall).
3. **Diff** against the previous `corpus.parquet` on `tmdb_id`: `added`, `removed`, `overview_changed`
   (`overview_md5`), `meta_changed` (hash over title, year, genre_ids, keyword_ids, director_ids, runtime),
   `pool_changed` (`in_pool` or `tier` flipped), `unchanged`. Written to `data/corpus/<build_id>/diff.parquet`.
4. **Artefact caches**, each keyed on the exact input hash plus a model/prompt fingerprint:
   - embeddings: `(tmdb_id, embed_input_md5)` + `{model_id, model_revision, template_version, max_seq, dtype}`;
   - BM25: rebuilt in full (cheap) or per shard containing a changed film;
   - Story DNA: `(tmdb_id, overview_md5 [+ plot_md5])` + `{ollama model tag + digest, prompt_version, schema_version}`;
   - neighbours: recomputed for changed films and for any film whose stored neighbour list contains a changed or
     removed id. A full kNN over cached vectors is the simple fallback.
5. **Site export**: shards are content-addressed (file name contains the hash of its bytes); the manifest lists
   shard hashes, `snapshot_date`, `build_id`, model fingerprints. Unchanged shards keep their name, so browsers and
   the Pages deploy only fetch what changed. (Shard layout is 07's contract; this is the data-side requirement.)
6. Removed films stay in `corpus.parquet` history (`removed_in_build`), never silently disappear from reports.

## 5. Site subset (what the public site needs per film)

Measured on 10,000 in-pool films (hash-ordered sample; mean overview length 358.8 vs pool 358.9, **Measured**),
compact JSON array of objects, UTF-8, `ensure_ascii=False`. gzip level 9 (Python); brotli quality 11 (Node 24
`zlib.brotliCompressSync`). Files only in the scratch dir.

| Variant | Fields | Bytes/film raw | gzip | brotli |
|---|---|---|---|---|
| L0 identity | `id, t` title, `ot` original title (only if different), `y` year, `l` language, `g` genre ids | 82.5 | 29.3 | 22.7 |
| L1 + runtime, up to 2 director names | L0 + `rt`, `d` | 113.8 | 41.9 | 31.7 |
| L2 + overview excerpt (<= 200 chars, word boundary) | L1 + `x` | 315.4 | 131.9 | 96.3 |
| L3 + full overview | L1 + full `x` | 480.5 | 201.2 | 145.7 |
| L4 + poster path | L3 + `p` | 517.0 | 228.6 | 168.1 |

Scaled to the 279,624-film pool (**Estimate**, linear scaling of the measured per-film sizes):

| Variant | Raw MB | gzip MB | brotli MB |
|---|---|---|---|
| L0 | 23.1 | 8.2 | 6.3 |
| L1 | 31.8 | 11.7 | 8.9 |
| L2 | 88.2 | 36.9 | 26.9 |
| L3 | 134.4 | 56.3 | 40.7 |
| L4 | 144.6 | 63.9 | 47.0 |

Adding the 93,124 `lexical` films raises raw totals to at most 30.7 / 42.4 / 117.6 / 179.1 / 192.7 MB (upper bound:
their overviews are shorter than the pool average). Sharding costs little: 500-film shards add 1.3-4.3% to gzip size,
2,000-film shards 0.3-1.0%. **Measured** (L1-L3).

Notes for 07/08/10:
- The 1 GB Pages limit applies to stored bytes. Whether Pages serves brotli, or only gzip, from uncompressed files
  is **Unverified** (10 to check). Storing pre-compressed shards and decompressing in the browser is an option for
  07/08.
- Not in these numbers: neighbour lists, BM25 index, Story DNA, embeddings. These belong to 03/04/07 budgets.
- Genres are ids; the 19 genre names are one small lookup file.

**Licence flags (decision owned by 10, not made here).** Never published: `imdb_rating`, `imdb_votes`, raw dumps
(ADR 0002). Needs 10's assessment before publication:

| Field | Why it is flagged |
|---|---|
| `x` overview (excerpt or full) | TMDB user-contributed text; redistribution and caching clauses **Unverified** (ADR 0002). Full text is the largest and riskiest field; L2 excerpt and L1 (no text) are fallbacks. |
| `t`, `ot`, `y`, `l`, `g`, `rt` | Factual metadata, but taken from TMDB as a compiled set; terms on bulk redistribution **Unverified**. |
| `d` director names | From TMDB `people`; same question. |
| `p` poster path | Only a path; images would load from TMDB's CDN (third-party request, image rights). |
| `vote_count`, `popularity` | Kept offline for ranking; publish only if needed and cleared. |
| any Wikipedia-derived text | CC BY-SA; needs per-text attribution and share-alike handling (section 6). |

## 6. Wikipedia as a conditional second source (data model only)

No download. Nothing here is built until the owner approves after 10's licensing assessment (ADR 0002 decision 3).

Table `wiki_plot` (one row per film per language edition per build), `data/wiki/<dump_date>/wiki_plot.parquet`:

| Column | Type | Notes |
|---|---|---|
| `tmdb_id` | int64 | join to corpus |
| `wikidata_id` | string | from `external_ids`; sitelink resolution via Wikidata (Wikidata is CC0, **Unverified** here) |
| `match_method`, `match_confidence` | enum, float | `wikidata_sitelink` (preferred) / `title_year` (needs review) |
| `wiki_lang` | string | `en` first; `hi, ta, te, ml, kn, bn, mr` later (coverage unmeasured) |
| `page_id`, `page_title` | int64, string | |
| `revision_id`, `revision_timestamp` | int64, timestamp | pins the exact text |
| `dump_name`, `dump_date`, `dump_sha1` | string, date, string | e.g. `enwiki-YYYYMMDD-pages-articles` |
| `section_heading` | string | matched heading (Plot / Synopsis / Premise / Summary) |
| `plot_wikitext_bytes` | int32 | before markup strip |
| `plot_text_norm`, `plot_len`, `plot_md5` | string, int32, binary(16) | after markup strip, same normalisation as section 1 |
| `licence` | string | `CC BY-SA 4.0` (Wikipedia text licence; **Unverified** this session, 10 to confirm, incl. older CC BY-SA 3.0/GFDL revisions) |
| `licence_url` | string | licence deed URL |
| `source_url` | string | `https://<lang>.wikipedia.org/w/index.php?oldid=<revision_id>` |
| `attribution` | string | one per text, see below |
| `modifications` | string | e.g. `markup removed; truncated to N chars` |

Attribution string template (stored, shown wherever the text or an excerpt of it appears):

```
Plot text from "<page_title>", Wikipedia (<wiki_lang>), revision <revision_id> (<revision_timestamp>),
<source_url>, by Wikipedia contributors, licensed CC BY-SA 4.0 (<licence_url>). Changes: <modifications>.
```

Open licensing questions for 10 (not decided here): whether Story DNA or embeddings derived from CC BY-SA text are
adaptations that inherit share-alike; whether excerpts shown in comparisons need the full attribution inline or
via a per-film credits view; how attribution survives sharding.

## Not checked
- Recall of rule 9 on a labelled set; inter-rater agreement (one reader).
- Normalised-text effect on rules 6-7 (SQL used end-trim only).
- Story DNA throughput; non-English Wikipedia coverage; Pages compression behaviour.
