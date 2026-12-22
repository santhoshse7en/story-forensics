# Story DNA specification

Owner: 04 narrative-intelligence. Date: 2026-12-22. Status: **Planned** (spec + 10-film sample run; no product code).
Claim labels: **Measured** (command shown), **Sourced** (citation), **Estimate**, **Unverified**.

Inputs: taxonomy and slots from 01 (`docs/research/cinema/P0_RESEARCH_SPEC.md` §2-3), claim types, labels and trope
rules from 06 (`docs/research/evidence/P0_EVIDENCE_FRAMEWORK.md` §1-3), corpus fields and spoiler findings from 02
(`docs/data/P0_DATASET_AUDIT.md` §2, §5, §7), static-site constraints from ADR 0002, LLM timing from 10
(`docs/architecture/P0_INFRA_ASSESSMENT.md` §4).

Source reality: one English TMDB overview per film, 2-4 sentences, usually without the ending. 02 found an ending or
twist in 4 of 60 sampled long overviews (6.7%, CI 2.6-15.9%, **Estimate**, audit §5). Story DNA is therefore a
**premise-level** description. Missing slots are the normal case, not an error.

## 1. Schema

### 1.1 Stored form (offline, one JSON document per film and text version)

Key: `(tmdb_id, text_md5, model_digest, prompt_version)`. Same key means reuse; any change means re-extract.
`text_md5` is the MD5 of `overview_norm` (UTF-8), as defined by 02 (audit §7: NFC, CR and NBSP to space, whitespace
collapsed, trimmed). Offsets index into `overview_norm`.

```json
{
  "tmdb_id": 69636,
  "schema_version": "0.1",
  "source": {"source": "tmdb", "field": "movies.overview", "snapshot_date": "2026-12-15",
             "text_md5": "<32 hex>", "chars": 281},
  "extractor": {"model": "qwen2.5:7b", "model_digest": "845dbda0ea48", "prompt_id": "story_dna",
                "prompt_version": "v1", "temperature": 0, "seed": 0},
  "dna": {
    "premise":            {"status": "stated", "text": "...", "norm": "...", "span": {...}},
    "characters":         {"status": "stated", "items": [
                            {"id": "c1", "name": null, "descriptor": "business tycoon with anterograde amnesia",
                             "norm": "business tycoon", "role": "protagonist", "span": {...}}]},
    "relationships":      {"status": "stated", "items": [{"a": "c1", "b": "c2", "type": "lover", "span": {...}}]},
    "motivations":        {"status": "stated", "items": [{"character": "c1", "text": "...", "norm": "...", "span": {...}}]},
    "central_conflict":   {"status": "not_in_source"},
    "inciting_incident":  {"status": "stated", "text": "...", "norm": "...", "span": {...}},
    "key_events":         {"status": "stated", "items": [{"text": "...", "norm": "...", "span": {...}}]},
    "turning_points":     {"status": "not_in_source", "items": []},
    "setting":            {"time": {"status": "not_in_source"},
                           "place": {"status": "stated", "text": "...", "span": {...}},
                           "milieu": {"status": "not_in_source"}},
    "distinctive_devices": {"status": "stated", "items": [{"text": "...", "norm": "anterograde amnesia", "span": {...}}]},
    "resolution":         {"status": "not_in_source"}
  },
  "validation": {"elements_proposed": 6, "elements_rejected": 1, "dangling_refs": []}
}
```

`span` = `{"start": int, "end": int, "quote": str}`, code-point offsets with `overview_norm[start:end] == quote`.

| Slot | Kind | Meaning (01 §3 slot it maps to) |
|---|---|---|
| `premise` | single | One-line situation of the story |
| `characters` | list | Each with `role` from a fixed set: protagonist, antagonist, ally, love_interest, family, victim, authority, other (01: protagonist situation; Propp-style roles) |
| `relationships` | list | Directed `a` → `b` with a short `type` (01: relationship configuration) |
| `motivations` | list | A stated goal of one character |
| `central_conflict` | single | Who is against whom or what, with `parties` |
| `inciting_incident` | single | The event that starts the story |
| `key_events` | list, in text order | Other stated events. Text order is not story order (01 §1, fabula vs syuzhet) |
| `turning_points` | list | Only when the text marks a change ("Things take a turn", "Years later") |
| `setting` | time / place / milieu | 01: setting |
| `distinctive_devices` | list | Unusual, specific devices (01: "specific unusual device") |
| `resolution` | single | Only when the text states how the story ends |

### 1.2 Rules the schema enforces

1. **Every element has a span.** A span is valid only if the quote is found in `overview_norm` by code. The model
   never produces offsets; code finds the quote (exact match first, then a case-insensitive match that is flagged).
   An element whose quote is not found is **dropped and logged**, never repaired. This is 06's rule 1.2 ("a span is
   valid only if `source_text[char_start:char_end] == quoted_span`") applied at extraction time.
2. **"Not in source" is a status, not a value.** `status: not_in_source` means the overview does not say. It maps
   to 06's `absence_in_source` claim type. It can never appear as a similarity or a difference (§3.4).
3. **Resolution and twists are never inferred.** `resolution` is `stated` only with a quote that states the
   outcome. A question in the text ("can he get away with it?") is not an outcome.
4. **Referential integrity.** Ids used in `relationships`, `motivations` and `central_conflict.parties` must exist in
   `characters`; otherwise the element is dropped. (The P1 sample runner only reports dangling ids; none occurred
   in the 10 films. Production code must drop them.)
5. **Each element becomes one 06 `extracted_element` claim**: `film_id`, `source = tmdb`, `field = overview`,
   `snapshot_date`, `text_md5`, `quoted_span`, `char_start`/`char_end`, `extractor` (model, digest, prompt id and
   version). Paraphrase (`text`) and label (`norm`) are model output and are shown as such, never as quotes.
6. Films with `overview_len < 150`, `boilerplate = true` or `non_narrative_suspect` (02's corpus flags) get no
   Story DNA. They are labelled "insufficient evidence" (06 §2) without an LLM call.

## 2. Extraction

### 2.1 Pipeline

1. Read `overview` read-only from `cinematic.sqlite`; normalise per 02; compute `text_md5`.
2. Skip if the key `(tmdb_id, text_md5, model_digest, prompt_version)` exists in the output JSONL (resumable,
   same pattern as `story_embed`'s text-MD5 cache and 10's run rules).
3. One Ollama `/api/chat` call: `qwen2.5:7b`, temperature 0, seed 0, `num_ctx` 4096, structured output (`format` =
   JSON schema in the prompt file). Sequential calls; the GPU is shared with embedding jobs.
4. Code attaches spans (rule 1), checks references (rule 4), writes the stored form and the raw response.

Prompt: `prompts/narrative/story_dna_v1.md` (system text, user template, JSON schema, changelog). The model is not
given the title, year or language. With the title it could fill gaps from what it remembers about famous films,
which is exactly the "not in source" content we must not produce. (Design choice, not measured.)

### 2.2 Sample run (Measured, n = 10)

Sample: 5 positive pairs from `experiments/retrieval/p0/pilot_pairs.py`, all in the pool with overview ≥ 150
chars. Chosen to mix Indian and international films and overview lengths (176-414 chars): Drishyam (244049) /
Papanasam (330421), Infernal Affairs (10775) / The Departed (1422), Yojimbo (11878) / A Fistful of Dollars (391),
Ghajini ta (69636) / Ghajini hi (14070), Manichitrathazhu (84368) / Bhool Bhulaiyaa (19025).

Command: `python3 -I data/p1/story_dna_sample/run_sample.py` (outputs in `data/p1/story_dna_sample/{raw,dna}/`,
`runs.jsonl`; gitignored). Ollama 0.32.3, `qwen2.5:7b` Q4_K_M, digest 845dbda0ea48. 2 min 3 s wall for 10 films.

| Measure | Value |
|---|---|
| Valid JSON | 10 / 10 |
| Cold first call (includes 3.2 s model load) | 10.8 s |
| Warm latency per film (n = 9) | mean 12.4 s, median 12.4 s, range 9.2-15.9 s |
| Prompt tokens | 512-569 |
| Output tokens | mean 556, range 312-749 |
| Decode speed | 47.4-48.6 tok/s |
| Elements proposed | 78 (7.8 per film) |
| Quote found exactly / case-insensitive / not found | 68 / 2 / 8 |

Agent 03 may have been using the GPU during the run. Contention was not measured. 10 measured ~52 tok/s in P0.

**Element-level support check.** One reader (04) compared every element with its source text. This was not blind
and has not been independently checked; 06 should re-check. Verdicts and reasons for each element:
`data/p1/story_dna_sample/review.json`.

| Verdict | Count (of 78) | Meaning |
|---|---|---|
| S, supported | 51 | Claim and span both supported by the text |
| P, partly unsupported | 15 | Core claim is in the text, but one detail is not: an unstated role (antagonist, or the victim's parent's gender) 4; a `norm` label that adds meaning ("vengeance" for "find the people responsible", "accident" for "hit by an iron rod", "film noir influence") 6; a quote that does not contain the claim 2; an event restated as a goal 1; a relationship read in the wrong direction 1; a paraphrase that swaps killer and victim 1 |
| U, unsupported, kept by code | 4 | Main claim contradicts the text: Papanasam's daughter called "victim of the murder" (she committed it); the cop as the daughter's father; in The Departed, the career criminal "opposes" the kingpin; in A Fistful of Dollars, a span that does not mention the character |
| R, rejected by code (quote not in source) | 8 | 5 of them also had unsupported content (two invented motivations with the quote "null", unstated roles, "was responsible for her murder"). 3 had supported content but a paraphrased quote |

Summary, **Measured, n = 78 elements from 10 films**:
- **9 of 78 (11.5%)** elements had an unsupported main claim. The span check caught 5 of them and missed 4.
- After the span check, 70 elements remain. Of these, 4 (5.7%) are unsupported and 15 (21%) carry an unsupported
  detail.
- **0 of 10** films had an invented resolution or ending. Papanasam's "can he get away with it?" stayed open.
- No output used facts from outside the text that I could detect. The Papanasam cop was called the victim's
  "father". The text does not give the parent's gender, so that is an inference, not recalled film knowledge.

**Recall is the main weakness** (filled slots out of 10 films): premise 0, central conflict 1, inciting incident 1,
turning points 1, setting time 0, place 3, milieu 0, resolution 0 (correct). Characters 10, key events 10,
motivations 8, relationships 8, devices 7. Clear misses include "Mexican village of San Miguel" (place),
"race against time to expose the mole" (conflict), and the son of a police inspector in Drishyam (character).
Other defects: `name` left `null` for named characters in 5 films (Georgekutty, Sanjay Ramaswamy, Siddharth...);
`norm` copied from the prompt's examples ("undercover cop" on Manichitrathazhu's motivation); character `norm` equal
to a role word ("protagonist", "antagonist"...) for 19 of 27 characters, which makes it useless for rarity; and
common tropes (haunted ancestral house) filed as distinctive devices.

Is v1 good enough? **No.** It is a usable span-traceable skeleton, but it is not ready for corpus runs.

### 2.3 Changes for prompt v2 (Planned, to test on the same 10 plus 10 new films)

1. Make `premise`, `central_conflict` and `inciting_incident` required objects. Rule 3 currently says "leaving a
   slot empty is correct and expected", which seems to over-suppress them. Keep `resolution` nullable.
2. Quotes ≤ 15 words. Drop `descriptor` (the quote already carries it) and `text` on characters. This should cut
   output tokens roughly in half (**Estimate**) and fix "whole sentence as quote".
3. Remove concrete example labels from the `norm` rule, or use labels outside film plots. The example leaked.
   Forbid role words as `norm`.
4. Two-step check: span validation (code) plus an entailment pass for P/U cases. That could be a second short
   LLM call only on roles and `norm`s, or an NLI model. Doubling the calls needs a cost decision (§5).
5. Do not trust the model's `distinctive_devices` judgement. Distinctiveness comes from corpus frequency (§3.2).
6. Acceptance gate before any batch: on ≥ 30 films with blind review by 06, unsupported kept ≤ 2%, invented
   resolution = 0, premise filled ≥ 90% (**Estimate** targets for the owner to confirm).

## 3. Comparison (design only)

Input: two stored Story DNAs. Output: the `similarities`, `differences` and `not_comparable` arrays and the
`element_overlap` / `distinctive_overlap` scores of 06's report schema (§1.3). 06's rules choose the label; 04 never
emits a label.

### 3.1 Canonical elements

`norm` strings vary ("anterograde amnesia" vs "anterograde_amnesia", "mob boss" vs "mob kingpin"). Offline:
1. Clean up each string: lowercase, `_` to space, strip punctuation, lemmatise.
2. Embed the cleaned strings (the corpus embedder chosen by 03; strings are short) and cluster them
   (agglomerative, cosine threshold tuned on a hand-labelled set) into **concept ids**, per slot family.
3. Store `concept_id` on each element. Keep the clustering version in the manifest.

### 3.2 Rarity weighting

- `df(c)` = number of pool films with ≥ 1 element in concept `c`. Weight `w(c) = log(N / df(c))`, N = films with
  Story DNA. This is 06 rule T2 (IDF over extracted elements, not raw strings).
- **Genre-conditional df** (06 rule G1): for a pair sharing genre g, also compute `df_g(c)`. If c is in ≥ 2% of
  genre g (**Estimate**, 06), it is a trope for this pair, whatever its pool-wide weight.
- **Trope list** (06 rule T1, `tropes.yaml`, owned by 06): a matched concept on the list gets
  `is_generic_trope = true` and adds 0 to `distinctive_overlap`.
- **Conjunctions** (01 §3.2, 06 rule T3): for matched pairs of concepts (protagonist situation × conflict, device ×
  motivation) use the measured co-occurrence df, not a product of single weights. Precompute co-occurrence only for
  concept pairs that occur in ≥ 2 films (sparse).
- **Distinctive** = not a trope and `df < 0.5%` of N (06's proposal, **Estimate**, about 1,500 films for the current
  pool).

### 3.3 Alignment

1. **Slots compared like with like**: premise↔premise, conflict↔conflict, inciting↔inciting,
   devices↔devices∪key_events (a device can be stated as an event, as with Ghajini hi's
   "photographs, notes and tattoos"), setting parts pairwise.
2. **Characters**: build a similarity matrix over role compatibility (protagonist↔protagonist, etc.) and concept
   similarity, then solve a one-to-one assignment (Hungarian method). Unassigned characters are not differences.
3. **Relationships** are compared after the character mapping: `(a, type, b)` matches if the mapped ids and the
   type concept match. This is how 01's "relationship configuration" (mirror moles) becomes testable.
4. A match needs concept equality or a cosine score above a tuned threshold. Each match produces 06's
   `model_interpretation` claim linking the two `extracted_element` claims, with `idf`, `corpus_freq` and
   `is_generic_trope`.
5. Scores: `element_overlap` = matched slots / slots stated in both. `distinctive_overlap` = sum of `w` over
   distinctive, non-trope matches. Both are labelled "relative score, not a probability" (06 §4) until calibrated
   against the benchmark (09) and same-genre random pairs (01 §3.3).

### 3.4 Differences and not-comparable

- **Difference** only if both films have the slot `stated` and the aligned elements conflict. Two kinds, matching
  06: `contradiction` (incompatible facts: amnesia vs no memory problem stated as such) and `divergent_choice`
  (same slot, different stated value: Varanasi palace vs Madampalli ancestral home). Each difference quotes both
  spans, phrased "Film A's synopsis describes X; Film B's describes Y" (06 §4).
- **Not comparable**: the slot is `not_in_source` on either side (always the case for `resolution` in this sample),
  or the dimension does not exist in the data (scene, structure). It goes to `not_comparable` with reason
  `absent_in_query` / `absent_in_candidate` / `not_in_dataset`.
- If no difference exists, the report carries 06's explicit note "no comparable differences found in the available
  text".

### 3.5 Worked example from the sample (Ghajini ta 69636 vs Ghajini hi 14070)

Pool frequencies are phrase counts in pool overviews (≥ 150 chars), standing in for concept df until extraction
exists. **Measured**: the command below returned `305122|4|450|296|1184|392|6|6901|676|58|4490`, for pool, "anterograde amnesia", "amnesia", "tattoo", "undercover", "mole",
"undercover" ∧ "mole", "avenge/revenge", "girlfriend" ∧ ("murder"/"death"), "ancestral" ∧ (haunt/curse/
supernatural/paranormal), "haunt". "mole" is a substring match and also counts words like "molest".

```
sqlite3 -readonly ../cinematic-universe/data/tmdb/cinematic.sqlite "WITH p AS (SELECT lower(overview) o FROM movies m
WHERE runtime>40 AND coalesce(adult,0)=0 AND NOT EXISTS(SELECT 1 FROM movie_genres g WHERE g.tmdb_id=m.tmdb_id AND
g.genre_id=99) AND length(trim(overview,' '||char(9,10,13,160)))>=150) SELECT count(*), sum(o LIKE '%anterograde
amnesia%'), ... FROM p;"
```

| Dimension | Ghajini ta (quote) | Ghajini hi (quote) | df / w = ln(305122/df) | Result |
|---|---|---|---|---|
| Device | "suffers from anterograde amnesia. He is unable to remember anything beyond fifteen minutes." | "A man suffering from anterograde amnesia as a result of a violent attack in the past" | 4 / 11.2 | Distinctive match |
| Motivation | "sets out on a quest to find the people who were responsible for his lover Kalpana's murder" | "sets out to avenge his girlfriend's death" | revenge 6,901 / 3.8 | Match, generic (trope list: revenge) |
| Victim relation | "his lover Kalpana's murder" | "his girlfriend's death" | 676 / 6.1 | Match. 0.22% of the pool, under the 0.5% cutoff, so distinctive pool-wide by phrase count; probably a trope inside thrillers, which needs `df_g` |
| Inciting | "After being hit by an iron rod" | "as a result of a violent attack in the past" | n/a | Compatible, not a difference |
| Memory aids | not in source | "with the aid of photographs, notes and tattoos" | tattoo 296 | Not comparable (absent_in_query) |
| Ending | not in source | not in source | — | Not comparable |

Differences: none. The report carries "no comparable differences found in the available text". By 06's rules, this
has 3 matches on different dimensions. Whether it reaches "strong narrative similarity (premise-level)" depends on
the victim relation: 06 needs ≥ 2 distinctive matches, and only the amnesia device is distinctive without doubt.
The genre-conditional df decides it. The pair is a documented same-director remake (01 P12), so `relation_checks` reports that as a sourced
fact. The example also shows why v1's `norm` errors matter: Ghajini ta's motivation was normed "vengeance", but its
text says "find". A careful aligner should match on the hi film's "avenge" plus the shared murder, not on that norm.

Counter-example from the sample: Drishyam vs Papanasam share "son of a police inspector" / "the son of a cop", but
v1 did not extract the son as a character in Drishyam, so no match would be found. Extraction recall limits
comparison recall.

## 4. Static export (GitHub Pages)

**Nothing here is published until 10's licensing assessment is accepted by the owner** (ADR 0002). The
`text` paraphrases are LLM output derived from TMDB text; they fall under the same gate.

### 4.1 What ships

| Ships | Does not ship |
|---|---|
| Per element: slot, concept id, span offsets, character id/role, relationship endpoints | Raw LLM responses, `text` paraphrases (unless 10 and 08 decide to show them), extractor logs |
| Per film: `tmdb_id`, short `text_md5` prefix, prompt version | Per-element provenance (it is the same for every element of a film; kept once in the manifest) |
| Shared: concept vocabulary (id → label, df, trope flag), manifest (model digest, prompt version, clustering version, snapshot) | Co-occurrence tables for every pair (too large; see 4.3) |

Spans need the overview text in the browser to show quotes. Shipping the overview once and pointing into it with
offsets is cheaper than shipping quotes. In the sample, quotes total 556 bytes per film against a 299-byte overview
(ratio 1.86, because spans overlap; **Measured**, script in `docs/agents/reports/P1-04-narrative-intelligence.md`). JavaScript strings index in UTF-16
code units, so the exporter converts code-point offsets to UTF-16 offsets. If overviews cannot be published, the
site can show labels and concepts but not quotes. That breaks the "quoted source text" principle, so comparisons
would then need to be precomputed with quotes, or the feature dropped.

### 4.2 Compact form and size (Measured on the 10 sample films; scale-up is an Estimate)

```json
{"i":330421,"m":"cf08d999","v":1,"e":[["cc",27,0,103],["ch",0,0,103,"c1","protagonist"],["rl",2,150,182,"c3","c2","father_of"]]}
```

| Form | Raw bytes/film | gzip bytes/film |
|---|---|---|
| Stored form (minified JSON) | 2,308 | 398 |
| Compact, `norm` strings inline | 328 | 116 |
| Compact, concept ids | 236 | 80 |

Gzip is per 10-film blob, so per-film figures will be better in larger shards. At ~236 B raw / ~80-120 B gzip per film,
**Estimate**: 34k films (tier A) ≈ 8 MB raw / 3-4 MB gzip; 287k (pool, `video = 0`) ≈ 68 MB raw / 23-33 MB gzip.
Concept vocabulary: unknown size until clustering. At 50k-200k concepts × ~25 B it would be 1.3-5 MB (**Estimate**).
All of these fit the 1 GB Pages limit, but 08 and 10 own the overall budget. v2's extra filled slots will add
perhaps 30-50% (**Estimate**).

### 4.3 Browser vs precomputed

- **Precomputed offline** for each film's retrieval neighbours (03's top-k, e.g. k = 20-50): alignment, matches,
  differences, `distinctive_overlap`. These steps need co-occurrence tables, genre-conditional df, the trope list and
  (optionally) the LLM, none of which should ship. Size: about 20 pairs × ~150 B gzip ≈ 3 KB per film, so ~100 MB
  for tier A at k = 20 (**Estimate**, unmeasured). That is the largest Story DNA asset; k and the film set must
  be chosen to fit 10's budget.
- **In the browser** for arbitrary pairs the user picks (not in the neighbour list): concept-id equality matching,
  IDF from the shipped vocabulary, role-constrained character alignment (small matrices, cheap), differences from
  `stated` slots. The browser version has no conjunction df and no cosine near-matches. It must say so and show
  lower confidence. Labels in that mode come from 06's rules, with the "strong" label withheld (**proposal**, needs
  06's agreement).
- User free-text input cannot get a Story DNA on the static site, because there is no LLM in the browser
  (ADR 0002). Documented limitation.

## 5. Throughput and coverage

Basis: warm mean **12.4 s/film** for prompt v1 (**Measured**, n = 9, §2.2), sequential, one Ollama slot, GPU
possibly shared. 10's P0 basis was 4.1-4.2 s/film with 170-250 output tokens (**Sourced**,
`docs/architecture/P0_INFRA_ASSESSMENT.md` §4). v1 is about 3× slower because it emits ~556 tokens. Decode speed is
the same (~48 vs ~52 tok/s).

| Set | Films | v1 at 12.4 s | v2 target ~6 s (**Estimate**: ~270 output tokens at 48 tok/s + ~0.3 s prompt) | 10's P0 estimate at 4.2 s |
|---|---|---|---|---|
| Tier A (≥ 10 votes, ≥ 300 chars) | 34,094 | 117 h (4.9 days) | 57 h | 40 h |
| Pool, `video = 0`, ≥ 150 chars | 287,278 | 990 h (41 days) | 479 h (20 days) | 335 h |
| Pool ≥ 150 chars (before `video` filter) | 305,122 | 1,051 h (44 days) | 509 h (21 days) | 356 h |

Film counts are **Sourced** from 02 (audit §2). Hours = films × seconds / 3600 (**Estimate**). Not measured:
Ollama parallel slots (`OLLAMA_NUM_PARALLEL`), which could raise throughput on a single GPU; and the cost of a
second verification pass (§2.3 item 4), which would add roughly 30-60%.

Coverage: Story DNA exists only for pool films with overview ≥ 150 chars and no boilerplate or non-narrative flag:
at most 287,278 of 1,287,230 films (22%). Every other film is "insufficient evidence" for narrative comparison.
Because endings appear in ~7% of long overviews (02), `resolution` will be `not_in_source` for most films. Ending
comparison needs a second source (Wikipedia plots, gated in ADR 0002).

**Recommendation (Estimate):** after v2 passes the §2.3 gate, run tier A first (~57 h of GPU at v2 speed, about
5-6 overnight runs), resumable. Running the full pool needs explicit owner approval (role rule: no catalogue-wide extraction
without it).

## 6. Risks and open issues

- Model reads roles in: v1 labels "antagonist" and "victim" without textual basis. Roles feed character alignment,
  so wrong roles create false matches. v2 and the verification pass target this.
- `norm` labels carry the model's interpretation into rarity statistics. If "vengeance" is applied to "find the
  people responsible", it inflates the df of a trope and deflates real distinctiveness.
- One reader, not blind, n = 78 elements. The support rates have wide uncertainty and need 06's independent check.
- Sample is all famous films from documented remake pairs (01 §5, survivorship). Obscure and badly-written
  overviews are untested.
- Code-point vs UTF-16 offsets (§4.1). Non-BMP characters are rare in English overviews, but the exporter must
  convert.

## 7. Dependencies

- 02: `overview_norm`, `text_md5`, `in_pool`, `boilerplate`, `non_narrative_suspect` in the canonical corpus.
- 03: neighbour lists (k, film set) for precomputed comparisons; the embedder for concept clustering.
- 06: blind re-check of `review.json`; `tropes.yaml`; agreement on the browser-mode label restriction (§4.3).
- 07/08: shard format and manifest; browser comparison code follows §3 and §4.
- 09: frozen benchmark pairs and same-genre random baselines for threshold tuning.
- 10: licensing decision on publishing overviews and derived paraphrases; asset budget.
- 00: approve moving the runner from `data/p1/story_dna_sample/run_sample.py` (gitignored, not reproducible from
  git) into `src/storyforensics/narrative/` with unit tests.
