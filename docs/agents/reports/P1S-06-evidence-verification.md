# P1S-06 evidence-verification: UI wording review

Date 2026-12-22. Branch `p1-proof-slice`, HEAD `c74eb25`. Full review: `docs/research/evidence/P1S_UI_WORDING_REVIEW.md`.

## Objective
Independent review of every visitor-facing string in the new UI against the product principles: labels, no
influence or copying claims, semantic similarity is not evidence of influence, differences stated, no invented scene
text, no scores, Story DNA marked as not published.

## Files inspected
`web/index.html`, `web/ui/copy.js`, `web/ui/casebook.js`, `web/ui/components.js`, `web/ui/dna.js`,
`web/ui/views/{home,investigate,film,compare,explore,read}.js`, `web/js/strings.js`, `web/js/util.js`
(`foundByLabels`), `web/js/engine/{bm25,store,search}.js` (to check the "30 rarest words" claim), `web/ui/data.js`
(sidecar, keywordSearch), `web/tools/ui_preview_sidecar.py`, `infra/pages/assemble.sh`, `infra/pages/check_site.py`,
`PRODUCT.md`, `docs/research/cinema/P1_EVAL_PAIRS.md`, `docs/research/evidence/P1_EVIDENCE_SCHEMA.md`.

## Findings
Must fix (blocking), detail and replacements in the review §2:
- M1 Hero H1 / tagline "Investigating the DNA of every story." claims Story DNA (not published) and full coverage
  (5,000-film test; even the full build is a filtered pool). Owner decision on the tagline (`PRODUCT.md`).
- M2 Casebook "Official remake" x3: Wikidata P144 / P4969 do not record official status. Use "Remake (Wikidata)".
- M3 "30 rarest words" reduction is described in four places; the engine does not do it, and all three modes run
  the same search.
- M4 Principles block promises differences and trope marking this build does not have.
- M5 Casebook lede promises "what the two synopses support, what they do not" (Story DNA comparison, not shipped).
- M6 "None recorded" for unchecked pairs reads as a negative finding; should be "Not checked".
- M7 Nothing prevents `ui-preview/sidecar.json` (failed pilot Story DNA, quotes past the 600-char cap) from being
  deployed; `copy.js:77` promises it will not be. 06 blocks release of those claims until a guard exists.

Should fix: 17 items (S1-S17) in the review §3: relation card not marked as a non-text fact; "same director"
consistency; capped shared-word counts read as totals; "at premise level"; "connected"; "Both state this";
"distinctive" used for BM25 rarity; hero and workspace ledes overclaim; Structural similarity limit missing;
"credited remakes"; hard-coded 5,000; "Not assessed" styled as a label; empty "Found by" (fixed in the
uncommitted working tree); present-tense quote-rejection claim.

Passed: no banned words; no percentages or confidence; seven labels exactly as AGENTS.md; no label issued;
influence never implied; scene limits stated everywhere; pilot Story DNA always marked experimental with correct
QC numbers; all five casebook fact sentences match live Wikidata.

## Evidence (commands and output)
In the review §6: banned-word and score grep (Measured), grep showing no query-term cap in `web/ui` / `web/js`
(Measured), live Wikidata `wbgetentities` for the 10 casebook QIDs (Measured, 2026-12-22), and the assemble /
check_site reading for the sidecar.

## Files modified
- `docs/research/evidence/P1S_UI_WORDING_REVIEW.md` (new)
- `docs/agents/reports/P1S-06-evidence-verification.md` (new)
No edits to `web/`, no commits.

## Tests performed
Static review and the greps above. No browser rendering.

## Outstanding issues and dependencies
- 08 / UI session: M1 (after owner decision), M2-M6, S1-S17 in `web/ui/`.
- Owner: tagline decision (review §5).
- 10 (with 07): M7 guard in `assemble.sh` and `check_site.py`, plus a test.
- 04: confirm whether unfound quotes are rejected in code today (S17).
- 06 re-reviews the changed strings before the test deploy.

## Completed / Pending / Blocked
- Completed: wording review of the listed files; live Wikidata re-check of the casebook.
- Pending: re-review after fixes; browser pass of rendered strings.
- Blocked: none for 06. Release of the pilot Story DNA is blocked by 06 until M7 is fixed and a validated prompt
  passes review.
