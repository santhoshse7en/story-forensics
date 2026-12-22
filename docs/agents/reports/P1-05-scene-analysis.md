# P1 report: 05 scene-analysis

Date: 2026-12-22. Phase P1, wave 2.

**Objective.** Define what scene comparison can and cannot do with our data, the scene representation, the minimum
text, the UI data-gap messages, the no-invention rule, and what runs on a static site with or without a model.

**Files inspected.** `AGENTS.md`, `PROJECT_STATUS.md`, `.agents/roles/05-scene-analysis.md`,
`docs/decisions/0002-static-site-and-p1-scope.md`, `docs/data/P0_DATASET_AUDIT.md` (§5-6),
`docs/architecture/narrative.md`, `docs/architecture/licensing.md` (Wikipedia rows), `docs/architecture/deployment.md`
§9, `docs/research/evidence/P0_EVIDENCE_FRAMEWORK.md` (label table), `docs/research/cinema/P0_RESEARCH_SPEC.md`
(scene row), `docs/research/retrieval/P1_SEARCH_ARCHITECTURE.md` (browser model sizes, BM25).

**Findings.**
- TMDB overviews are capped at 1,000 chars (**Measured**, below). No catalogue film has scene-level text.
- Wikipedia plot sections are summaries: usable only as ordered "plot events", which feed structural similarity,
  never scene resemblance. licensing.md says full plot text is not published, so user-text-vs-catalogue scene
  comparison is impossible in the browser.
- Scene resemblance is possible only for user-supplied text on both sides, labelled unverified.
- Without a model: segmentation, span checks and English lexical event matching (needs a verb lexicon, unbuilt).
  With the opt-in embedder: paraphrase-robust unit similarity only. Narrative function needs the offline LLM.

**Evidence.**
`sqlite3 -readonly ../cinematic-universe/data/tmdb/cinematic.sqlite "select count(*), sum(length(overview)>=600),
sum(length(overview)>=1000), max(length(overview)) from movies where overview is not null;"` → `1088976|87502|133|1000`.

**Files modified.** `docs/architecture/scene.md` (new), this report (new). Nothing committed.

**Tests performed.** None (design only, no code).

**Outstanding issues / dependencies.** 06 sign-off on label mapping; owner/10 on Wikipedia excerpts and derived
features; 08 for browser implementation and M1-M8 copy; 03 for IDF vocabulary; 09 for a user-text test set. The 500-char
/ 3-unit minimum is an Estimate.

## Completed / Pending / Blocked
- **Completed:** `docs/architecture/scene.md`; one measured fact (TMDB 1,000-char cap).
- **Pending:** verb/event lexicon and its size; lexical matcher accuracy; threshold calibration; 06 agreement.
- **Blocked:** Wikipedia plot events, pending the owner's licensing decision.
