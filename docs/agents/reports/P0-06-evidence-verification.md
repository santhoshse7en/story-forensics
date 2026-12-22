# P0-06 evidence-verification report

Agent: 06 evidence-verification. Date: 2026-12-22. Phase 0 (design only).

## Objective

Define the evidence model, rules for the seven labels, a false-positive catalogue, the output language policy and an
independent review protocol for agents 04/05, all grounded in the data reality in `docs/PHASE0_AUDIT.md`.

## Files inspected

- `.agents/roles/06-evidence-verification.md`
- `AGENTS.md`
- `docs/PHASE0_AUDIT.md`
- `cinematic-universe/data/tmdb/cinematic.sqlite`: schema of `movies`, `movie_keywords`, `keywords`, `movie_genres`,
  `genres`, plus aggregate queries (read-only, below).

## Findings

1. With only premise-level blurbs, **structural similarity** and **scene resemblance** can't be assigned from TMDB data.
   **Possible creative influence** can never come from text alone. It needs an external documented link (Wikidata
   P144/P4969, credits, cited interview) or it goes in `withheld_labels`.
2. Identical overviews in the narrative pool are mostly **different adaptations of the same classic sharing one TMDB
   blurb**, not only fitness/newsreel boilerplate. The largest groups are *A Christmas Carol* (15 films), *Oliver Twist* (13),
   *Jane Eyre* (13) and *Crime and Punishment* (12). Text similarity there is caused by TMDB reusing text. Rule B1
   handles it.
3. Generic premise words are very common. "family" appears in 9.8% of pool overviews, "secret" 5.2%, "murder" 5.1%
   and "mysterious" 3.7%. A trope list plus element-level IDF is required before any "strong" label.
4. Shared titles are common: 17,192 titles are shared by 51,274 pool films (e.g. *Macbeth* 37, *Mother* 31). A
   shared title must add zero evidence.
5. Only 40% of pool films have any TMDB keyword, so keyword-based distinctiveness is biased toward well-documented
   films.
6. "Not in source" is modelled as its own claim type (`absence_in_source`) and its own report section
   (`not_comparable`). This keeps it out of `differences` by construction.

## Evidence

All commands were run with `sqlite3 -readonly` against
`/Users/santhosh.kumar/Documents/GitHub_Personal/cinematic-universe/data/tmdb/cinematic.sqlite` (snapshot 2026-12-15).
The only `CREATE` used is a `TEMP` table, which lives in SQLite's temp store, not the source file. Pool definition:
`runtime > 40 AND adult = 0 AND length(overview) >= 150 AND NOT Documentary (genre_id 99)`.

**Q1. Top keywords in the pool** (Measured, 2.1 s):

```sql
WITH pool AS (SELECT m.tmdb_id FROM movies m WHERE m.runtime > 40 AND m.adult = 0 AND length(m.overview) >= 150
  AND NOT EXISTS (SELECT 1 FROM movie_genres g WHERE g.tmdb_id=m.tmdb_id AND g.genre_id=99))
SELECT k.name, COUNT(*) n FROM movie_keywords mk JOIN pool p ON p.tmdb_id=mk.tmdb_id
  JOIN keywords k ON k.keyword_id=mk.keyword_id GROUP BY k.keyword_id ORDER BY n DESC LIMIT 45;
```
Output (first 45): woman director 6350, based on novel or book 5541, softcore 3830, murder 3450, pink film 2774, lgbt 2489,
gay theme 2362, concert 2337, musical 2315, christmas 2152, found footage 2150, based on true story 2101, sequel 2018,
lost film 2015, revenge 1856, wrestling 1744, coming of age 1710, love 1521, anime 1503, biography 1426, martial arts
1421, friendship 1376, world war ii 1347, black and white 1309, family 1307, pro wrestling 1296, romance 1269, sports
1201, based on play or musical 1178, new york city 1110, serial killer 1102, ghost 997, kidnapping 989, opera 988,
independent film 950, philippines 935, remake 922, police 921, high school 914, silent film 896, live performance 895,
based on manga 873, japan 863, zombie 840, holiday 835.

Note: many top keywords are production or format tags, not story elements (woman director, softcore, pink film,
concert, lost film, black and white, silent film, live performance). Phase 1 needs a keyword-type filter before keywords
are used as story evidence. A side note: "concert", "wrestling" and "live performance" are in the pool even though
Documentary is excluded. Those may be non-narrative records that need a separate filter (Unverified).

**Q2. Pool size and premise phrase frequencies** (Measured, 3.8 s):

```sql
CREATE TEMP TABLE pool AS SELECT m.tmdb_id, lower(m.overview) o, m.title, m.collection_id FROM movies m
  WHERE <pool definition>;
SELECT COUNT(*) FROM pool;                                                -- 305122
SELECT COUNT(DISTINCT p.tmdb_id) FROM pool p JOIN movie_keywords mk ON mk.tmdb_id=p.tmdb_id;  -- 121254
SELECT COUNT(*) FROM pool WHERE collection_id IS NOT NULL;                -- 19395
SELECT SUM(o LIKE '%falls in love%' OR o LIKE '%fall in love%') FROM pool; -- 9746
-- ... same pattern for each phrase
```
Output: revenge/avenge 6901 · murder 15630 · small town 2794 · secret 15832 · family 29758 · kidnap 5013 · gang 9554 ·
mysterious 11161 · amnesia/lost his|her memory 563 · haunted 2815 · heist/robbery 2312 · serial killer 1406 ·
corrupt 2986 · twin/twins 1547 · village 10881 · mistaken identity/look-alike/lookalike/doppelg 468.
Caveat: LIKE substring counts are a floor (no paraphrases), and "gang"/"twin " can over-match (e.g. "gangway").

**Q3. Identical overviews and shared titles in the pool** (Measured, 1.8 s):

```sql
CREATE TEMP TABLE pool AS SELECT m.tmdb_id, m.overview o, lower(m.title) t, m.collection_id FROM movies m WHERE <pool definition>;
SELECT COUNT(*), SUM(n) FROM (SELECT COUNT(*) n FROM pool GROUP BY o HAVING n>1);   -- 767 | 1891
SELECT COUNT(*), SUM(n) FROM (SELECT COUNT(*) n FROM pool GROUP BY t HAVING n>1);   -- 17192 | 51274
SELECT n, substr(o,1,90) FROM (SELECT o, COUNT(*) n FROM pool GROUP BY o HAVING n>1 ORDER BY n DESC LIMIT 5);
SELECT t, n FROM (SELECT t, COUNT(*) n FROM pool GROUP BY t ORDER BY n DESC LIMIT 6);
```
Output, top identical overviews: 15 "Miser Ebenezer Scrooge is awakened on Christmas Eve…"; 14 "This is a psychic
documentary that includes…" (a non-narrative blurb that got past the genre filter); 13 "An orphan endures a harsh life in a
workhouse…"; 13 "After a bleak childhood, Jane Eyre…"; 12 "Former student Raskolnikov is pushed to murder…".
Top shared titles: macbeth 37, mother 31, the return 30, hamlet 30, first love 29, brothers 28.

**Verification of the framework file:**
- `wc -w docs/research/evidence/P0_EVIDENCE_FRAMEWORK.md` → 2000 (limit ≤ 2,000).
- The JSON schema block was extracted and parsed with `json.loads`. It parsed and has 16 top-level keys.
- `grep -niE "plagiar|copied|stolen|ripped"` matches only the banned-word list line in Section 4.

## Files modified

- Created `docs/research/evidence/P0_EVIDENCE_FRAMEWORK.md`
- Created `docs/agents/reports/P0-06-evidence-verification.md` (this file)

No other files were touched. Nothing was written to `cinematic-universe/`.

## Tests performed

- JSON schema draft parses (above).
- Word-count check (above).
- Banned-word grep (above).
- No code was implemented, so there are no unit tests. Rule tests (span verification, banned-word lint, negative
  probes) are specified for Phase 1.

## Results

The framework covers all five requested parts: the evidence model and schema, the label rules with impossibility
markings, a false-positive catalogue with detection rules B1/B2, S1/S2, F1/F2, R1/R2, T1-T3, G1, H1 and E1, the
language policy, and the review protocol with a sign-off checklist.

## Outstanding issues

- All thresholds are **Estimates**: distinctive < 0.5% of pool, genre trope ≥ 2%, ≥ 3 matches for strong, 85% blind
  re-label agreement. Calibrate them on the Phase 1 benchmark.
- Element-level IDF needs extracted elements (04). Until then only phrase/keyword proxies exist.
- Keyword types (production tag vs story element) are not separated. This needs a curated filter.
- Non-narrative records (concerts, wrestling, "psychic documentary") remain in the pool after the Documentary filter.
  Raise with 02.
- `has_ending` detection method is undefined (the audit's spoiler-rate sample is a Phase 1 task).
- Wikidata P144/P4969 coverage for the pool has not been measured.

## Dependencies

- 01: trope taxonomy and dimension names, to align `tropes.yaml` and `dimension` enums.
- 02: boilerplate/identical-overview flags, collection and Wikidata relation fields in the corpus, non-narrative filter.
- 04/05: emit claims in this schema (spans, extractor versions). 05 must emit "scene-level verification cannot be
  performed" for synopsis-only pairs.
- 07: store the schema as the shared evidence contract in `docs/architecture/` (agree with 00 before code).
- 09: re-check 06 sign-offs; own the frozen negative-probe set.

## Status

- **Completed:** evidence framework document; aggregate grounding queries; this report.
- **Pending:** `src/storyforensics/evidence/` (label rules, schema validation, banned-word lint, span verifier) with
  tests; `tropes.yaml`; negative-probe pair set; threshold calibration.
- **Blocked:** scene resemblance and structural similarity labels (no scene or event-ordered source); possible creative
  influence label (needs external-link data and benchmark).
