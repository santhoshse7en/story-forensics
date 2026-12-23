# P2B-06 evidence-verification: full UI wording review before deploy

Owner: 06. Date: 2026-12-23. Branch `main` (HEAD `61842f1` + uncommitted 08 poster-timeout change). Nothing
committed. Labels: **Measured** (command shown), **Sourced**, **Estimate**, **Unverified**.

## Objective

Owner request (2026-12-23): review every user-facing string in `web/` for unsupported claims before anything is
deployed, with focus on strings added since the P1S review (pool texts, empty synopsis, title search, lazy rows,
completeness table, poster privacy notice). Flag wording that would be wrong if the wsrv.nl fallback is disabled
(owner: wsrv.nl not to be used until its licensing is resolved). Re-check the P1S must-fix items.

## Files inspected

`.agents/roles/06-evidence-verification.md`, `AGENTS.md`, `PROJECT_STATUS.md` (P2A), my
`docs/research/evidence/P1S_UI_WORDING_REVIEW.md`, `docs/agents/reports/P2A-08-frontend-ux.md`; `web/index.html`,
`web/js/strings.js`, `web/ui/copy.js`, `web/ui/components.js`, `web/ui/casebook.js` (kinds), `web/ui/views/*.js`,
string lines of `web/ui/app.js`, `web/ui/data.js`; `web/js/engine/titles.js`, `store.js` (matching and shard paths);
`pipelines/corpus/p1/pool_flags.sql`; `docs/data/P2A_CORPUS_S50000.md`; `docs/agents/reports/P2A-03-*.md`;
`docs/architecture/deployment.md` §9a; `infra/pages/assemble.sh`, `check_site.py`, `test_check_site.py` (M7 only).

## Findings

Deliverable: `docs/research/evidence/P2B_UI_WORDING_REVIEW.md` (file:line, current text, replacement, reason).

- No banned word; "copying" only negated; influence only in negations and the label definition; no percentage,
  score or confidence (Measured, review §5).
- **3 must-fix:**
  - **M1** Poster privacy notice (`index.html:46`, `copy.js:164`, `strings.js:77`, `read.js:40`) names wsrv.nl, false
    once the fallback is disabled; also omits that TMDB receives the poster addresses (shows which films a visitor
    viewed, per `deployment.md` §9a) and the User-Agent; About text says "fails" though the switch now also fires on a
    4 s timeout; GitHub as host is not named. Related non-wording work: remove the fallback code and `https://wsrv.nl`
    from CSP `index.html:7` and 10's allow-list.
  - **M2** "Every synopsis ... was indexed two ways" (`read.js:45`) and "over every synopsis" (`home.js:139`): on
    schema 2 only the 11,485 pool films have meaning-search lists; BM25 covers 40,478 of 50,000.
  - **M3** About (`read.js:28`) promises "the differences" and says synopses "tell similar stories".
- **9 should-fix** (S1-S9): privacy precision (shard/leaf fetches, URL hash in history), outside-pool note vs keyword
  results, pool rule completeness, schema-2 counts in limits, "no synopsis" absence claims wider than the index,
  title "no match" wider than a prefix search, tier "comparable", "credited remake" in the label definition,
  keyword coverage of non-English synopses. 2 optional notes.
- New pool, empty-synopsis, title-length, partial-title, lazy-row and completeness strings are otherwise accurate.
- P1S: all 7 must-fix and S1-S17 still fixed (one residue of S13 in the label text, now S8).

## Evidence (commands and output)

- Banned/risky-word greps over the scope files: see review §5 (no banned hits).
- `grep -rhoE "\bS\.[a-zA-Z]+" web/ui web/js` -> only `S.how*` strings are rendered.
- `cd web && node test/run.mjs` -> 1062 passed, 0 failed. `node --test ui/test/ui.test.mjs` -> 14 pass.
- `python3 -m unittest discover -s infra/pages -p "test_check_site*.py"` -> 45 tests OK (M7 gate incl.
  `PreviewSidecarTest`).
- Pool rule from `pool_flags.sql` lines 46-66; BM25 coverage from P2A-03 lines 26, 65-68; title matching from
  `titles.js:16-27,72-85`.

## Files modified

- `docs/research/evidence/P2B_UI_WORDING_REVIEW.md` (new)
- `docs/agents/reports/P2B-06-evidence-verification.md` (new)

No file in `web/` edited.

## Tests performed / Results

Read-only review; ran existing suites (above) to confirm the reviewed tree is the tested one. No browser rendering.

## Outstanding issues

- 08 applies M1-M3 (and S1-S9 as 00 decides); 08's footer-notice test in `web/test/run.mjs` will need the new text.
- 06 re-reviews the changed strings before deploy.
- Story DNA strings (`dna.js`, pilot notes) not re-reviewed: they only render with the blocked dev sidecar.
- Unverified: browser rendering; live `pages-test` wording (synthetic data).

## Completed / Pending / Blocked

- **Completed:** full wording review, P1S re-check, review document, this report.
- **Pending:** 08 fixes; 06 re-review; owner decision on wsrv.nl (M1 text assumes it is disabled).
- **Blocked:** none.

## Dependencies

08 (owns `web/`), 10 (CSP allow-list and checker if wsrv.nl is removed), 00 (routing, owner wsrv.nl decision).

## Re-review (2026-12-23)

Objective: check 08's application of M1-M3 and S1-S9 (`P2A-08` "P2B poster proxy flag"), judge 08's S6 deviation,
and confirm no visible text mentions wsrv.nl or a slow-load switch. Details: `P2B_UI_WORDING_REVIEW.md` §6.

- Results: M1, M2, M3 pass; S1-S9 pass. S6 deviation accepted: the 22-article multilingual list
  (`src/storyforensics/export/titles.py:32`, same in the s50000 titles manifest) makes 08's "such as 'The', 'A', 'Le'
  or 'Der'" more accurate than my English-only text.
- wsrv.nl: only in `web/js/poster-proxy.js` (comment and disabled constant); CSP `img-src 'self'
  https://image.tmdb.org`. No visible slow-load or switch text (Measured by grep, commands in §6).
- New: N1 `web/ui/views/investigate.js:56` hidden text " (in no synopsis)" -> " (in no indexed synopsis)" (should
  fix). N2 `node web/test/run.mjs` fails on the new build `2026-12-15-9d570d72-s50000-dirty` ("manifest has no kind
  cards"), unrelated to wording; UI tests 14 pass.
- Files modified: `docs/research/evidence/P2B_UI_WORDING_REVIEW.md` (§6), this report. No `web/` edits, no commits.

Completed: re-review. Pending: 08 N1; 00/07/08 N2; 10 aligns `deployment.md`, `licensing.md`, `config/site.toml`
with the disabled proxy. Blocked: none.

## Addendum: 08's P2B reader strings (2026-12-23)

Objective: review the four new strings, N1, the earlier "Outside the analysed pool" chip, and any unlisted change.
Details: `P2B_UI_WORDING_REVIEW.md` §7. Files inspected: `web/ui/copy.js`, `data.js`, `components.js`, `views/*.js`
(diffs, and `explore.js` in full), `web/js/engine/{store,search,pages,titles,bm25}.js`, `P2B-08-frontend-ux.md`.

- **Pass:** `labelRowsNote`, both `exploreCountLoaded` variants, N1 text, outside-pool chip. **Must-fix: none.**
- **Should-fix:** U1 `exploreLedePages` (and `exploreLedePool`): 104 of 50,000 films cannot be found by title because
  their titles are too short. U2 words whose shard failed to load are struck as "in no indexed synopsis". U3 neighbour
  rows whose labels failed to load say "Year not recorded" and "Language not recorded".
- Behaviour note for 08: "Show more films" can overwrite title results if a title is typed while a page loads.
- Evidence (Measured): read-only Python count over build 1ab339b2, output in §7.4. Tests: none run (09 was timing).
- Files modified: `docs/research/evidence/P2B_UI_WORDING_REVIEW.md` (§7), this report.

Completed: review. Pending: 08 applies U1-U3, then a short 06 re-check. Blocked: none. Unverified: browser rendering
and the U2/U3 failure states (read from code only).

## Addendum 2: re-check of U1-U3 and the Explore race (2026-12-23)

Details: `P2B_UI_WORDING_REVIEW.md` §8. Inspected: 08's addendum, `copy.js`, `views/{investigate,film,compare,explore}.js`,
`components.js`, `engine/{search,store,pages}.js`.

- **Pass:** U1, U2, U3, the Explore race, and the reused strings. A genuinely missing year still says so.
- **Must-fix: none. Nothing blocks the P2B commit.**
- **Open for 08:** R1 (should-fix before deploy) words typed during a running search are struck as absent although
  never searched; R2 (minor) "1 words" plural; R3 (optional) "Untitled" on a card still loading.
- Tests: none run by 06; 08 reports web 1236 and UI 21 passed. Files modified: §8 of the review and this report.

Completed: re-check. Pending: R1-R3 (08). Blocked: none. Unverified: browser rendering; R1 not reproduced.

## Addendum 3: re-check of R1, R2 and the early neighbours request (2026-12-23)

Details: `P2B_UI_WORDING_REVIEW.md` §9. Inspected: `git diff 29f7fe5 -- web`, `views/investigate.js`,
`ui/test/views.mjs`, `engine/{pages,store,net}.js`, `ui/data.js`, 08's addendum 2.

- **Pass:** R1, R2. No failure or cancellation of the early neighbours request leads to a false statement (from code).
- **Must-fix: none. Nothing blocks a commit.**
- **New:** R4 (minor should-fix): a word typed during a search is plain but sits under "What the engine read"; add a
  "Not in this search" line. R3 stays open and optional.
- Tests: none run by 06. Files modified: §9 of the review and this report.

Completed: re-check. Pending: R4 (08), R3 optional. Blocked: none. Unverified: browser rendering.
