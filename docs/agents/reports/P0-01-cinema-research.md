# P0-01 cinema-research report

## Objective
Write the Phase 0 cinema research spec: methods survey, similarity taxonomy, comparison methodology, ground-truth
sources with a pilot pair list, and risks. All of it written for the data we actually have (short TMDB overviews).

## Files inspected
- `.agents/roles/01-cinema-research.md`, `AGENTS.md`, `docs/PHASE0_AUDIT.md` §2-3, `docs/agents/FILE_OWNERSHIP.md` (ownership line for `docs/research/cinema/`).

## Findings
- Closest prior work uses Wikipedia plot summaries of remakes as ground truth (Chaturvedi et al. 2018, 577 remake
  films; Hatzel & Biemann 2024 story embeddings). That matches our plan, but on much longer text than TMDB blurbs.
- Plot typologies (Polti, Campbell, Booker) and Propp functions match nearly everything; useful only as vocabulary for
  generic elements to down-weight. Signal is in rare, co-occurring elements and relationship configurations.
- Scènes à faire / idea-expression (incl. *R.G. Anand v. Delux Films*, India 1978) supports treating shared tropes as
  non-evidence. No legal conclusions in output.
- Wikidata: P144 "based on" and inverse P4969 "derivative work" confirmed; P941 "inspired by", P5059 "modified version
  of" also exist. No dedicated "remake of" property found.
- With TMDB only: "strong similarity" is supportable at premise level only; "possible creative influence" needs an
  external sourced fact; "scene resemblance" cannot be supported.
- Pilot list: 20 positive remake pairs (13 involve Indian languages, incl. the Drishyam chain into Sinhala and
  Mandarin), 3 graded influence cases (incl. contested Memento → Ghajini), 10 hard negatives.

## Evidence
- Wikidata property pages fetched (P144, P4969, P941, P5059). 19 English Wikipedia film articles fetched; quotes of
  the remake/influence statement are in the spec tables. Papers confirmed via ACL Anthology / arXiv search results.
- No commands run against the dataset (not needed for this task).

## Files modified
- `docs/research/cinema/P0_RESEARCH_SPEC.md` (new)
- `docs/agents/reports/P0-01-cinema-research.md` (new, this file)

## Tests performed
None applicable (research document). Every remake pair was checked against the later film's Wikipedia article on
2026-12-22.

## Results
Spec written, ~3,000 words including tables and source list (over the ~2,500 target; the body text is near target).

## Outstanding issues
- Hard negatives (N1-N10) are **Unverified**: chosen from general knowledge, not yet checked against P144/P4969/P941.
- Ghilli release year (2004) from memory, not re-checked.
- Canonical narratology works cited from general knowledge, not re-read. SemEval-2026 accuracies and AIStorySimilarity
  details are from search snippets only.
- TV Tropes licence (believed CC BY-NC-SA) **Unverified**.
- How consistently Wikidata models film remakes via P144 is **Unverified**; needs a SPARQL count (Phase 1).
- Rarity-weighting thresholds are design proposals; they need the benchmark.

## Dependencies
- 02 dataset-intelligence: Wikidata P144/P4969 join and Wikipedia plot-section coverage.
- 04 narrative-intelligence: element slots and rarity weighting (§3) are input to the Story DNA schema.
- 06 evidence-verification: taxonomy minimum-evidence rules (§2) to be adopted or amended.
- 09 qa-performance: freeze the benchmark after owner review of the pilot list.
- Owner: review pilot pairs and hard negatives.

## Status
- **Completed:** methods survey, taxonomy, comparison methodology, ground-truth sources, pilot list, risks.
- **Pending:** verification of hard negatives; Wikidata SPARQL count of film remake links; owner review.
- **Blocked:** nothing.
