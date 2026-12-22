# P0 evidence and classification framework

Owner: 06 evidence-verification. Date: 2026-12-22. Status: **Planned** (design only, nothing implemented).
Data basis: `docs/PHASE0_AUDIT.md`. Story text = TMDB `overview` (avg 266 chars, English, promotional, endings
usually absent) and `tagline`. No scene text, no script, no plot sections yet.

## 1. Evidence model

### 1.1 Claim types

| Type | Meaning | Example | Can support a label alone? |
|---|---|---|---|
| `sourced_fact` | A metadata value read from a source record | `release_date = 1994-09-23`; Wikidata P144 "based on" = Q123 | Yes, for facts only |
| `extracted_element` | A plot element pulled from source text, tied to a quoted span | protagonist = "a disgraced cop", span `[12,58]` | Yes, with span |
| `model_interpretation` | A judgement a model made (equivalence of two elements, a score, a summary) | "both conflicts are revenge for a murdered family" | No. Must cite ≥ 2 `extracted_element` claims |
| `absence_in_source` | The source text does not mention something | "Overview does not describe the ending" | Never. It is not a difference and not a similarity |

A `model_interpretation` without linked spans is dropped, not shown with a warning.

### 1.2 Fields on every claim

`claim_id`, `type`, `film_id` (TMDB id), `source` (`tmdb` | `wikidata` | `wikipedia` | `user_upload`), `source_record_id`,
`field` (`overview`, `tagline`, `keywords`, `crew`, `P144`...), `snapshot_date` (e.g. `2026-12-15`), `text_md5` of the
field, `quoted_span` (exact text) and `char_start`/`char_end`, `extractor` (`model`, `model_version`, `prompt_id`,
`prompt_version`) for extracted and interpreted claims, `created_at`. Wikipedia claims add `revision_id` and the
CC BY-SA attribution. A span is valid only if `source_text[char_start:char_end] == quoted_span` (checked by code).

### 1.3 Draft comparison-report schema

```json
{
  "report_id": "str", "schema_version": "0.1",
  "query": {"film_id": 0, "or_user_text_md5": "str", "language": "en"},
  "candidate": {"film_id": 0, "title": "str", "year": 0},
  "source_coverage": {
    "query":     {"fields": ["overview"], "chars": 0, "has_ending": "unknown", "boilerplate": false},
    "candidate": {"fields": ["overview"], "chars": 0, "has_ending": "unknown", "boilerplate": false}},
  "relation_checks": {"same_collection": false, "known_remake_or_adaptation": null,
                      "shared_title": false, "shared_source_work": null, "identical_overview": false},
  "similarities": [{"dimension": "premise|protagonist|antagonist|conflict|setting|event|motif",
                    "query_claim": "claim_id", "candidate_claim": "claim_id",
                    "interpretation_claim": "claim_id", "distinctiveness": {"idf": 0.0, "corpus_freq": 0},
                    "is_generic_trope": false, "trope_id": null}],
  "differences": [{"dimension": "str", "query_claim": "claim_id", "candidate_claim": "claim_id",
                   "kind": "contradiction|divergent_choice"}],
  "not_comparable": [{"dimension": "ending|twist|scene|structure", "reason": "absent_in_query|absent_in_candidate|not_in_dataset"}],
  "external_evidence": [{"claim_id": "str", "kind": "credit|wikidata_P144|interview|press", "citation": "str"}],
  "label": "one of the seven", "label_rule_id": "str", "withheld_labels": [{"label": "str", "reason": "str"}],
  "scores": {"retrieval": 0.0, "element_overlap": 0.0, "distinctive_overlap": 0.0, "calibrated": false},
  "claims": [], "review": {"status": "pending|approved|blocked", "reviewer": "06", "checklist_version": "0.1"}
}
```

`differences` must be non-empty or carry an explicit `"no comparable differences found in the available text"`
note. `differences` holds only claims where **both** sources state something; one-sided gaps go to `not_comparable`.

## 2. Classification rules

Definitions: an **element match** = two `extracted_element` claims plus one `model_interpretation` linking them.
A **distinctive** match = element with corpus frequency below a threshold set in Phase 1 (proposal: present in
< 0.5% of the pool, i.e. < ~1,500 of 305,122 films) and not on the trope list (Section 3). Thresholds are
**Estimates** until benchmarked.

| Label | Required evidence | Disqualifiers | Synopsis-only data? |
|---|---|---|---|
| **Strong narrative similarity** | ≥ 3 element matches on different dimensions (e.g. protagonist + conflict + setting/event), ≥ 2 of them distinctive; both texts ≥ 150 chars | Either text boilerplate or identical-overview duplicate; matches all generic; same collection (relabel as franchise) | Allowed, worded as "premise-level". Cannot claim plot or structure beyond the blurb |
| **Possible creative influence** | Everything for strong similarity **plus** ≥ 1 external documented link: Wikidata P144 "based on"/P4969 "derivative work", credited source/writer in crew, or a cited interview/press source; candidate released earlier | No external evidence → withhold (`withheld_labels`), even if text similarity is very high | **Not from text alone, ever.** Hidden in MVP until the benchmark supports it |
| **Structural similarity** | Matching ordered sequence of ≥ 3 events/turning points from a source that contains them (plot section, user upload) | Source lacks event order; events are genre template (Section 3.6) | **Impossible** from 2-4 sentence overviews. Downgrade to strong/superficial |
| **Shared cinematic trope** | The only matches are on the trope list or above the frequency threshold | n/a (this is the default for generic overlap) | Allowed |
| **Scene resemblance** | Two scene-level texts (screenplay, subtitles, licensed or user-supplied) with quoted spans on both sides | Any scene "derived" from a synopsis | **Impossible.** UI says "scene-level verification cannot be performed" |
| **Superficial resemblance** | 1-2 element matches, or overlap only in metadata (genre, keywords, title, setting) | n/a | Allowed |
| **Insufficient evidence** | Either text < 150 chars, boilerplate, missing, or < 1 valid span-backed match | n/a (always available fallback) | Allowed |

Evaluation order: insufficient evidence → disqualifiers → franchise/remake relation → scene → structural →
influence → strong → trope → superficial. First rule to fire wins; its `label_rule_id` is stored. Known relations
(sequel, remake, credited adaptation) are reported as **sourced facts** in `relation_checks`: correct but trivial.

## 3. False-positive catalogue

Pool: runtime > 40, `adult = 0`, not Documentary (genre 99), overview ≥ 150 chars; **Measured** 305,122 (matches
the audit). Commands: `docs/agents/reports/P0-06-evidence-verification.md`.

### 3.1 Generic premises and tropes (Measured, pool)

Overview phrases (case-folded LIKE): "family" 29,758 · "secret" 15,832 · "murder" 15,630 · "mysterious" 11,161 ·
"village" 10,881 · "fall(s) in love" 9,746 · "gang" 9,554 · "revenge/avenge" 6,901 · "kidnap" 5,013 · "corrupt" 2,986 ·
"haunted" 2,815 · "small town" 2,794 · "heist/robbery" 2,312 · "twin(s)" 1,547 · "serial killer" 1,406 ·
amnesia/lost memory 563 · mistaken identity/look-alike 468.

TMDB keywords (pool): murder 3,450 · revenge 1,856 · coming of age 1,710 · love 1,521 · friendship 1,376 ·
world war ii 1,347 · serial killer 1,102 · ghost 997 · kidnapping 989 · police 921 · high school 914 · zombie 840.

Only 121,254 of 305,122 pool films (40%) have keywords, so keyword IDF favours well-documented films.

**Rule T1.** Maintain `tropes.yaml` (seeded from this table, the TMDB keyword top list, and 01's taxonomy). An
element match that maps to a trope sets `is_generic_trope = true` and contributes 0 to `distinctive_overlap`.
**Rule T2.** Element weight = IDF over extracted elements of the pool, not raw string IDF; phrase counts above are a
floor (paraphrases are not counted). **Rule T3.** Two tropes combined (revenge + kidnapping) are still a trope unless
the combination itself is rare (< threshold) in the pool. Combinatorial rarity must be measured, not assumed.

### 3.2 Boilerplate and identical overviews

Audit: 4,074 identical texts cover 11,573 films. In the narrative pool, **Measured**: 767 identical-overview groups
covering 1,891 films. The largest are different adaptations of the same classic sharing one blurb (15 films with the
same *A Christmas Carol* text, 13 *Oliver Twist*, 13 *Jane Eyre*, 12 *Crime and Punishment*), plus one repeated
non-narrative blurb.

**Rule B1.** If `overview` MD5 is equal across the pair, set `identical_overview = true`, report the source-work
relation if known, and label from metadata only. Text similarity is an artefact of TMDB reusing text, not evidence.
**Rule B2.** Texts shared by ≥ 3 films that are not adaptations of a known work (series blurbs, "Experimental work
by...") are `boilerplate = true` → insufficient evidence.

### 3.3 Same title, different films

**Measured**: 17,192 lower-cased titles are shared by 51,274 pool films (top: *Macbeth* 37, *Mother* 31,
*The Return* 30, *Hamlet* 30, *First Love* 29, *Brothers* 28).
**Rule S1.** Title equality adds zero evidence and never appears in an explanation. **Rule S2.** Shared title +
shared source work (Hamlet) → adaptation relation (3.5); shared title alone (Mother) → compare text only.

### 3.4 Sequels and franchise entries

19,395 pool films have a `collection_id` (**Measured**); keyword "sequel" on 2,018.
**Rule F1.** Same `collection_id` → set `same_collection`, report as franchise relation, suppress from "unexpected
similarity" rankings by default. **Rule F2.** Shared cast/director/writer is a sourced fact shown separately, never
merged into the narrative score.

### 3.5 True remakes and adaptations

Keyword "remake" 922; "based on novel or book" 5,541; "based on play or musical" 1,178 (**Measured**, pool).
**Rule R1.** If Wikidata P144/P4969, a "remake" keyword, or a credited original writer links the pair, show the link as
a sourced fact and use it as a benchmark positive. These are expected, not discoveries. **Rule R2.** Two films based
on the same source work are siblings; similarity is explained by the shared source, not by one influencing the other.

### 3.6 Genre-template plots

Rom-com meet-cute, remote-cabin slasher, sports underdog, heist crew, Christmas homecoming (keyword 2,152),
found-footage haunting (keyword 2,150), zombie outbreak.
**Rule G1.** Compute element frequency **within the shared genre** as well as pool-wide. An element common inside the
pair's genre (≥ 2% of that genre, **Estimate**) is a trope even if rare overall.

### 3.7 Other spurious sources

- Real events and biographies ("based on true story" 2,101; "biography" 1,426; WWII 1,347): films about the same
  event share facts because history does. **Rule H1.** Shared historical event/person → trope-level unless
  invented elements also match.
- MiniLM neighbours embed genres + keywords, so partly reflect metadata. **Rule E1.** Retrieval scores are never
  evidence; only span-backed matches count.
- Translated blurbs: English TMDB text for non-English films reflects the editor, not the film. Never use wording
  style as evidence.

## 4. Language policy

**Banned in any product output, prompt template or UI string** (case-insensitive, including inflections):
plagiarism/plagiarised, copied/copy of, stolen/stole, ripped off/rip-off, lifted from, knock-off, theft, infringe(s/ment),
proven/confirmed inspiration, "inspired by" (unless quoting an external source that says so, with citation).
Enforced by a lint test over templates and a runtime filter that blocks the report.

**Required hedges.**
- Scope: "Based on the TMDB synopses (snapshot 2026-12-15), at premise level...".
- Similarity: "Both synopses describe...", never "the film copies...".
- Influence: "A documented link exists: [citation]." Without one: "No documented link was found. Text similarity does
  not indicate influence."
- Tropes: "This is a common element (found in about N films in the corpus)."
- Scores: "relative score, not a probability" until calibrated.

**Differences.** Phrase as two stated facts: "Film A's synopsis describes X; Film B's describes Y." Only when both
texts address the dimension.

**Not in source.** "The synopsis of Film B does not describe the ending, so endings cannot be compared." Never
"Film B has a different ending" or "Film B lacks a twist".

## 5. Independent review protocol (outputs of 04 and 05)

1. **Sample.** Per release candidate, a stratified random sample (by label and original language, min 50 or all),
   seed recorded.
2. **Re-derive.** Re-read raw fields from `cinematic.sqlite` (read-only) and check every span by exact match,
   independent of 04/05 code.
3. **Re-label blind.** 06 labels the pair from the spans without seeing 04/05's label; disagreements are logged with
   reasons.
4. **Negative probes.** Run fixed adversarial pairs: boilerplate twins, same-title non-adaptations, same-collection
   sequels, same-genre trope pairs, Christmas Carol adaptations. Each must land on the expected label.
5. **Lint.** Banned-word scan over all generated text.
6. **Decision.** Approve, or block with an issue list; a block stops publication. Disputes go to an ADR. 09 re-checks
   the approval (06 does not verify its own sign-off).

### Sign-off checklist (per release)

- [ ] Every similarity and difference has span-backed claims on both sides; all spans verify.
- [ ] Every claim has source, field, snapshot date, text MD5, extractor model + prompt version.
- [ ] No `absence_in_source` appears under `differences` or `similarities`.
- [ ] Every report has a differences section or the explicit "none found in available text" note.
- [ ] No structural similarity or scene resemblance label on synopsis-only pairs.
- [ ] Every possible-creative-influence label has a cited external source; otherwise it is in `withheld_labels`.
- [ ] Boilerplate, identical-overview, same-collection and known-remake pairs are flagged in `relation_checks`.
- [ ] Trope-matched elements contribute 0 to distinctive overlap; trope list version recorded.
- [ ] Banned-word lint passes; scores carry the "not a probability" note.
- [ ] Blind re-label agreement with 04/05 ≥ target (Phase 1 to set; proposal 85%, **Estimate**); all
      disagreements resolved or listed.
- [ ] Negative probes all pass.
- [ ] Sample size, seed, reviewer and date recorded.
