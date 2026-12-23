# P2B-09 qa-performance: independent re-measure

Date: 2026-12-23. Nothing committed. Full tables, method and commands: `docs/qa/P2B_50K_RESULTS.md`.

**Objective.** Re-measure the P2B site on desktop and emulated phone profiles, and check 08's numbers and explanations.

**Files inspected.** 08's P2B report, `P2A_50K_RESULTS.md`, `P1_ACCEPTANCE_CRITERIA.md` §2.6, `backend.md` §2.9, `web/ui/data.js`,
`web/js/engine/pages.js`, `infra/pages/serve.py`, `tests/e2e/`.

**Files modified.** `tests/e2e/cdp.mjs` (`SF_CHROME_ARGS`), `tests/e2e/p2b_film.mjs` (new), `docs/qa/P2B_50K_RESULTS.md` (new), this
report. The earlier uncommitted edit to `tests/e2e/p2a_50k.mjs` was inspected and left as it was.

**Findings (Measured, emulated)**
- Pass: landing (628 ms laptop, 4,220 ms phone), title search, laptop search, repeat queries.
- Fail: cold Jaws film page, 1,400 ms laptop (target 1,000) and 9,182 ms phone (target 2,000).
- Fail, marginal: phone search p95, pooled 4,018 ms (target 4,000). Six of seven passes miss. 08 had 3,983 ms from one pass.
- HTTP/2 locally cuts the phone film page to 7,328 ms, and to 6,477 ms with gzip. Still a fail.
- Regression against P2A: the ranked list of a new query in a used session is slower (phone median 840 to 1,280 ms).

**Tests performed.** Web tests 1227 passed, UI tests 14 pass, golden 10/10 in every pass, console empty, no wsrv.nl request.

**Outstanding issues and dependencies**
- 00: does the neighbour-list target start at navigation or at selection? In-app selection passes on the laptop (634 ms).
- 00: accept the phone search miss, or ask 07/08 for a small saving. Queries with 7-8 term shards set the p95.
- 08/07: request the neighbours shard in parallel with the films shard (saves up to about 1.2 s on the phone profile, Estimate).
- Some timings ran under high machine load and were not repeated: `lan4g` title search, `lan4g` search passes 2-3, and the
  HTTP/2 + gzip landing and search. The results file lists each one.

**Completed**
- Every flow in the brief on `none`, `lan4g` and `slow4g`; the HTTP/2 film-page check; test suites.

**Pending**
- `slow4g` search passes 8-9 and HTTP/2 search without gzip: cancelled by the owner, not measured.
- `compare` scenario, typed title search, phone viewport.

**Blocked**
- Posters (Zscaler), real devices (owner question 6), end-to-end timing on Pages (no deploy in scope).
