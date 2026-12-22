# P0-02 dataset-intelligence report

Agent: 02 dataset-intelligence. Date: 2026-12-22. Deliverable: `docs/data/P0_DATASET_AUDIT.md`.

## Objective

Close the P0 gaps in `docs/PHASE0_AUDIT.md` with measured SQL: empty-overview discrepancy, comparable pool,
same-title-year duplicates, boilerplate rule, spoiler rate, Wikipedia plot coverage, and a canonical record design.

## Files inspected

- `.agents/roles/02-dataset-intelligence.md`, `AGENTS.md`, `docs/PHASE0_AUDIT.md` (read only, not edited)
- `cinematic-universe/data/tmdb/cinematic.sqlite` (`sqlite3 -readonly`): `_meta`, `movies`, `movie_genres`, `genres`,
  `crew`, `external_ids`
- `cinematic-universe/scripts/model/build_story_embeddings.py` (grep for the MD5 cache pattern only)

## Findings

1. **Measured.** 198,254 overviews are NULL; none are `''`. The prior 198,494 = NULL + 240 texts that are empty
   after SQLite's default `trim()` (spaces only). Trimming tab/CR/LF/NBSP too gives 198,511. 257 non-NULL texts are
   whitespace only.
2. **Measured.** Pool = 431,845 (matches prior); `video = 0` subset 406,429. All tiers match the prior audit.
   77,222 pool films have no genre row, so "not Documentary" does not exclude them.
3. **Measured / Estimate.** The prior 26,233 includes 5,559 groups whose year is NULL. Dated same-title-year groups:
   20,674 (48,467 films). Sample of 30 dated groups: 2 true + 1 likely duplicate = 10% (CI 3.5-25.6%). Shared
   director OR identical overview flags 799 / 40,263 within-group pairs (2.0%).
4. **Measured.** Boilerplate 4,074 texts / 11,573 films confirmed. Proposed rule: text shared by >= 3 films is
   boilerplate (5,263 films; 715 in pool >= 150 chars). Text shared by exactly 2 films is often a duplicate, sequel
   or a remake reusing one synopsis, so flag it, do not drop it.
5. **Estimate** (n = 60, one reader). Premise only 22, mid-plot 23, ending/twist 4 (6.7%), non-narrative 11 (18.3%).
6. **Estimate** (n = 40). enwiki article 26/40 (65%), Plot section 21/40 (52.5%), Plot >= 500 bytes 16/40 (40%,
   CI 26-55%). About 80k of the 205,365 pool films with a Wikidata id (CI ~54-114k).
7. Canonical record and quality rules designed (deliverable section 7). Nothing built.

Disagreements with the prior audit: (a) "26,233 same title + year groups" counts undated films as same-year; the
dated figure is 20,674. (b) The empty count depends on an undocumented trim rule. (c) The pool is not clean narrative
features: ~18% of long overviews in it are non-stories, which the prior audit did not flag.

## Evidence (SQL + output)

`DB=.../cinematic-universe/data/tmdb/cinematic.sqlite`; all queries `sqlite3 -readonly $DB`. Temp tables were
created in the connection's TEMP schema only (in-memory/temp file); the DB file was not written.

### E1 Empty overviews

```sql
select sum(overview is null), sum(overview=''),
 sum(overview<>'' and trim(overview,' '||char(9,10,13,160))=''),
 sum(length(overview) between 1 and 39),
 sum(coalesce(length(trim(overview,' '||char(9,10,13,160))),0)=0),
 sum(coalesce(length(trim(overview)),0)=0) from movies;
```
```
null 198254 | empty_str 0 | ws_only 257 | len1_39 52018 | empty_after_full_trim 198511 | trim_space_only 198494
```
Whitespace-only by first bytes: `20` 237, `0D0A` 8, `0A` 8, others 4. Top short texts (< 40): "Mexican feature
film" 825, "Short film." 484, "Hong Kong movie" 440, "hong kong film" 416.

### E2 Pool

```sql
WITH pool AS (SELECT m.tmdb_id, m.video, m.vote_count,
  length(trim(m.overview,' '||char(9,10,13,160))) AS L FROM movies m
  WHERE m.runtime > 40 AND coalesce(m.adult,0) = 0
  AND NOT EXISTS (SELECT 1 FROM movie_genres g WHERE g.tmdb_id=m.tmdb_id AND g.genre_id=99))
SELECT count(*), sum(L>=40), sum(L>=150), sum(L>=300), sum(L>=600), sum(vote_count>=10),
  sum(vote_count>=10 AND L>=300) FROM pool;   -- and again WHERE coalesce(video,0)=0
```
```
all     | 431845 | 403668 | 305122 | 158814 | 38251 | 91115 | 34094
video=0 | 406429 | 380402 | 287278 | 147695 | 34618 | 89858 | 33411
```
Flags: adult=1: 1; video=1: 67,380; video NULL: 7; runtime NULL: 0. Pool
without any genre: 77,222; Music: 28,618; TV Movie: 22,969.

### E3 Title + year

```sql
SELECT count(*), sum(c), sum(y is null) FROM (SELECT lower(title) t, substr(release_date,1,4) y, count(*) c
  FROM movies GROUP BY 1,2 HAVING c>1);                    -- 26233 | 64230 | 5559 null-year groups
-- same with WHERE release_date IS NOT NULL:               -- 20674 | 48467 (16253 pairs, max 16)
-- case-sensitive title, dated:                            -- 19039 | 44168
```
Sample: 30 dated groups `ORDER BY (min_tmdb_id*2654435761) % 1000003 LIMIT 30`, with title, date, language,
runtime, imdb_id, Director person_ids, vote_count, overview prefix. Verdicts in the deliverable, section 3.

Pair-level heuristic (dated groups; temp tables `tg`, `td` = Director rows):
```
pairs 40263 | shared_director 623 | same_overview(>=40) 313 | either 799
```

### E4 Boilerplate

```sql
CREATE TEMP TABLE dup AS SELECT overview ov, count(*) c FROM movies WHERE length(overview)>=40
  GROUP BY overview HAVING c>1;
```
```
>=2: 4074 texts 11573 films | >=3: 919/5263 | >=5: 328/3309 | >=10: 106/1906
pool (>=150 chars) films whose text is in dup: 2206; with c>=3: 715
```
Top: 82 (fitness), 67 (Transform :20), 51 (Isao Yamada), 49 (Combat Bulletin), 49 (Tai Cheng), 45 (Nikkatsu).
20 sampled c=2 pairs (>= 150 chars, runtime > 40) read; mix described in the deliverable.

### E5 Spoiler sample

```sql
SELECT tmdb_id, title, overview FROM movies m WHERE runtime>40 AND coalesce(adult,0)=0
 AND length(trim(overview))>=300 AND NOT EXISTS (SELECT 1 FROM movie_genres g WHERE g.tmdb_id=m.tmdb_id AND g.genre_id=99)
 ORDER BY (tmdb_id*2654435761)%1000003 LIMIT 60;
```
Classification with all 60 tmdb_ids: deliverable section 5. Genres of the 11 non-narratives: 6 have none; others
Comedy, Animation/Family, Music, Horror; 1 has `video=1`.

### E6 Wikipedia

Pool films with `wikidata_id LIKE 'Q%'`: 205,365 (>= 10 votes: 82,446). Sample (tmdb_id|QID), same hash order:
430762|Q125145070 292283|Q15271026 584566|Q56394144 307608|Q7285531 738370|Q111439608 45975|Q3824427
476737|Q10539033 1476740|Q135226835 199779|Q3824921 353583|Q106717031 215104|Q7304494 1230432|Q12991302
430208|Q26963361 291729|Q120333509 14771|Q1983756 445533|Q3413933 599337|Q64768375 1753144|Q30601986
337704|Q17022415 768466|Q111837770 199225|Q7739555 1199228|Q10681318 660637|Q86659327 91396|Q3520515
245200|Q1253178 1675965|Q14955326 260525|Q18636517 1122049|Q15270642 14217|Q873573 29542|Q2906942
614108|Q142124864 44867|Q4655672 60192|Q487376 490954|Q4004558 783237|Q20649717 213996|Q4444017
1506282|Q135987690 1229324|Q30314579 106167|Q66842523 259971|Q2368040

Calls (curl, User-Agent `StoryForensics-audit/0.1`):
1. `wikidata.org/w/api.php?action=wbgetentities&props=sitelinks&sitefilter=enwiki&ids=<40 ids>` → 26 enwiki titles.
2. `en.wikipedia.org/w/api.php?action=parse&page=<t>&prop=sections` ×26 (first via Python: TLS
   `CERTIFICATE_VERIFY_FAILED`, no data; then via curl: 9 answered, 17 returned "You are making too many requests").
3. One `action=query&prop=revisions&rvprop=content|ids&rvslots=main&titles=<17 titles>` (POST) → all 17 returned.

Plot section bytes: Raja Rani (1956) 1227, Hosts none, C-Man 363, Influencers 2350, The Sicilian Checkmate 871, Red
Lights Ahead 2112, Aavide Syamala 1818, Mano Po 7 1318, The Onion Movie (Premise) 1609, An Argentinian in New York
1346 (rev 1391055742), Reincarnation 2515 (rev 1381553495), Portrait of a Beauty 924, The Hidden One none, Blood
Dolls 1177, A Bullet Is Waiting 1313, The Dark Wind (Synopsis) 377, Suzanne 161, Reducing 3251, I'm Not Mata Hari
none, Under Fire (1957) 42, The Man Who Woke Up (1918) none, Soothrakkaran none, Dance of the 41 1036, Janhit Mein
Jaari 2908, Storm Over the Skerries (Synopsis) 116, Gandhi Kannadi 3839.
Totals: 26/40 enwiki, 21/40 plot section, 16/40 >= 500 bytes. ~60 HTTP requests in total (limit 100).

## Files modified

- `docs/data/P0_DATASET_AUDIT.md` (new)
- `docs/agents/reports/P0-02-dataset-intelligence.md` (new, this file)

Scratch files (SQL, samples, API output) only in the session scratchpad, not in the repo.

## Tests performed

No code was implemented, so no unit tests. Checks: every prior-audit number in scope was re-derived by an
independent query (pool tiers, boilerplate counts, 26,233 groups, 198,494) and reproduced exactly once the rule was
found. Samples use a fixed hash order so they can be re-drawn. Confidence intervals are 95% Wilson.

## Results

See Findings. All P0 tasks 1-7 done.

## Outstanding issues

- Section 5 labels are one reader's judgement; a second reader (06 or 01) should re-label the 60 ids.
- `non_narrative_suspect` rule is a design; needs a labelled sample to measure precision/recall.
- Wikipedia estimate is n = 40 and skewed to obscure films; measure from the enwiki dump (needs owner approval to
  download) and for the >= 10-vote tier and Indian-language Wikipedias.
- Boilerplate counts on case/whitespace-normalised text not computed.
- `PROJECT_STATUS.md` not updated (not owned by 02); orchestrator to record results.

## Dependencies

- 00: approve the pool definition change (add `video = 0`, boilerplate and non-narrative filters) and decide on an
  enwiki dump download (size not checked).
- 03 nlp-retrieval: corpus schema (deliverable section 7) and `overview_md5` for incremental indexing.
- 06 evidence-verification: "same source synopsis" and "not in source" handling for shared overviews and missing
  endings.
- 01 cinema-research: Wikidata P144 ("based on") and remake pairs; note that remakes may share an identical TMDB
  overview (Lion in Winter 18988/37945).

## Status

- **Completed:** tasks 1, 2, 3, 4, 5, 7; task 6 sample (40 films) complete.
- **Pending:** second-reader check of the spoiler sample; dump-based Wikipedia coverage; non-narrative rule
  validation.
- **Blocked:** none now. Per-page Wikipedia API calls were rate-limited; worked around with one batched call.
