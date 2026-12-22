# P1 report: 06 evidence-verification

Date: 2026-12-22. Phase P1, wave 2. Deliverable: `docs/research/evidence/P1_EVIDENCE_SCHEMA.md`. Nothing committed.

## Objective
1. Evidence schema for static (precomputed or browser-computed) comparison reports. 2. Blind re-check of 04's
Story DNA v1 sample. 3. Review of 01's three influence cases.

## Files inspected
`AGENTS.md`, `PROJECT_STATUS.md`, `.agents/roles/06-evidence-verification.md`, ADR 0002,
`docs/research/evidence/P0_EVIDENCE_FRAMEWORK.md`, `docs/architecture/narrative.md`,
`data/p1/story_dna_sample/{raw,dna}/*.json` then `review.json` (after verdicts were fixed),
`docs/research/cinema/P1_EVAL_PAIRS.md` §3-4, `docs/research/retrieval/P1_MODEL_EVALUATION.md` §3,
`docs/architecture/licensing.md` (publishable fields). `cinematic.sqlite` read-only.

## Findings
- Schema v0.2: four display layers (quotes, documented relations, model readings, statistics); span object with
  code-point and UTF-16 offsets, full-text MD5 and 600-char excerpt MD5; ordered label rules L0-L7; browser mode
  limited to insufficient evidence / shared trope / superficial; required differences section; trope rules T1-T5.
- Story DNA v1 blind check (**Measured**, n = 78 elements, 10 films): 06 S 49 / P 22 / U 7; 04 S 54 / P 15 / U 9.
  Exact agreement 69/78 (88.5%), kappa 0.77; unsupported-or-not 76/78. Same 4 U among 70 kept elements. 70/70 stored
  spans verify; 10/10 text MD5s match. Caveat: `narrative.md` named the 4 kept U before my review, so that part is
  not fully blind.
- Influence: I3 → possible creative influence (premise level, both statements shown); I2 → provisional, needs
  concept-level conjunction df; I1 → insufficient evidence (Nayakan overview 136 chars). 01's "structural
  similarity from text" is not allowed by the rules.
- 34,453 of 287,278 pool films (12.0%) have overviews over 600 chars, so some spans cannot be quoted publicly.

## Evidence
Commands and outputs: schema doc §7.1 and §9. Scripts (`enum.py`, `cmp.py`, `spans.py`) ran from the session
scratchpad, not committed.

## Files modified
Created `docs/research/evidence/P1_EVIDENCE_SCHEMA.md` and this report.

## Tests performed
Span re-verification (70/70), text MD5 re-computation (10/10), agreement computation. No product code, so no unit
tests.

## Outstanding issues and dependencies
See schema doc §12: 04 (v2 entailment pass, casefold flag), 01 (expected labels for I1-I3), 02 (excerpt MD5),
07/08 (implement schema), 09 (thresholds, lint), 10/owner (Wikipedia citation format gates the influence label).

## Completed / Pending / Blocked
- **Completed:** schema v0.2; blind review of Story DNA v1 with agreement; influence-case review.
- **Pending:** `tropes.yaml` (needs 04's concept ids); I2 final label (needs concept df); v2 blind review.
- **Blocked:** publishing influence labels until the owner decides the Wikipedia citation format.
