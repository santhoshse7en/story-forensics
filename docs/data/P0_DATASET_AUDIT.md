# P0 dataset audit: gaps in the Phase 0 audit, closed

Owner: 02 dataset-intelligence. Date: 2026-12-22. Source: `cinematic-universe/data/tmdb/cinematic.sqlite`, snapshot
2026-12-15 (`_meta.snapshot`), opened with `sqlite3 -readonly` only. This file checks and extends
`docs/PHASE0_AUDIT.md` (not edited). The SQL and raw output are in
`docs/agents/reports/P0-02-dataset-intelligence.md`.

Labels: **Measured** = SQL or API call shown in the report. **Estimate** = drawn from a sample, with a 95% Wilson
interval. **Unverified** = not checked.

## Summary

| # | Question | Result | Agrees with prior audit? |
|---|---|---|---|
| 1 | Empty overviews 198,254 vs 198,494 | 198,254 are NULL. The prior figure used SQLite `trim()`, which strips spaces only: NULL + 240 space-only texts = 198,494. Trimming all whitespace (tab, CR, LF, NBSP) gives 198,511. **Measured** | Explained. The prior number is correct for its (undocumented) rule. |
| 2 | Comparable pool | 431,845 films; 406,429 with `video=0`. Tiers match exactly. **Measured** | Yes |
| 3 | Same title + year groups | 26,233 includes 5,559 groups with **no release date**. Same title + same known year: 20,674 groups, 48,467 films. Sample of 30 dated groups: 3 contain a true or likely duplicate (10%, 95% CI 3.5-25.6%). **Estimate** | Number reproduced, but it overstates "same year" groups |
| 4 | Boilerplate | 4,074 texts / 11,573 films verified. Shared texts are a mix of boilerplate, duplicate records, sequels and remakes. Proposed rule below. **Measured** | Yes |
| 5 | Spoilers in long overviews | n = 60 (pool, >= 300 chars): premise only 22, mid-plot events 23, reveals ending 4, not a story at all 11. **Estimate** | Confirms "endings usually missing" (ending in 6.7%, CI 2.6-15.9%) |
| 6 | Wikipedia plot coverage | 40 sampled pool films with a Wikidata id: 26 have an English Wikipedia article (65%), 21 have a Plot/Synopsis section (52.5%, CI 37.5-67.1%), 16 have one >= 500 bytes of wikitext (40%, CI 26.3-55.4%). **Estimate** | New |
| 7 | Canonical record | Designed below (design only). | New |

New finding not in the prior audit: the "not Documentary" filter lets through many non-stories. 77,222 pool films
(17.9%) have **no genre at all**, and 11 of 60 sampled long overviews in the pool describe concerts, wrestling cards,
DVD box sets or undeclared documentaries (18.3%, CI 10.6-29.9%). **Measured** / **Estimate**.

## 1. Empty overviews

| Rule | Films |
|---|---|
| `overview IS NULL` | 198,254 |
| `overview = ''` | 0 |
| NULL or `trim(overview) = ''` (SQLite default trim, spaces only) | **198,494** (prior audit) |
| NULL or empty after trimming space, tab, CR, LF, NBSP | 198,511 |
| non-NULL, whitespace-only (any of the above) | 257 (237 a single space) |

All **Measured**. The prior audit's 1-39 bucket (51,778) and this one (52,018) differ by the same 240 films: they
moved between "none" and "1-39". Rule for the corpus: normalise first (strip all Unicode whitespace, collapse runs),
then test length. Short non-story texts are common below 40 chars ("Mexican feature film" × 825, "Short film." × 484,
"Hong Kong movie" × 440), so the >= 40 threshold stays.

## 2. Comparable pool

Definition (exact):

```sql
runtime > 40
AND coalesce(adult,0) = 0
AND NOT EXISTS (SELECT 1 FROM movie_genres g WHERE g.tmdb_id = m.tmdb_id AND g.genre_id = 99)  -- 99 = Documentary
-- length = length(trim(overview, ' '||char(9,10,13,160)))
```

| Subset | Films | >= 40 | >= 150 | >= 300 | >= 600 | >= 10 votes | >= 10 votes and >= 300 |
|---|---|---|---|---|---|---|---|
| pool | 431,845 | 403,668 | 305,122 | 158,814 | 38,251 | 91,115 | 34,094 |
| pool, `video = 0` | 406,429 | 380,402 | 287,278 | 147,695 | 34,618 | 89,858 | 33,411 |

**Measured.** Identical to the prior audit. `runtime` has no NULLs; `adult = 1` for 1 film; `video` is NULL for 7.
Of the pool, 77,222 have no genre row, 28,618 are tagged Music and 22,969 TV Movie. The pool needs a non-narrative
filter (section 7).

## 3. Same title + year

| Grouping | Groups | Films |
|---|---|---|
| `lower(title)`, `substr(release_date,1,4)`, NULL year included | **26,233** (prior) | 64,230 |
| of which year is NULL | 5,559 | - |
| `lower(title)`, known year only | 20,674 | 48,467 (16,253 pairs, max group 16) |
| case-sensitive title, known year | 19,039 | 44,168 |

Sample: 30 dated groups, chosen by a fixed hash of the lowest `tmdb_id` (reproducible). Compared director ids,
runtime, language, IMDb id and overview.

| Verdict | Groups | Groups (tmdb_ids) |
|---|---|---|
| True duplicate record | 2 | FUCK TV 644758/1217218 (same 2 directors, same 558-min runtime, same date); 1914 Invasion of Belgium 660083/1654541 (identical overview; copy has runtime 0, no director) |
| Likely duplicate | 1 | The Vampyr: A Soap Opera 295974/1198922 (both describe the 1992 Marschner opera adaptation; runtime 97 vs 115; one has no director) |
| Distinct films | 27 | e.g. Reincarnation 14217 (ja feature) vs 1145065 (6-min experimental short); Missing 2021 (5 unrelated films) |

Duplicate rate: 3/30 groups = 10% (95% CI 3.5-25.6%). **Estimate.** So most same-title-year groups are different
films. Title + year must never be used as a merge key.

Scale check of a cheap duplicate signal over all 40,263 within-group pairs (dated groups): 623 pairs share a director,
313 share an identical overview (>= 40 chars), 799 have either (2.0% of pairs). **Measured.** This signal catches 2 of
the 3 sample duplicates (misses Vampyr, whose copy has no director). Proposal: flag pairs with same title + year AND
(shared director OR identical overview) as `dup_candidate`; keep the record with more metadata (IMDb id, vote_count,
runtime > 0) as canonical; never delete, only mark.

## 4. Boilerplate overviews

| Identical overview (>= 40 chars) shared by | Distinct texts | Films |
|---|---|---|
| >= 2 films | 4,074 | 11,573 |
| >= 3 films | 919 | 5,263 |
| >= 5 films | 328 | 3,309 |
| >= 10 films | 106 | 1,906 |

**Measured**, matches the prior audit. Top texts: fitness series (82, 67, 49, 39 films), "Experimental work by Isao
Yamada" (51), "Combat Bulletin" newsreels (49), "Erotic-drama distributed by Nikkatsu for home video" (45).

A 20-pair sample of texts shared by exactly 2 pool films (>= 150 chars) is a mix: duplicate records (1914 Invasion of
Belgium, Rendez-Vous, Nightwish making-of), sequels/parts (Lost in the Jungle 1/2, Spade parts 1/2) and **genuine
remakes/adaptations that reuse one synopsis** (The Lion in Winter 1968 vs 2003; Hamlet 1970 vs 2004; Attila opera
recordings). **Measured** (sample read, not a rate).

Proposed rule:

1. `boilerplate = true` when the normalised overview is shared by **>= 3** films. Text excluded from retrieval
   indexes and from similarity evidence; record kept. Effect: 5,263 films corpus-wide, 715 in the pool >= 150 chars.
2. `shared_overview_count = 2`: text kept, but an exact text match between the two films is reported as
   "same source synopsis", never as narrative evidence, and the pair goes to the duplicate check (section 3). Effect:
   pool >= 150 chars with any shared text: 2,206 films.
3. Re-compute on normalised text (case, whitespace) at build time. The counts above use raw text.

## 5. Spoilers and endings

Sample: 60 pool films with overview >= 300 chars, fixed hash order (reproducible). One reader (this agent),
single pass, so the labels are a judgement. **Estimate.**

| Class | Count | Share (95% CI) | tmdb_ids |
|---|---|---|---|
| Premise only | 22 | 36.7% (25.6-49.3) | 76625, 445533, 1122049, 767912, 213996, 90842, 1398453, 844537, 167467, 213442, 582350, 474521, 766804, 197563, 658975, 89734, 1812782, 828104, 274188, 427992, 12555, 1212337 |
| Includes mid-plot events | 23 | 38.3% (27.1-51.0) | 584566, 307608, 215104, 814995, 1199228, 245200, 106167, 305946, 28988, 521050, 290067, 1582353, 443871, 305392, 43759, 382017, 243538, 258863, 1289516, 504617, 1396791, 42651, 380909 |
| Reveals ending or twist | 4 | 6.7% (2.6-15.9) | 1799673 (characters die), 1753144 (father relents), 1105616 (servant confesses to the murder), 212888 (rescue, imprisonment, return for vengeance) |
| Not a narrative | 11 | 18.3% (10.6-29.9) | 14771 (sketch compilation), 76071 (music box set), 1506836 (DVD series blurb), 522158 (doc), 120938 (kids' episodes), 274742 (opera recording), 1551149 (doc), 1181687 (horror footage compilation), 412113 (wrestling card), 1227108 (credits only), 519388 (doc) |

Borderline: 307608 says the climax is set up "to finally unite" the lovers; 245200 ends with "their holidays are
over". Both counted as mid-plot. Of the 49 narrative texts, 4 (8.2%, CI 3.2-19.2%) reveal an ending.

Consequence: even the longest TMDB overviews rarely contain endings. Ending/twist comparison needs another source;
"no ending in source" is never a difference. 6 of the 11 non-narratives have no genre row (see section 2).

## 6. Wikipedia plot coverage

Sample: 40 pool films with a Wikidata id, fixed hash order (list in the report). Pool films with a Wikidata id:
205,365 (82,446 with >= 10 votes). **Measured.**

Method: 1 Wikidata `wbgetentities` call (enwiki sitelinks for all 40 ids); then enwiki section data for 9 articles via
`action=parse&prop=sections`; Wikipedia then rate-limited the per-page calls, so the other 17 were read with one
batched `action=query&prop=revisions&rvprop=content` call and their level-2 headings parsed locally. A Plot section is
a level-2 heading matching plot / synopsis / premise / story / summary. Size = wikitext bytes from that heading to the
next level-2 heading.

| Step | Count | Share of 40 (95% CI) |
|---|---|---|
| Has an enwiki article | 26 | 65.0% (49.5-77.9) |
| Article has a Plot/Synopsis/Premise section | 21 | 52.5% (37.5-67.1) |
| That section is >= 500 bytes of wikitext | 16 | 40.0% (26.3-55.4) |

All **Estimate** (n = 40). Of the 26 articles, 21 have a plot section (80.8%, CI 62.1-91.5). Plot section sizes
(bytes): 42, 116, 161, 363, 377, 871, 924, 1,036, 1,177, 1,227, 1,313, 1,318, 1,346, 1,609, 1,818, 2,112, 2,350,
2,515, 2,908, 3,251, 3,839. Median ~1.3 kB, roughly 4x a 300-char overview, before markup is stripped. Articles
without one: Hosts (film), The Hidden One, I'm Not Mata Hari, The Man Who Woke Up (1918 film), Soothrakkaran.

Scaled to the 205,365 pool films with a Wikidata id: about 80k (CI ~54-114k) have a usable (>= 500 bytes) English
plot. **Estimate**, wide. Caveats: small sample; it is mostly obscure films (median 4 votes), so the >= 10-vote tier
should score higher; non-English Wikipedias (ta, te, ml, hi ...) not checked; wikitext bytes are not prose length;
pool films without a Wikidata id (226,480) were not sampled and likely have lower coverage. Measure properly from the
enwiki dump offline (no rate limits, and it pins a revision id for provenance). Revision ids of the 17 batched
articles were recorded in the report.

Network notes: Python `urllib` failed TLS verification on this Mac (no CA bundle); `curl` worked. Requests used:
about 60 of the 100 allowed (1 Wikidata, 9 useful parse calls, 1 useful batch call; the rest failed on TLS or rate
limit). No retry loop.

## 7. Canonical corpus record (design only, nothing built)

One row per TMDB film, in `data/corpus/<build_id>/corpus.parquet` (gitignored).

| Group | Field | Source / rule |
|---|---|---|
| Identity | `record_id` | `tmdb:movie:<tmdb_id>` |
| | `tmdb_id`, `imdb_id`, `wikidata_id` | `movies`, `external_ids` (keep only `Q\d+`) |
| | `title`, `original_title`, `original_language`, `release_date`, `year` | `movies`; `year` NULL when no date |
| Metadata | `runtime`, `genres[]`, `keywords[]`, `director_ids[]`, `writer_ids[]`, `countries[]`, `collection_id`, `vote_count`, `popularity`, `video`, `adult` | `movies`, `movie_genres`, `movie_keywords`, `crew` (job = Director; department = Writing), `movie_countries` |
| Text | `overview_raw` | `movies.overview` unchanged |
| | `overview_norm` | NFC; CR (`^M`) and NBSP to space; collapse whitespace; trim |
| | `overview_len` | `len(overview_norm)` in characters |
| | `overview_md5` | MD5 of `overview_norm` UTF-8 (same idea as `story_embed/text_md5.npy`, which hashes its composed input text) |
| | `tagline_norm`, `tagline_md5` | same rules |
| Provenance | `source` = `tmdb`, `source_field` = `movies.overview` | constant per text field |
| | `snapshot_date` | `_meta.snapshot` (2026-12-15) |
| | `source_built_utc` | `_meta.built_utc` |
| | `source_db_sha256` (optional, slow) or file size + mtime | of `cinematic.sqlite` |
| | `build_id`, `build_utc`, `builder_git_sha`, `schema_version` | the build run |
| Quality | `text_tier` | `none` / `lt40` / `40_149` / `150_299` / `300_599` / `600p` on `overview_len` |
| | `shared_overview_count` | films with the same `overview_md5` |
| | `boilerplate` | `shared_overview_count >= 3` |
| | `dup_candidate_of` | canonical `tmdb_id` when same title + year AND (shared director OR same `overview_md5`) |
| | `non_narrative_suspect` | Documentary/Music genre, or no genre AND keyword/text cues (concert, live at, making of, workout, box set, wrestling) — rule to be tested on a labelled sample |
| | `in_pool` | section 2 definition AND NOT boilerplate AND NOT non_narrative_suspect AND `video = 0` (proposal) |
| Later | `wiki_title`, `wiki_lang`, `wiki_revid`, `plot_text`, `plot_md5`, `plot_licence` = CC BY-SA 4.0, `plot_url` | Wikipedia dump, only after owner approval |

Quality rules for a build to pass:

1. Row count equals `_meta.films`; `tmdb_id` unique.
2. Every non-empty `overview_raw` has `overview_md5`; same text gives same hash across builds.
3. Incremental embedding/indexing reuses vectors where (`tmdb_id`, `overview_md5`) is unchanged.
4. Tier counts reproduce this audit within the snapshot (e.g. pool >= 150 = 305,122 before new filters).
5. No record is dropped for quality; flags only. Retrieval decides what to exclude.
6. No text leaves the machine (TMDB licence: private, not for redistribution).

## Not checked

- Normalised-text (case-folded) boilerplate counts. Inter-rater agreement for section 5 (one reader).
- Non-English Wikipedias. Wikipedia coverage for the >= 10-vote tier and for pool films without a Wikidata id.
- Precision of the `non_narrative_suspect` rule (designed, not tested).
