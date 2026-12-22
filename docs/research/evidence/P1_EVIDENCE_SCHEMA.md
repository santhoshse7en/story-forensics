# P1 evidence schema for static comparison reports

Owner: 06 evidence-verification. Date: 2026-12-22. Status: **Planned** (design and review only; no code).
Supersedes the draft report schema in `P0_EVIDENCE_FRAMEWORK.md` §1.3. P0 §2-5 (label table, trope catalogue,
language policy, review protocol) stay in force unless changed here.

Inputs (read only): ADR 0002 (static site), `docs/architecture/narrative.md` (04, Story DNA v0.1),
`data/p1/story_dna_sample/` (04's 10-film run), `docs/research/cinema/P1_EVAL_PAIRS.md` (01),
`docs/research/retrieval/P1_MODEL_EVALUATION.md` (03), `docs/architecture/licensing.md` (10).
Claim labels: **Measured** (command shown or referenced), **Sourced**, **Estimate**, **Unverified**.

## 0. Summary

- One report format serves two modes: **precomputed** offline (full rules) and **browser** (reduced rules, fewer
  labels allowed). The label a report can carry depends on the mode (§4.3).
- Every displayed statement belongs to one of four layers, shown separately in the UI: **what the synopses say**
  (quotes), **documented relations** (sourced facts), **how the system reads it** (model output), **statistics**
  (code-computed frequencies). Model output is never shown as a quote.
- Public quotes come only from the first 600 characters of the normalised overview (10's licence basis). A claim
  whose span ends after char 600 cannot drive a public label. 34,453 of 287,278 pool films (12.0%) have an overview
  over 600 chars (**Measured**, §9).
- Blind re-check of Story DNA v1 (§7): 06 and 04 agree on 69 of 78 elements (88.5%, Cohen's kappa 0.77) and on
  76 of 78 for "unsupported or not" (**Measured**). Both readers find the same 4 unsupported elements that survive
  the span check. All 70 stored spans verify against the re-read overview (**Measured**). Verdict: v1 must not feed
  any public label. Agree with 04's "not ready".
- Influence cases (§8): I3 Memento → Ghajini (ta) can carry "possible creative influence" (premise-level, both
  WP statements shown). I2 Godfather → Sarkar: provisional, pending concept-level trope frequency. I1 Godfather →
  Nayakan: "insufficient evidence" (Nayakan overview 136 chars). 01's "at most structural similarity from text" is
  wrong: structural similarity is impossible from overviews (P0 §2).

## 1. Layers: facts vs model interpretation

| Layer | Claim `type` | Produced by | UI treatment | Can drive a label? |
|---|---|---|---|---|
| Quote | `extracted_element` (span part) | code: exact substring of `overview_norm` | Shown verbatim in quotation marks, with source line | Yes, with its interpretation pair (§4) |
| Documented relation | `sourced_fact` | metadata (TMDB collection, keywords, crew) or external citation (Wikidata, Wikipedia, press) | "Documented: ..." plus citation | Only relation labels and the influence gate |
| Model reading | `model_interpretation`; also the `norm`, `role`, `text` fields of an element | LLM (qwen2.5:7b) or embedding matcher | Marked "System reading (automated, may be wrong)" and never in quotation marks | Only when backed by two verified quotes |
| Statistic | `statistic` (new in v0.2) | deterministic code: df, idf, genre df, conjunction df | "Found in about N of M films" | Weights only, never alone |
| Absence | `absence_in_source` | code: slot `status = not_in_source` | Listed under "Cannot be compared" | Never |

Rules:
- **F1.** An `extracted_element` has two parts: the **span** (fact: the text says this) and the **reading**
  (`norm`, `role`, `text`, slot choice: model output). The span is a fact; the reading is not. A report must not
  present a reading as something the synopsis says.
- **F2.** A `model_interpretation` without two verified spans is dropped, not shown with a warning (P0 rule).
- **F3.** A character `role` (protagonist, antagonist, victim...) is a reading. Roles help alignment but a shared
  role is never a similarity line on its own. Reason: in v1, 7 of 06's 22 P verdicts and 1 of 7 U verdicts involve an unstated role (§7).
- **F4.** A match whose quotes do not themselves contain the matched content is dropped. Example from v1: A Fistful
  of Dollars' sheriff Baxter element points to a sentence that does not mention him.
- **F5.** Retrieval rank and cosine scores are never evidence (P0 E1). 03 measured that no score separates shared
  tropes from remakes (`P1_MODEL_EVALUATION.md` §3). Scores may sort candidates; they never appear in label rules.

## 2. Span object

```json
{"src": "s1", "start": 69, "end": 160, "u16": [69, 160],
 "quote": "suffers from anterograde amnesia. He is unable to remember anything beyond fifteen minutes.",
 "match": "exact", "public": true}
```

| Field | Rule |
|---|---|
| `src` | Key into the report's `sources` table (below). Never inline provenance per span. |
| `start`, `end` | Unicode code-point offsets into `overview_norm` (02's normalisation: NFC, CR and NBSP to space, whitespace collapsed, trimmed). |
| `u16` | Same offsets in UTF-16 code units, for the browser. Exporter computes them; equal to `start/end` for BMP-only text. |
| `quote` | Must equal `overview_norm[start:end]` exactly. Stored as source text, not model text. Precomputed shards may omit it and rebuild it from the shipped excerpt. |
| `match` | `exact` or `casefold` (code found the model's quote only case-insensitively). `casefold` spans are valid but logged. 04's stored v1 output does not record this flag (§7.4); it must. |
| `public` | `true` only if `end ≤ 600` (§5). |

`sources` table (one entry per film text used in the report):

```json
{"s1": {"film_id": 69636, "source": "tmdb", "field": "movies.overview", "snapshot_date": "2026-12-15",
        "text_md5": "31df837b9d7aec83d5c49442df295d7d", "chars": 281,
        "excerpt_chars": 281, "excerpt_md5": "31df837b9d7aec83d5c49442df295d7d"}}
```

- `text_md5` = MD5 of the full `overview_norm` (UTF-8), as in 02 and 04. It ties every report to one text version.
- `excerpt_md5` = MD5 of the published excerpt `overview_norm[:600]`. The browser recomputes it on the shipped
  excerpt; on mismatch it shows no quotes and labels the report "source text changed; report out of date".
- Span check in the browser: `excerpt.slice(u16[0], u16[1]) === quote`. Any failure hides the whole report
  (not just the line): a report with one broken span cannot be trusted.
- Wikipedia sources add `revision_id`, `article`, `licence: "CC BY-SA 4.0"`, `attribution_url`; they live in
  separate shards from TMDB-derived data (10, `licensing.md` share-alike note). Owner decision pending.

## 3. Report schema v0.2

```json
{
  "schema_version": "0.2", "report_id": "sha1(query|candidate|manifest_version)",
  "mode": "precomputed | browser",
  "manifest": {"snapshot": "2026-12-15", "dna_prompt": "story_dna_v2", "model_digest": "...",
               "concept_version": "...", "trope_list_version": "...", "rules_version": "0.2"},
  "query": {"film_id": 0}, "candidate": {"film_id": 0},
  "sources": {"s1": {}, "s2": {}},
  "coverage": {"query":     {"chars": 0, "public_chars": 0, "has_ending": false, "flags": []},
               "candidate": {"chars": 0, "public_chars": 0, "has_ending": false, "flags": []}},
  "relations": {"same_collection": false, "identical_overview": false, "shared_title": false,
                "known_derivation": null, "shared_source_work": null},
  "similarities": [{"dimension": "device", "q": {"span": {}, "reading": "anterograde amnesia"},
                    "c": {"span": {}, "reading": "anterograde amnesia"},
                    "match": {"by": "concept_equal | cosine", "score": 0.0},
                    "stats": {"df": 4, "df_genre": null, "genre": null, "N": 305122, "conj_df": null},
                    "trope": {"flag": false, "trope_id": null}, "distinctive": true}],
  "differences": [{"dimension": "setting.place", "kind": "divergent_choice | contradiction",
                   "q": {"span": {}}, "c": {"span": {}}}],
  "differences_note": null,
  "not_comparable": [{"dimension": "resolution", "reason": "absent_in_query | absent_in_candidate | absent_in_both | not_in_dataset"}],
  "external_evidence": [{"kind": "wikidata | wikipedia | credit | press", "statement": "...",
                         "citation": {}, "direction": "candidate_earlier | query_earlier", "contested_by": []}],
  "scores": {"element_overlap": 0.0, "distinctive_overlap": 0.0, "calibrated": false},
  "label": "...", "label_rule": "L5", "withheld": [{"label": "...", "rule": "...", "reason": "..."}],
  "review": {"status": "pending | approved | blocked", "reviewer": "06", "checklist": "0.2", "sample_seed": null}
}
```

Changes from P0 §1.3: `mode`, `manifest`, `sources` table with excerpt MD5, readings separated from spans,
`stats` per match (df, genre df, conjunction df), `absent_in_both`, `contested_by` on external evidence, short
`label_rule` ids. `relations.known_derivation` holds a `sourced_fact` id (remake, adaptation, sequel).

## 4. Label rules (v0.2)

### 4.1 Definitions

- **Element match**: two `extracted_element`s in comparable slots (04 §3.3), both spans verified and `public`
  (for public reports), plus one `model_interpretation` linking them. Matches on `role` alone do not count (F3).
- **Distinctive**: not trope-flagged (§6) and `df < 0.5%` of N, **and** genre df below 2% for every genre the pair
  shares (P0 G1). Thresholds are **Estimates** until 09 calibrates them on 01's validated pairs.
- **Distinct dimensions**: premise, protagonist situation, central conflict, inciting incident, key event,
  device, relationship configuration, setting. Two matches that rest on the same span pair count once
  (e.g. Memento's "fifteen minutes" and "memory loss" are one device).
- **Text basis**: both overviews ≥ 150 chars, no boilerplate, not identical (02 flags).

### 4.2 Rules, evaluated in order; first to fire wins

| Rule | Label | Fires when | Notes |
|---|---|---|---|
| L0 | insufficient evidence | No text basis, or 0 verified matches, or a span check fails | Always available. Documented relations are still shown. |
| L1 | (relation report) | `identical_overview`, `same_collection` or `known_derivation` set | Label from the text rules below, but the headline is the documented relation ("Documented remake of ..."). Never presented as a discovery. |
| L2 | scene resemblance | Two scene-level texts with spans on both sides | **Never fires in V1**: no scene text exists. UI says "scene-level comparison is not possible with this data". |
| L3 | structural similarity | ≥ 3 matched events in the same stated order, from a source that gives event order (plot section, user text) | **Never fires on TMDB overviews** (2-4 sentences, text order ≠ story order). Needs the Wikipedia gate. |
| L4 | possible creative influence | All of L5, **plus** ≥ 1 `external_evidence` item that links the two films, candidate released earlier, citation publishable | Precomputed mode only. Contested evidence must show both statements. Without external evidence the label goes to `withheld`. |
| L5 | strong narrative similarity | ≥ 3 matches on distinct dimensions, ≥ 2 distinctive (a rare conjunction counts as one distinctive match, P0 T3) | Precomputed mode only. Always qualified "at premise level, based on the synopses". |
| L6 | shared cinematic trope | ≥ 1 match and every match is trope-flagged or non-distinctive | Shows "common element, found in about N films". |
| L7 | superficial resemblance | 1-2 matches with ≤ 1 distinctive, or overlap only in metadata (genre, keyword, setting) | |

Every report also lists `withheld` labels with the rule that blocked them, so the UI can say "Not labelled as X
because ...".

### 4.3 Labels per mode

| Mode | Allowed labels | Reason |
|---|---|---|
| precomputed (neighbour lists built offline) | all except L2/L3 in V1 | Has genre df, conjunction df, trope list, curated external evidence |
| browser (user picks an arbitrary pair) | insufficient evidence, shared cinematic trope, superficial resemblance; L1 relation headline | No conjunction df and no near-match cosine in the browser (04 §4.3). "Strong" is withheld with reason "full comparison only for precomputed pairs". Agrees with 04's proposal. |
| user free text | none in V1 | No Story DNA without an LLM in the browser (ADR 0002, 04 §4.3) |

## 5. "Where they differ" (required) and "not in source"

- **D1.** Every report has a `differences` array **or** `differences_note = "No comparable differences found in the
  available text."` A report with neither fails validation.
- **D2.** A difference needs both slots `stated` and two public spans. Kinds: `contradiction` (incompatible facts)
  and `divergent_choice` (same slot, different values, e.g. "Varanasi palace" vs "Madampalli").
- **D3.** Template: "Film A's synopsis describes "<quote A>"; Film B's describes "<quote B>"."
- **N1.** A slot that is `not_in_source` on either side goes to `not_comparable`, never to `differences` or
  `similarities`. Template: "The synopsis of Film B does not describe <dimension>, so it cannot be compared."
  Never "Film B has a different ending" or "Film B lacks a twist".
- **N2.** `resolution` is `not_comparable` by default: endings appear in about 7% of long overviews (02, **Estimate**).
- **N3.** Unaligned characters are `not_comparable`, not differences (04 §3.3).
- **N4.** A span ending after char 600 is `public: false`. In a public report it is treated as not available:
  its dimension goes to `not_comparable` with reason `not_in_dataset` and note "outside the published excerpt".

## 6. Trope down-weighting

- **T1** (P0, unchanged): a match whose concept is on `tropes.yaml` has `trope.flag = true`, weight 0 in
  `distinctive_overlap`, and cannot count as distinctive.
- **T2**: weight `w = ln(N / df)` over extracted concepts, not raw strings (04 §3.2).
- **G1**: genre-conditional df; ≥ 2% of a shared genre → trope for that pair.
- **T3**: conjunctions use measured co-occurrence df. A rare conjunction of two common elements counts as **one**
  distinctive match, never two.
- **T4 (new)**: `norm` labels are model output. A match on `norm` equality alone is not enough; both quotes must
  carry the shared content (F4). Reason: in v1 the Manichitrathazhu motivation was normed "undercover cop", which
  would have created a false match with *The Departed*.
- **T5 (new)**: the model's `distinctive_devices` slot is ignored for distinctiveness (agrees with 04 §2.3 item 5).
  v1 filed "haunted ancestral house" under devices in two films; it is a genre trope.
- Seed entries for `tropes.yaml` from the sample and 03's negatives: revenge for a murdered partner; haunted /
  cursed ancestral home; undercover infiltration; creature hunts group; body swap; prison escape; underdog sports
  team; gang/family succession after an attack on the patriarch (**Estimate**, pending concept df). File not
  written yet: it needs 04's concept ids.

## 7. Independent review of Story DNA v1

### 7.1 Method

- Re-read all 10 overviews from `cinematic.sqlite` read-only, normalised them independently (NFC, CR/NBSP to space,
  whitespace collapsed, trimmed) and recomputed `text_md5`: **10 of 10 match** 04's stored `text_md5` (**Measured**).
- Enumerated every proposed element from the **raw** model responses (`raw/*.json`), including the 8 that code
  rejected: 78 elements (**Measured**; matches 04's 78).
- Judged each element against its overview before opening `review.json`, using the same scale: S supported;
  P core supported but one detail (role, norm, direction, slot, or span not covering the claim) not in the text;
  U main claim absent or contradicted. Code rejection (quote not in source) recorded separately.
- **Blindness caveat.** `review.json` was not read until all 78 verdicts were fixed. But `narrative.md` §2.2, a
  required input, summarises 04's results and names the 4 kept U elements. My U agreement on kept elements is
  therefore not fully independent. P/S verdicts were not described element by element and are independent.
- Re-checked all stored spans: `overview_norm[start:end] == quote` for **70 of 70** kept elements (**Measured**).
- Scripts were run from the session scratchpad (not committed): `enum.py` (list elements with re-read text),
  `cmp.py` (agreement), `spans.py` (span check). Command form:
  `python3 -I <script> data/p1/story_dna_sample ../cinematic-universe/data/tmdb/cinematic.sqlite`.

### 7.2 06 verdicts (content), all 78 elements

| Film | S | P | U | 06 notes on P/U (key = slot.index in raw output) |
|---|---|---|---|---|
| Drishyam 244049 | 4 | 0 | 0 | — |
| Papanasam 330421 | 5 | 3 | 2 | U: characters.1 daughter called "victim of the murder" (she committed it); relationships.1 cop `father_of` daughter. P: central_conflict paraphrase makes the daughter the murder victim; characters.2 "father" and "antagonist" not stated; devices.0 norm "film noir influence" |
| Infernal Affairs 10775 | 5 | 3 | 2 | U: motivations.0 and .1 invented, quote "null" (rejected). P: characters.1/.3 role antagonist not stated (text is symmetric); relationships.0 type "undercover" between the two moles is not a stated relation |
| The Departed 1422 | 7 | 1 | 1 | U: relationships.1 career criminal "opposes" the kingpin (he is the syndicate's mole). P: motivations.1 "rises through the ranks" is an event, restated as goal |
| Yojimbo 11878 | 5 | 4 | 0 | P (all 4 rejected by code): characters.1/.2 roles victim/antagonist not stated; relationships.0/.1 `hires` points from the ronin to the merchants, text says the merchants hire him |
| A Fistful of Dollars 391 | 5 | 2 | 1 | U: characters.2 sheriff Baxter, span does not mention him and role "antagonist" not stated. P: characters.1 Rojo brothers role antagonist not stated; turning_points.0 text does not mark a turn (04 spec rule) |
| Ghajini ta 69636 | 3 | 2 | 1 | U: relationships.0 protagonist "murdered" Kalpana, quote "was responsible for her murder" not in text (rejected). P: motivation norm "vengeance" for "find the people responsible"; key_events.0 norm "accident" for "hit by an iron rod" |
| Ghajini hi 14070 | 5 | 1 | 0 | P: relationships.0 `victim_of` points from the man to the girlfriend |
| Manichitrathazhu 84368 | 4 | 3 | 0 | P: characters.1 uncle role antagonist not stated (he objects); motivations.0 norm "undercover cop" (leaked from prompt); devices.0 span does not contain "haunted mansion" |
| Bhool Bhulaiyaa 19025 | 6 | 3 | 0 | P: relationships.1 span "to help solve the mystery" does not contain the consulting; motivations.0 norm "curiosity" not stated, and an event restated as goal; key_events.0 norm "paranormal" for "inexplicable events" |
| **Total** | **49** | **22** | **7** | |

### 7.3 Agreement with 04 (`review.json`), Measured with `cmp.py`

| | 04: S | 04: P | 04: U | Total (06) |
|---|---|---|---|---|
| 06: S | 48 | 1 | 0 | 49 |
| 06: P | 6 | 14 | 2 | 22 |
| 06: U | 0 | 0 | 7 | 7 |
| Total (04) | 54 | 15 | 9 | 78 |

(04's R verdicts are mapped to their bracketed content verdict: R(U) 5, R(S) 3.)

- Exact agreement **69 / 78 (88.5%)**, Cohen's kappa **0.77**. Unsupported vs not: **76 / 78**.
- On the 70 elements that survive the span check: both readers find the **same 4 U** (Papanasam ×2, Departed,
  Fistful). 06: S 48 / P 18 / U 4; 04: S 51 / P 15 / U 4.
- 9 disagreements. 06 stricter on 8, 04 stricter on 1:
  - Yojimbo characters.1/.2 (06 P, 04 R(U)) and relationships.0/.1 (06 P, 04 R(S)). These are all rejected by code,
    so no effect on output. 04 is inconsistent: an unstated antagonist role is P for Infernal Affairs but U here.
    The `hires` direction is reversed in the raw output, so 06 does not accept R(S).
  - Infernal Affairs relationships.0, Fistful turning_points.0, Manichitrathazhu characters.1 (uncle as
    antagonist), Bhool Bhulaiyaa key_events.0 ("paranormal" for "inexplicable"): 06 P, 04 S.
  - Yojimbo devices.0 ("false identity" for "Taking the name"): 06 S, 04 P. Borderline either way.
- P0's 85% target was set for pair labels, not elements. Proposed element-level target (**Estimate**): ≥ 85%
  exact agreement and full agreement on U. This sample meets it (88.5%; U agreement on kept elements 4/4).

### 7.4 Findings for 04 (v2)

1. **Unsupported content survives the span check.** 4 of 70 kept elements (5.7%) are U (both readers). Another 15 (04) to 18 (06)
   of 70 (21-26%) carry an unsupported detail. A valid span is not a supported claim. v2 needs the entailment pass
   (04 §2.3 item 4) before any element reaches a report.
2. **Roles are the biggest P source.** 7 of 06's 22 P verdicts involve an unstated role (antagonist/victim/parent). F3 above
   stops roles from counting as similarity.
3. **Relationship direction is unreliable** (Yojimbo ×2, Ghajini hi; Papanasam's `father_of` U). Relationship
   matches should be excluded from L5 until v2 shows direction accuracy on a blind sample.
4. **`casefold` flag not stored.** Two spans (Yojimbo place, Manichitrathazhu relationship) were matched
   case-insensitively; the stored span carries no flag, although 04 §1.2 says it is "flagged".
5. **Norm leakage** ("undercover cop" on a haunted-house film) would create false cross-film matches (T4).
6. Agree with 04: no invented endings (0 of 10 resolutions), and v1 is not ready for corpus runs.

### 7.5 Gate for v2 (06 position)

Blind 06 review on ≥ 30 new films plus these 10: kept U ≤ 2% (04's proposal, **Estimate**), 0 invented resolutions,
role and relationship-direction accuracy reported separately, 06/04 exact agreement ≥ 85%. 06 must get the films
before reading any 04 summary of them, to fix the blindness caveat in §7.1.

## 8. Review of 01's influence cases (I1-I3)

Rule applied: L4 needs L5 (text) **and** external evidence. Text basis and match counts below are from the TMDB
overviews re-read read-only. Frequency counts are phrase-level LIKE counts over the narrative pool (a floor, not
concept df), **Measured** with the query in §9.

| Case | Text basis | Matches (quotes, premise level) | External evidence (01, Sourced) | 06 label | 01's proposal |
|---|---|---|---|---|---|
| I1 Godfather (238) → Nayakan (29971) | Nayakan 136 chars < 150 | Not assessed (L0). Even read informally, overlap is gangster rise + revenge, both tropes | WP *Nayakan*: "loosely based on the life of ... Varadarajan Mudaliar and the American film The Godfather" | **Insufficient evidence**. Show the WP statement as a documented relation; do not label influence | "at most structural similarity" |
| I2 Godfather (238) → Sarkar (20968) | 307 / 169 | (1) powerful extra-legal patriarch: "organized crime family patriarch" / "runs a parallel government"; (2) attempt on his life: "barely survives an attempt on his life" / "his enemies plot to murder him"; (3) son takes over: "his youngest son, Michael steps in" / "his son takes charge". Phrase conjunction attempt ∧ "his/youngest son": 22 pool films, 7 in Crime; ∧ mob terms 3 | WP *Sarkar*: "An unofficial remake of The Godfather"; acknowledged in the opening credits | **Provisional: possible creative influence** (premise level). 3 matches on distinct dimensions; the conjunction is rare by phrase count, but each element is a gangster-genre staple and paraphrases are not counted. Confirm with concept-level conjunction df; if it fails, **shared cinematic trope** plus the documented relation | same as I1 |
| I3 Memento (77) → Ghajini ta (69636) | 371 / 281 | (1) device: "short-term memory loss ... cannot remember what happened fifteen minutes ago" / "anterograde amnesia. He is unable to remember anything beyond fifteen minutes"; (2) goal: "tracking down the man who raped and murdered his wife" / "find the people who were responsible for his lover Kalpana's murder"; (3) cause: "his accident" / "being hit by an iron rod" (compatible, weak). Memory-loss phrases 636 (0.21%); memory loss ∧ murdered partner 25 (7 in Thriller); memory ∧ "fifteen/15 minutes" 2 | WP *Ghajini (2005)*: story "takes inspiration from ... Memento (2000) and ... Happy Go Lovely"; director: "I had written half the story of Ghajini when I saw Memento" | **Possible creative influence** (premise level). Two distinctive matches (device; device ∧ murdered-partner conjunction, counted once per T3) plus a third match. Must show both WP statements (`contested_by`) and the second named source | rank recorded; both statements shown |

Additional points:
- **Correction for 01.** "Structural similarity" cannot come from overviews (P0 §2, L3 here). The text-only ceiling
  is "strong narrative similarity (premise level)". 01's expected-behaviour column for I1-I3 should change.
- **Memento ↔ Ghajini hi (14070).** The only documented link is transitive (14070 is a remake of 69636), and WP
  quotes the lead actor denying Memento as a source. Label: strong narrative similarity at most, with the remake
  relation to 69636 shown and the denial shown. No influence label on the direct pair.
- **Retrieval does not matter for labels.** Sarkar ranks 1,700+ for Godfather in every model (03, **Measured**);
  that says the system will not surface this pair, not that the pair is weak.
- **Publication.** L4 needs a publishable citation. Wikipedia quotes need CC BY-SA attribution and are an open owner
  decision (`licensing.md`). Until then, influence labels can at most cite by link (article + revision id) without
  quoting, or stay unpublished. **Unverified** whether link-only citation satisfies the owner's licence reading.
- All three "influence" sources are Wikipedia prose. None has a Wikidata P941 claim (01, **Measured**). A
  Wikipedia sentence is a secondary source; the report must attribute it ("Wikipedia states ..."), never assert it.

## 9. Commands (read only)

```bash
# Pool overviews longer than 600 chars (raw trimmed length, video = 0): 287278|34453
sqlite3 -readonly ../cinematic-universe/data/tmdb/cinematic.sqlite "SELECT count(*), sum(length(trim(overview,' '||char(9,10,13,160)))>600) FROM movies m WHERE runtime>40 AND coalesce(adult,0)=0 AND coalesce(video,0)=0 AND NOT EXISTS(SELECT 1 FROM movie_genres g WHERE g.tmdb_id=m.tmdb_id AND g.genre_id=99) AND length(trim(overview,' '||char(9,10,13,160)))>=150;"

# Influence-case phrase counts. Output: 305122|21796|30375|636|25|7|2|1225|22|7|3
# = pool, Crime(80), Thriller(53), memory-loss, memory∧partner-death, ...∧Thriller, memory∧fifteen-min,
#   attempt-on-life, attempt∧his/youngest son, ...∧Crime, Crime∧son∧attempt∧mob-terms
sqlite3 -readonly ../cinematic-universe/data/tmdb/cinematic.sqlite "WITH p AS (SELECT m.tmdb_id, lower(overview) o,
 EXISTS(SELECT 1 FROM movie_genres g WHERE g.tmdb_id=m.tmdb_id AND g.genre_id=80) crime,
 EXISTS(SELECT 1 FROM movie_genres g WHERE g.tmdb_id=m.tmdb_id AND g.genre_id=53) thr FROM movies m WHERE runtime>40
 AND coalesce(adult,0)=0 AND NOT EXISTS(SELECT 1 FROM movie_genres g WHERE g.tmdb_id=m.tmdb_id AND g.genre_id=99)
 AND length(trim(overview,' '||char(9,10,13,160)))>=150),
 f AS (SELECT *, (o LIKE '%amnesia%' OR o LIKE '%memory loss%' OR o LIKE '%remember anything%' OR o LIKE '%cannot remember%'
 OR o LIKE '%short-term memory%') mem, ((o LIKE '%wife%' OR o LIKE '%girlfriend%' OR o LIKE '%lover%' OR o LIKE '%fiance%')
 AND (o LIKE '%murder%' OR o LIKE '%killed%' OR o LIKE '%death%' OR o LIKE '%killer%')) partner,
 (o LIKE '%fifteen minutes%' OR o LIKE '%15 minutes%') fif, (o LIKE '%attempt on his life%' OR o LIKE '%plot to murder%'
 OR o LIKE '%plot to kill%' OR o LIKE '%assassinat%' OR o LIKE '%attempt to kill%' OR o LIKE '%survives an attempt%') attempt,
 (o LIKE '%crime family%' OR o LIKE '%don %' OR o LIKE '%godfather%' OR o LIKE '%gangster%' OR o LIKE '%mafia%'
 OR o LIKE '%underworld%' OR o LIKE '%parallel government%') mob FROM p)
 SELECT count(*), sum(crime), sum(thr), sum(mem), sum(mem AND partner), sum(mem AND partner AND thr), sum(mem AND fif),
 sum(attempt), sum(attempt AND (o LIKE '%his son%' OR o LIKE '%youngest son%')),
 sum(attempt AND (o LIKE '%his son%' OR o LIKE '%youngest son%') AND crime),
 sum(crime AND (o LIKE '%his son%' OR o LIKE '%youngest son%') AND attempt AND mob) FROM f;"
```

LIKE counts are substring matches (e.g. "don " also hits other words) and miss paraphrases. They are floors for
illustration, not the concept df the rules require.

## 10. Wording rules (product output)

P0 §4 stays in force (banned words, required hedges). Additions:
- Headline templates per label, all with the scope prefix "Based on the TMDB synopses (snapshot 2026-12-15), at
  premise level":
  - L4: "Both synopses describe <n> shared elements, including <distinctive>. A documented link exists:
    <attributed citation>." If contested: "Sources disagree: <A>; <B>."
  - L5: "Both synopses describe <n> shared elements, <k> of them uncommon. No documented link was found. Text
    similarity does not indicate influence."
  - L6: "The shared elements are common (found in about <N> films)."
  - L7: "Only <n> element(s) overlap."
  - L0: "There is not enough text to compare these films."
- Never "the film copies / borrows / takes from"; never "same story". Use "both synopses describe".
- External statements are attributed, never restated as fact: "Wikipedia's article on Sarkar states ...".
- Model readings carry "system reading" in the UI. Scores carry "relative score, not a probability".
- Lint (09 to implement): banned list from P0 §4 over all templates, Story DNA `text`/`norm` fields that ship, and
  rendered report strings.

## 11. Validation checks (for 07/08 code and 09 tests)

1. Every span: `excerpt[u16] == quote`; `public` correct; `src` resolves; `excerpt_md5` matches.
2. No `absence_in_source` in `similarities` or `differences`.
3. `differences` non-empty or `differences_note` set.
4. `label_rule` consistent with recomputed rule from the report's own fields (re-derivable in the browser).
5. L4 only with `external_evidence` non-empty and candidate earlier; L4/L5 never in `mode = browser`.
6. L2/L3 never in V1.
7. No trope-flagged match counted as distinctive; two matches on the same span pair counted once.
8. Banned-word lint passes.

## 12. Dependencies and open issues

- 04: v2 with entailment pass, `casefold` flag, concept ids; send v2 sample films to 06 before any summary.
- 01: change expected label for I1-I3 (no "structural similarity" from text); add contested statements as data.
- 02: `overview_norm`, `text_md5`, flags; add `excerpt_md5` for the 600-char excerpt.
- 07/08: implement §2 span object and §3 report; browser recomputes the label from the report fields (§11.4).
- 09: calibrate the 0.5% and 2% thresholds on 01's validated pairs and same-genre random pairs; implement lint.
- 10 / owner: Wikipedia citation format (link-only vs quoted with attribution) gates L4 publication.
- 06: `tropes.yaml` once concept ids exist; L5 for I2 needs concept-level conjunction df.
