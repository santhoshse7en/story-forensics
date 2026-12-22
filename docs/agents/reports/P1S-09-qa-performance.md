# P1S-09 qa-performance: proof-slice browser acceptance run

Owner: 09. Date: 2026-12-22. Branch: `p1-proof-slice` (worktree `competent-bun-7261fe`). Nothing was committed,
pushed, installed or downloaded. Nothing was written under `cinematic-universe/`.

## Objective

Run 08's proposed acceptance tests (frontend.md §3.2) and the relevant §2.6 and §2.8 criteria on the proof slice.
Run them locally, in headless Chrome, and record Measured numbers. I re-checked the reports' claims and did not take
them on trust.

## Files inspected

- Role and status: `.agents/roles/09-qa-performance.md`, `AGENTS.md`, `PROJECT_STATUS.md`.
- Specs: `docs/qa/P1_ACCEPTANCE_CRITERIA.md` §2.6, §2.8, §3; `docs/architecture/frontend.md` §3.2, §4;
  ADR 0003 C12.
- Reports: P1S-02, P1S-03 (golden part), P1S-07, P1S-08, P1S-10.
- Code (read only): `web/index.html`, `web/js/app.js`, `web/js/worker.js`, `web/js/engine/store.js`,
  `web/js/engine/tokenizer.js`, `web/js/strings.js`, `web/style.css` (focus rule).
- Config and data: `config/site.toml`, the build manifest,
  `experiments/retrieval/p1s/golden/bm25_proof_s5000.json`, `data/index/proof-s5000/neighbours.parquet`,
  `data/corpus/proof-s5000/corpus.parquet` (read only).

## Files written (all in 09-owned paths)

| File | What |
|---|---|
| `tests/e2e/cdp.mjs` | Minimal CDP client. Launches installed Chrome headless, opens isolated contexts, logs requests, console and exceptions for the page and auto-attached workers |
| `tests/e2e/p1s_acceptance.mjs` | Scenarios: `perf-none`, `perf-lan4g`, `perf-slow4g`, `warm`, `golden`, `golden-hash`, `neighbours`, `wording`, `a11y` |
| `tests/e2e/make_expected.py` | Expected values: cold films, warm pair, neighbour order of 20 seeded films (seed 20261222) |
| `tests/e2e/serve_backlog.py` | `http.server` with a configurable listen backlog, used for bug B1 |
| `tests/integration/scan_published.py` | Independent allow-list scan of an assembled site |
| `docs/qa/P1S_ACCEPTANCE_RESULTS.md` | Results, commands, results table, findings |
| this report | |

My own copy of the site is `data/_site_qa/`. It is gitignored by `/data/`. Raw JSON results are in my scratchpad and
are not in the repository.

## Results

Full numbers and commands are in `docs/qa/P1S_ACCEPTANCE_RESULTS.md`.

- **Scope.** Build `2026-12-15-972370d8-s5000-dirty`, with `web/` as it was at 18:31, before the posters.
  - Machine: Apple M4 Pro, 24 GiB. Chrome 159.0.8154.113 headless.
  - Server: `python3 -m http.server`.
- **Bytes.**
  - Landing: 49,807 B in 12 requests.
  - First film page: 153,253 B in 18 requests. Of that, data is 105,336 B, exactly 07's figure.
  - First 3-term query: 251,986 B in 27 requests. Of that, BM25 files are 99,338 B, exactly 07's figure. The rest is
    the cards and the snippet shards.
- **Time, cold (median, n = 20).**
  - Unthrottled: search box usable at 28 ms; Jaws neighbours rendered at 38 ms; first query 32-34 ms.
  - `lan4g` (10 Mbit/s, 80 ms, 4x CPU): 685 ms, 1,033 ms, 941-1,035 ms.
  - `slow4g`: 4,315 ms, 6,600 ms, 6,332-6,966 ms.
  - CPU throttling cannot be applied to the worker over CDP.
- **Warm.**
  - Same-shard film: 0 requests, 12 ms. Other shard: 2 requests, 2,354 B, 15 ms.
  - Repeated query: 1.1 ms in the DOM; worker 0.4 ms.
- **Correctness.**
  - Neighbours: 20 / 20 equal to the parquet.
  - Golden through the form: 3,194 / 3,200 on the default server, 2,000 / 2,000 with backlog 128, and 200 / 200 via
    the URL.
- **Wording and privacy.** 0 `%`, 0 banned words, attribution, snapshot date and noindex present, 0 third-party
  requests, 0 console entries.
- **Allow-list.** My scan found 0 findings, and the negative test caught 3 of 3 tampers. `check_site.py` fails only on
  the dirty build id, as expected.
- **Accessibility smoke.** The keyboard path passes and focus is visible. Two minor findings: the tabs ignore arrow
  keys, and the search view has no heading.

## Bugs and findings (repro in the results file)

- **B1.** Transient `ERR_CONNECTION_RESET` on term-shard fetches changes the BM25 top 5. The page labels it but does
  not retry. This reproduces 08's one-off failure. It is likely caused by the dev server's backlog of 5
  (Unverified).
  - Owner 08: add a retry.
  - Owners 10 / 08: change the documented local server.
- **F-1.** The first query costs 2.5x 07's per-query figure, because of the snippet fetches. Under throttling these
  dominate the wait (owner 08).
- **F-2.** The phone-proxy (`slow4g`) emulation misses §2.6 for neighbours (2.29 s against 2.0 s) and for the cold
  query (6.3-7.0 s against 4 s).
- **A-1, A-2, N-1.** See the results file.

## Completed

- Measured items 1-7 of the brief on the pre-poster build and shell.
- Built a reproducible harness under `tests/e2e/` and an allow-list scanner under `tests/integration/`.

## Pending

- Rerun on the current `web/` (posters) and build `2026-12-15-fbdc9429-s5000-dirty`:
  - Change the search-result link selector to `li > div.with-thumb > div > a`.
  - Count `image.tmdb.org` as an allowed origin, per 00.
  - Note: the old §2.6 "0 third-party requests" target needs 00 to update the criterion. 10's allow-list (`p` key)
    should cover the new key.
- Title-search latency, the full F2 session, peak heap.
- axe or a contrast check, screen readers.
- After the test deploy: rerun the suite against Pages.

## Blocked

- Real phone and reference-laptop numbers: the owner has not named the devices (owner question 6).
- Firefox and WebKit runs: no Playwright, and installs are not approved.

## Not checked

- A real phone, a mid-range laptop, Firefox, Safari and the Pages host.
- Whether CDP reports worker network errors in the console.
- Colour contrast.
- The new build and shell.

## Dependencies

- 08: B1 retry, F-1 snippet loading, A-1, A-2.
- 10: local server guidance for B1; `web/test/` excluded from assembly.
- 00: update the §2.6 third-party criterion for the poster origin; name the reference devices.
