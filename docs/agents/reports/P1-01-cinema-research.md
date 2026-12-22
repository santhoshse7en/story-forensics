# P1-01 cinema-research report

## Objective
Validate the P0 evaluation set (20 remake pairs, 3 influence cases, 10 hard negatives) before any benchmark use
(owner decision 8, ADR 0002), and propose multilingual / Indian-cinema expansion candidates from Wikidata.

## Files inspected
`AGENTS.md`, `PROJECT_STATUS.md`, `docs/decisions/0002-static-site-and-p1-scope.md`,
`.agents/roles/01-cinema-research.md`, `docs/research/cinema/P0_RESEARCH_SPEC.md`,
`docs/agents/reports/P0-01-cinema-research.md`, `experiments/retrieval/p0/pilot_pairs.py` (read only).
Source DB `../cinematic-universe/data/tmdb/cinematic.sqlite` opened read-only (`sqlite3 -readonly`, `mode=ro`).

## Findings
- All 33 items resolve to single TMDB ids with QIDs (Measured). Ghilli = 2004 (Measured, closes P0 Unverified).
- The snapshot has QIDs but **no Wikidata claims**; relation evidence came from live Wikidata SPARQL and English
  Wikipedia (fetched 2026-12-22).
- 13/20 remake pairs have a Wikidata film-to-film link; the other 7 (all Indian) are Wikipedia-sourced only.
  No influence case has a P941 claim. No hard-negative pair is linked in Wikidata (absence, not proof).
- Corrections: P7, P15, N5 (and I1) have a side under 150 chars (outside pool); add Dharmayuddhaya (P5b),
  Singam → Singham (P21, needed by N7) and the 2016 Magnificent Seven; use Tamil Ghajini for I3; P13 has
  name leakage. In 03's list, Girl with the Dragon Tattoo 2009 → 2011 is a same-novel adaptation, not a remake;
  9/27 pairs have a side under 150 chars.
- Expansion: 1,653 film-to-film Wikidata links with both films in the snapshot; 1,495 remake-type; 241 Indian;
  71 Indian cross-language, QID-consistent, both in pool. Only 1 Indian P941 link. 14 inverted-date errors.
  TMDB copies overviews across same-novel adaptations (13 Oliver Twist records share one).

## Evidence
Commands and queries: `docs/research/cinema/P1_EVAL_PAIRS.md` §7. Scratch scripts were session-only.

## Files modified
- `docs/research/cinema/P1_EVAL_PAIRS.md` (new)
- `docs/agents/reports/P1-01-cinema-research.md` (new, this file)

## Tests performed
Counts re-run after writing (pilot SPARQL rows 86; overlap with 03's list 13). No retrieval run (03's task).

## Outstanding issues
- "Actual retrieval" columns empty, for 03.
- Expansion candidates unvalidated; share of non-remake film-to-film P144 links Unverified.
- Multilingual hard negatives: procedure only.
- Raat and See the Man Run not resolved in the DB.

## Dependencies
03: fill actual results; apply §5 fixes to `pilot_pairs.py`. 09: freeze after owner review. 06: review influence
labelling (I1-I3, Z). 02: Wikidata claim join (P144/P4969/P941) as a pipeline input, with the 40 QID mismatches.

## Status
- **Completed:** validation of 33 items + 03 cross-check; expansion counts and candidate lists.
- **Pending:** 03 actual results; owner review; validating expansion candidates; multilingual negatives.
- **Blocked:** nothing.
