# P1 proof slice: UI wording review (06)

Reviewer: 06 evidence-verification. Date: 2026-12-22. Branch `p1-proof-slice`, HEAD `c74eb25`.
Line numbers are for HEAD `c74eb25`. The working tree had uncommitted edits by the UI session while I read
(`web/ui/components.js`, `film.js`, `investigate.js`, `data.js`); where that matters it is said below.

Scope: every string a visitor reads in `web/index.html`, `web/ui/copy.js`, `web/ui/casebook.js`,
`web/ui/components.js`, `web/ui/dna.js`, `web/ui/views/*.js`, and the parts of `web/js/strings.js` the new UI shows
(the "Found by" labels and legend). Rules checked: AGENTS.md product principles, `PRODUCT.md` evidence rules,
`P1_EVIDENCE_SCHEMA.md` (labels L0-L7, sourced facts vs text evidence).

I did not edit `web/`. 00 routes the fixes.

## 1. Verdict

No banned word appears anywhere (Measured, §6). No percentage, confidence or score is shown; rank is always
explained as an order. The seven label names match AGENTS.md exactly. Scene limits are stated well. Story DNA is
called experimental and unvalidated wherever pilot data shows.

**Not yet releasable as worded.** Seven must-fix items: the hero headline overclaims; three casebook relations are
called "Official", which the cited Wikidata properties do not say; two passages describe a "30 rarest words"
reduction that the engine does not do; the "Principles" block and the casebook lede describe features this build
does not have (trope marking, differences, "what the synopses support"); "None recorded" presents an unchecked
relation as a finding; and nothing stops the pilot Story DNA sidecar from being deployed.

## 2. Must fix (blocking)

| # | Where (HEAD) | Text now | Why it breaks a rule | Replacement |
|---|---|---|---|---|
| M1 | `views/home.js:194` (H1); `copy.js:6`; `index.html:12` (`<title>`); `views/read.js:24` (About lede) | "Investigating the DNA of every story." | "DNA" is the site's own name for Story DNA, which is not published (home.js:183 says so). "Every story": the test build has 5,000 films; even the full build covers the narrative pool (279,624 of 1,287,230 films), never every story. The status line that would correct it (`hero-sample`) sits below the console and mentions only the sample. Claims coverage and a capability that do not exist. | Preferred H1 until Story DNA ships: **"Find films that tell a similar story, and see the evidence."** If the owner keeps the tagline (it is in `PRODUCT.md`), put a status line directly under the H1, before the console: **"Test build: 5,000 films. Story DNA is not published yet. Results are based on shared words and similar synopses."** (count from the manifest). `<title>`: "Story Forensics: narrative similarity in film, with quoted evidence". About lede: same sentence as the meta description (index.html:11). Owner decision; see §5. |
| M2 | `casebook.js:8`, `:14`, `:17` (`kind`) | "Official remake" (The Departed, Papanasam, Bhool Bhulaiyaa) | The card cites Wikidata P144 "based on" / P4969 "derivative work". Neither property records whether a remake was licensed or credited. I re-checked the five pairs live (§6): the links exist, nothing says "official". The word comes from 01's classification column in `P1_EVAL_PAIRS.md`, which is not the cited source. Contrast: 01 notes Fistful is an unlicensed remake, so "Official" on three cards and plain "Remake" on Fistful implies the source distinguishes them. A sourced fact must say only what its source says. | `kind: "Remake (Wikidata)"` for all five. Keep the `fact` sentences: they say "Wikidata records ...", which is correct. If "official" matters, cite a source that says it (e.g. a rights statement) as a separate fact. |
| M3 | `copy.js:19` (Story mode "You get"); `copy.js:20` (Story mode limit); `views/read.js:44`; `views/investigate.js:59` | "The same search, using the 30 rarest words of your text so common words do not drown the signal." / "Long texts are reduced to their rarest words." / "Long texts are reduced to their 30 rarest words." / "... or were dropped as too common in a long text." | No such reduction exists. `queryTerms()` (`web/js/engine/bm25.js:9`) keeps every unique token; `bm25Search` scores all of them; `keywordSearch` (`web/ui/data.js:110`) does not receive the mode. All three modes run the identical search. Describes undocumented functionality (AGENTS rule 3). | Story "You get": **"The same keyword search, over a longer text. Longer texts share words with more films, so check the matched words."** Story limit: **"Story DNA is not extracted from your text in the browser. Only shared words are compared."** read.js:44: **"When you investigate your own text, keyword search runs in your browser. All three modes run the same search; the mode changes the guidance, not the method."** investigate.js:59: **"Struck words appear in no synopsis of this build."** (If 08 later implements a cap, restore the wording with the real number.) |
| M4 | `views/home.js:163-165` (Principles list) | "Differences, too: Each comparison says where the films differ. ..." / "Tropes are named: Common devices such as revenge or amnesia are marked as tropes, apart from distinctive matches." | Present-tense claims of features this build lacks. The comparison page itself says story differences are not available (`copy.js:109`), and no trope marking exists in the UI. A principles block must not promise what the page under it does not do. | "Differences, too": **"Each comparison has a 'Where they differ' section. Until Story DNA passes review it lists documented facts only. A detail missing from a synopsis is never counted as a difference."** "Tropes are named": **"Tropes are named (planned): when labels are issued, common devices such as revenge or amnesia will be marked as tropes, apart from distinctive matches. This build marks no tropes."** |
| M5 | `views/home.js:133` (casebook lede) | "Five documented remakes from the research set. Each page shows what the two synopses support, what they do not, and the sourced fact that links them." | "What the two synopses support / do not" is the reviewed Story DNA comparison, which is not published. On the public build (no sidecar) the page shows shared words, facts and limits. In the preview it shows the failed v1 pilot, which does not establish support. | **"Five remakes recorded in Wikidata. Each page lines the two synopses word by word, lists the documented facts, cites the record that links them, and states what cannot be compared."** |
| M6 | `views/compare.js:91` (relation card, no casebook entry) | "None recorded" / "No documented link between these films is recorded here." | Only five pairs were checked. For every other pair nothing was looked up, so "None recorded" in verdict-sized type reads as a negative finding (e.g. Memento / Ghajini (ta) has a documented, contested influence statement). Same principle as "not in source is not a difference": absence of a check is not evidence of absence. | Label: **"Not checked"**. Body: **"This build checks documented links for five listed remakes only. No record was looked up for this pair. Text similarity does not indicate influence."** |
| M7 | Release gate, not copy: `web/ui/data.js:151` fetches `ui-preview/sidecar.json`; `infra/pages/assemble.sh:41` includes any `*.json` outside test dirs; `infra/pages/check_site.py` has no rule for it | (pilot Story DNA, review verdicts, quotes) | `copy.js:77` promises the pilot elements "will not appear on the public site". Nothing enforces that: a `web/ui-preview/sidecar.json` present at assembly time ships. The pilot failed QC (premise 0/10, 9/78 unsupported), and its quotes come from the full overview, so it can publish text past the 600-character cap (`copy.js:84` "Quote lies outside the published excerpt" exists for that case). 06 blocks release of these claims. | 10 / 07: `assemble.sh` skips `ui-preview/`; `check_site.py` errors on any `ui-preview/` path or a file named `sidecar.json`; a test in `infra/pages/test_check_site.py`. Until then the copy promise is unverified. |

## 3. Should fix

| # | Where (HEAD) | Text now | Problem | Replacement |
|---|---|---|---|---|
| S1 | `views/compare.js:87-90` (relation card) | Heading "Documented relation", `rel.kind` in `verdict-label` type, next to the Classification card | The fact is correctly attributed ("Wikidata records ..."), but it sits in the verdicts row in verdict typography, with no sentence saying it is not a text finding. Schema L1: the relation is a sourced fact, "never presented as a discovery". | Add under the kind: **"A recorded fact about the films' history, from Wikidata. It is not a finding from the synopses."** Consider moving the card into "Documented facts". |
| S2 | `casebook.js:11` | "Remake, same director" (Ghajini) | True (Wikidata P57 = Q1282992 for both, §6), but the cited properties are P144 only, and Papanasam also has the same director (Q14566057) without the note. | Either drop "same director" (kind "Remake (Wikidata)", director shows in the facts table) or add it to both, citing P57 in the fact sentence. |
| S3 | `views/home.js:87` (hero specimen caption) | "Numbered rules mark the ${n} words both synopses use. Shared words are not evidence; the comparison shows what is." | `sharedTerms(…, 9)` caps at 9, so "the 9 words both synopses use" can undercount. "The comparison shows what is [evidence]" overclaims: in this build it shows the same shared words plus facts. | **"Numbered rules mark the first ${n} words both synopses use. Shared words are not evidence of similarity. The full comparison adds the documented facts and what cannot be compared."** |
| S4 | `views/compare.js:65` | "${n} shared words" | Capped at 30 (`compare.js:58`); reads as a total. | When capped: **"First 30 shared words"**. Otherwise unchanged. |
| S5 | `copy.js:91` (`compareScope`) | "Based on the TMDB synopses (snapshot …), at premise level." | "At premise level" is the qualifier for an issued L5 label. With no label it suggests an analysis was done at that level. | **"Based on the TMDB synopses (snapshot …). Synopses are short and mostly describe the premise."** |
| S6 | `copy.js:95` (`inData`) | "How the two films are connected in the data" | "Connected" suggests a link between the films. It is two list positions. | **"Where each film appears in the other's similar-films list"** |
| S7 | `copy.js:109` (`differBody`) | "… Only the documented facts above differ for certain." | Some facts are "Same"; the sentence means "can be compared". | **"… Only the documented facts above can be compared for certain."** |
| S8 | `copy.js:103` (`comparable`), `compare.js:112` (highlighted chip) | "Both state this" | Highlighted chip on rows where both synopses state, say, a premise. Easy to read as "these match". | **"Stated in both, not matched"** (keep `notComparable` "Cannot be compared"). |
| S9 | `copy.js:14`; `copy.js:43` | "share its distinctive words"; "Showing the N with the most distinctive overlap" | "Distinctive" is a term of art in the label rules (distinctive vs trope match, L5/L6). BM25 rewards rare words, not distinctive story elements. | `copy.js:14`: **"Films whose synopses share its rarer words, each with the matched words lined."** `copy.js:43`: **"… Showing the N that share the rarest words, from K index words."** |
| S10 | `views/home.js:195` (hero lede) | "Story Forensics finds films that tell something similar" | The engine finds films whose synopses share words or read alike, not films that tell a similar story. | **"Story Forensics finds films whose synopses describe something similar"** |
| S11 | `views/investigate.js:201` | "… examine every film the engine finds, with its evidence." | "Its evidence" is shared words only. | **"… examine every film the search finds, with the words it shares with your text."** |
| S12 | `copy.js:146` (LABELS, Structural similarity) | "The stories are built the same way (roles, turns, arc) while their surface details differ." | Schema L3: never fires on TMDB overviews (no event order). Scene resemblance states its limit; this one does not. | Append: **"Needs plot text that gives the order of events. TMDB synopses do not, so this build cannot issue it."** |
| S13 | `views/read.js:57` (Methodology "Facts and readings") | "credited remakes from Wikidata" | Wikidata P144/P4969 are not screen credits. | **"remake links recorded in Wikidata (P144 'based on', P4969 'derivative work')"** |
| S14 | `views/home.js:179`; `views/read.js:64` | "a sample of 5,000 films" (hard-coded) | Will be wrong on any other build. | Use `manifest.counts.published_films`, as `C.testBuild` already does. |
| S15 | `views/film.js:137`, `views/investigate.js:177` | Chip "Not assessed" with class `chip-label` | Text is right. Styled as one of the seven label chips, so it reads as an eighth label. | Style it as a plain status chip, not `chip-label`. (08) |
| S16 | `views/film.js:137` + `components.js:32-39` (HEAD) | "Found by" followed by no chip when a neighbour has neither `lexical` nor `dense` | An empty "Found by" cell. **Fixed in the uncommitted working tree**: `howChips` now uses `util.js foundByLabels` ("combined ranking only") and a legend (`S.howLegend`) is shown. The legend wording is fine. Verify on commit. | Commit the working-tree change. |
| S17 | `views/read.js:47` | "A quote that cannot be found in the text is rejected by code." | Present tense for a pipeline not shipped. **Unverified** by me whether 04's code rejects it today. | **"… will be rejected by code."** or cite the check. |

Optional (no rule broken): the Scene tab could read "Scene (words only)"; `copy.js:87` tier "eligible for Story DNA"
could add "(not yet extracted)"; "Similar meaning" is acceptable now that the legend explains it.

## 4. Checks that passed

- **Banned words**: none in the reviewed files. "copying" appears only negated ("We never declare copying",
  home.js:160; "never a claim of copying", home.js:142). Fine.
- **Scores**: no percentage, confidence, gauge or bar. Rank is explained as order in `copy.js:44`, `:68`,
  `strings.js:38`. Counts like "6 of 11 elements are stated in both" (compare.js:118) are slot counts with the
  sentence "Matching inside a row is for you to judge"; acceptable.
- **Seven labels** (`copy.js:143-151`): Strong narrative similarity, Possible creative influence, Structural
  similarity, Shared cinematic trope, Scene resemblance, Superficial resemblance, Insufficient evidence. Exactly the
  AGENTS.md set. No label is issued anywhere; "Not assessed" with `labelWhy` ("That is not a finding that the films
  are different") is correct.
- **Influence**: "Possible creative influence" is defined as needing a documented external link, "never from text
  alone" (`copy.js:145`, `read.js:55`). Footer: "Similar synopses do not show that one film influenced another."
  No string implies influence or copying.
- **Differences**: every two-film comparison has "Where they differ", which states honestly that story differences
  are not available and lists facts (Same / Differs / Cannot be compared). Missing data is never a difference
  (`copy.js:102`, `compare.js:131`, `:152`). This meets the principle for a test build; the principles block (M4)
  must not promise more.
- **Scene**: mode limit, investigate note, compare row and limits list all say scene-level verification cannot be
  performed and a match means the synopsis mentions similar things. No scene text is invented.
- **Story DNA**: pilot chip "Experimental, unvalidated"; `dnaPilotNote` states the QC failure with the right numbers
  (premise 0/10, 9 of 78 unsupported; matches `PROJECT_STATUS.md`); review verdicts are labelled "pilot, read by its
  author"; elements carry "Model's reading, not a quote"; relationship types carry "(model's label)". Home and
  Methodology say "Story DNA is not published yet". Correct, subject to M7.
- **Casebook facts**: all five `fact` sentences match live Wikidata (§6), including direction and the shared
  Red Harvest source for Yojimbo / Fistful.

## 5. Owner decision

The tagline "Investigating the DNA of every story." is recorded in `PRODUCT.md` (Purpose). The objection is not the
style but the two claims: Story DNA is not available, and coverage is a sample (test) or a filtered pool (public).
Options: (a) factual H1 now, tagline back when Story DNA ships and with "every" removed (e.g. "Investigating the DNA
of a story."); (b) keep the H1 with the status line from M1 directly beneath it. 06 recommends (a). Either way,
"every" should not appear in a headline about coverage.

## 6. Evidence

Banned-word and score scan (Measured):
```
grep -n -i -E "plagiar|copied|stolen|ripped off|lifted from|knock-?off|theft|infring|proven inspiration|confirmed inspiration|inspired by|copying|percent|%|confidence|probab|score" \
  web/index.html web/ui/copy.js web/ui/casebook.js web/ui/components.js web/ui/dna.js web/ui/views/*.js
```
Hits: only negated "copying" (home.js:142, :160), "not a (similarity) percentage" (copy.js:44, :68), "Never a
percentage" (home.js:142), "No scores" (home.js:167), "never come with percentages" (read.js:55), and code
(`%` modulo, `res.scored`).

No query-term reduction (Measured):
```
grep -rn -i -E "rare|[^0-9]30[^0-9]" web/ui web/js | grep -v -E "\.css|test/"
```
Only copy strings mention "30 rarest"; the one code `30` is `sharedTerms(xa, xb, 30)` in compare.js:58 (lining
cap, not search). `queryTerms` = `[...new Set(tokenize(query))].sort()` (bm25.js:9). `keywordSearch(q, onHead)`
takes no mode (data.js:110).

Wikidata re-check, live, 2026-12-22 (Measured; `wbgetentities`, claims P144 / P4969 / P57):
```
Q76479 A Fistful of Dollars  P144 [Q20475 Yojimbo, Q1935469 Red Harvest]
Q20475 Yojimbo               P144 [Q1935469]  P4969 [Q76479, ...]
Q172975 The Departed         P144 [Q714057]
Q714057 Infernal Affairs     P4969 [Q172975, ...]
Q531340 Ghajini (hi)         P144 [Q2737320]  P57 [Q1282992]
Q2737320 Ghajini (ta)        P57 [Q1282992]
Q15401703 Drishyam           P4969 [Q18129183 Papanasam, Q79325356]  P57 [Q14566057]
Q18129183 Papanasam          P57 [Q14566057]
Q3764588 Bhool Bhulaiyaa     P144 [Q3530081]
Q3530081 Manichitrathazhu    (no P144 / P4969)
```
No property for licence or "official" status was queried because none of P144 / P4969 carries it.

Sidecar reachability (Measured by reading): `data.js:151` `fetch(new URL("ui-preview/sidecar.json", document.baseURI))`;
`assemble.sh:41` include list has `*.json`; exclusions are test dirs, dotfiles, `*.mjs`, docs only;
`check_site.py` grep for `preview|sidecar|dna` finds nothing. The pilot DNA films (`data/p1/story_dna_sample/dna/`)
are exactly the 10 casebook films, so every casebook comparison would show pilot DNA if the sidecar shipped.

## 7. Not checked

- Rendered pages in a browser (wording read from source; dynamic strings reconstructed from code).
- CSS colour neutrality of label chips beyond noting `chip-label` uses ivory on desk-2 (neutral).
- `web/js/app.js` (old UI): not loaded by `web/index.html`, so its strings in `strings.js` are not visitor-facing
  except `howLexical/howDense/howFusedOnly/howReverse/howLegend*` (used by the working-tree `components.js`).
  One old string would be wrong if revived: `strings.js:68` "No synopsis in the catalogue" (should be "in this build").
- Whether 04's pipeline rejects unfound quotes in code today (S17).
