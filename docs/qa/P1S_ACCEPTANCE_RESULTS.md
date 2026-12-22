# P1 proof slice: browser acceptance results

Owner: 09 qa-performance. Date: 2026-12-22. Status: proof-slice run done. Not a P6 gate run.
Labels as in `AGENTS.md`. Every number below is **Measured** unless it says otherwise.

## What was tested

- **Build:** `data/site/2026-12-15-972370d8-s5000-dirty/` (07). 5,000 films.
- **Web shell:** `web/` as copied by `assemble.sh` at 18:31 on 2026-12-22, **before** the poster change. 08 changed
  `web/` during the run, so these results do not cover the current `web/` or the new build
  `2026-12-15-fbdc9429-s5000-dirty`. SHA-256 (first 16 hex) of the tested shell: `index.html` 6a99c0f0556a4331,
  `js/app.js` 4f050fc7bd65442e, `js/worker.js` 73be051c7e4b230b, `js/engine/store.js` 4b4125606594fcae,
  `js/strings.js` e34597ce40be7caf.
- **Site:** `bash infra/pages/assemble.sh web data/site/2026-12-15-972370d8-s5000-dirty data/_site_qa --noindex`.
  5,134 files, 4,247,457 bytes.
- **Server:** `python3 -m http.server 8741 --bind 127.0.0.1 --directory data/_site_qa`. Python 3.14.3. It sends no
  compression, speaks HTTP/1.0 and listens with a backlog of 5.
- **Machine:** Apple M4 Pro, 14 cores, 24 GiB (`sysctl -n machdep.cpu.brand_string hw.memsize hw.ncpu`), macOS 27.0.
  This is a high-end machine, not the §2.6 reference laptop.
- **Browser:** Google Chrome 159.0.8154.113, headless, driven over CDP. Node v24.13.1, no packages.
- **Cold:** each run uses a new browser context, so the HTTP cache is empty.
- **Throttle profiles.** These are emulations on the M4, not phone measurements.
  - `lan4g`: 09's §2.6 network profile (10 Mbit/s down, 2 Mbit/s up, 80 ms latency) plus 4x CPU.
  - `slow4g`: 562.5 ms latency, 1.44 Mbit/s down, 0.675 Mbit/s up, plus 4x CPU. These are DevTools' old "Fast 3G"
    numbers, written from memory (Unverified).
  - **CPU throttling did not reach the worker.** CDP answered "Operation is only supported for pages, not workers".
    All fetching, decoding and BM25 scoring run in the worker, so the throttled times understate CPU cost.

### Commands (from the worktree root)

```sh
SP=<scratch dir>
PYTHONDONTWRITEBYTECODE=1 ../../../../cinematic-universe/.venv-embed/bin/python tests/e2e/make_expected.py $SP/expected.json
G=experiments/retrieval/p1s/golden/bm25_proof_s5000.json
for s in perf-none perf-lan4g perf-slow4g warm golden golden-hash neighbours wording a11y; do
  node tests/e2e/p1s_acceptance.mjs $s http://127.0.0.1:8741/ $SP/expected.json $G $SP/run/$s.json 20
done
node tests/e2e/p1s_acceptance.mjs golden http://127.0.0.1:8741/ $SP/expected.json $G $SP/run/g100.json 100   # repeat runs
python3 tests/e2e/serve_backlog.py 8741 data/_site_qa 128        # backlog test server (see bug B1)
PYTHONDONTWRITEBYTECODE=1 python3 tests/integration/scan_published.py data/_site_qa config/site.toml
PYTHONDONTWRITEBYTECODE=1 python3 infra/pages/check_site.py data/_site_qa --config config/site.toml --mode test
```

- The `make_expected.py` seed is 20261222.
- Cold films: 578 Jaws, 238 The Godfather, 77 Memento, 20453 3 Idiots (hi), 432139 Vikram Vedha (ta).
- Warm pair: 70210 is in the same shard as 578 (id mod 512 = 66). 238 is in a different shard.
- 3-term query: "shark beach town".
- 10-term query: "a lonely detective investigates the murder of a wealthy widow in a remote mountain village in
  winter". The tokenizer reduces it to 10 terms.

Times are in ms. They are given as median / p95 / max, with n = 20 unless stated. Bytes are the summed
`Content-Length` of the responses (payload). Header bytes are left out.

## 1. Bytes and requests, cold

| Case | Requests | Payload bytes | Compare |
|---|---|---|---|
| (a) Landing, at "search box usable" and at network idle | 12 | 49,807 (shell 47,917 + manifest 1,890) | ≤ 5 MB (ADR 0003 C12); ≤ 1.5 MB (09 §2.6); ≤ 300 KB (08 F1) |
| (b) First film page, Jaws 578 | 18 | 153,253 total, of which data 105,336 | Data matches 07's 105,336 B exactly |
| (b) 238 The Godfather / 77 Memento | 18 / 18 | 150,848 / 154,464 (data 102,931 / 106,547) | |
| (b) 20453 3 Idiots (hi) / 432139 Vikram Vedha (ta) | 18 / 18 | 153,882 / 154,366 (data 105,965 / 106,449) | |
| (c) First BM25 query after landing, 3 terms | 27 (5 BM25 files) | 251,986 (BM25 files 99,338) | BM25 files match 07's 99,338 B. The whole query costs 2.5x more (finding F-1) |
| (c) First BM25 query after landing, 10 terms | 34 (12 BM25 files) | 247,833 (BM25 files 101,537) | |

The byte counts were identical in all runs and under all three profiles.

## 2. Time to result, cold

Times are from navigation start (`performance.now()`, page time origin) unless the row says otherwise.
"Ready" means the `sf:manifest-loaded` mark plus an enabled search box.

| Measure | Unthrottled | `lan4g` (emulated) | `slow4g` (emulated) |
|---|---|---|---|
| Landing: search box usable | 28.1 / 30.1 / 35.0 | 684.5 / 688.9 / 689.8 | 4,314.8 / 4,315.7 / 4,321.6 |
| Landing: first contentful paint (median) | 26 | 224 | 1,216 |
| Jaws: manifest loaded, then cards loaded (medians) | see note | 683.8, 839.0 | 4,306.1, 5,317.9 |
| Jaws: neighbour list rendered, from navigation | 38.3 / 42.1 / 43.8 | 1,032.5 / 1,039.7 / 1,040.6 | 6,600.4 / 6,616.8 / 6,617.2 |
| Jaws: film request to neighbour list (`sf:first-neighbours`) | 8.7 / 11.6 / 12.3 | 345.0 / 348.9 / 349.5 | 2,289.8 / 2,297.5 / 2,297.7 |
| Other 4 films, film request to neighbours (n = 10 each; range of medians) | 8.4-8.8 | 343.0-347.7 | 2,282.1-2,298.5 |
| First 3-term query: submit to results in the DOM | 31.7 / 35.0 / 35.4 | 941.0 / 945.9 / 956.2 | 6,332.4 / 6,348.7 / 6,349.5 |
| First 3-term query: worker time (fetch, decode and score) | 10.6 / 12.9 / 13.3 | 336.5 / 340.1 / 340.7 | 2,280.2 / 2,285.7 / 2,286.4 |
| First 10-term query: submit to results in the DOM | 34.1 / 37.8 / 38.5 | 1,035.3 / 1,042.4 / 1,043.0 | 6,965.6 / 6,987.1 / 6,990.4 |
| First 10-term query: worker time | 14.8 / 16.9 / 17.9 | 424.1 / 427.0 / 427.2 | 2,862.0 / 2,868.5 / 2,868.5 |

Note: unthrottled, Jaws loaded the manifest at about 27 ms and the cards at about 36 ms (medians). That is all
localhost time.

Notes on the timings:
- `worker_score_ms` is fetch, decode and score together, not scoring alone.
- After scoring, about 600 ms (`lan4g`) or about 4 s (`slow4g`) more goes to fetching the cards and up to 20 films
  shards, for the snippets.
- "Submit to next frame" adds about 3-17 ms to the DOM figure (one frame).

## 3. Warm (same page, in-memory LRU; unthrottled; n = 20)

| Case | Requests | Payload | Time to 50 rows (median / p95 / max) |
|---|---|---|---|
| Second film, same shard (578 → 70210) | 0 | 0 | 12.3 / 21.6 / 22.4 (includes one frame) |
| Second film, different shard (→ 238) | 2 | 2,354 | 14.7 / 17.6 / 28.8 |
| Back to the first film | 0 | 0 | 15.4 / 17.9 / 18.6 |
| Page reload (HTTP cache warm, LRU empty), film 238 | 18 in total, 3 over the network | 8,087 | neighbours rendered at 21.0 / 29.2 / 29.5 from navigation |
| BM25, second query with new words: DOM / worker | - | - | 12.3 / 14.4 / 14.9; worker 4.1 / 4.6 / 4.8 |
| BM25, repeated query, all files in memory (n = 40): DOM / worker | 0 | 0 | 1.1 / 1.4 / 2.3; worker 0.4 / 0.5 / 0.6 |

About the reload: `http.server` sends `Last-Modified` but no `Cache-Control`, so Chrome revalidates some files. Pages
sends `max-age=600` (Unverified here), so reload behaviour on Pages may differ. I did not itemise the 3 network
requests.

## 4. Correctness in the browser

| Check | Result |
|---|---|
| 03's 10 golden queries, top-5 ids through the form (one new context per rep, cache disabled), default server | 3,200 queries in 320 reps: **6 failures** (1/200, 1/1000, 4/1000, 0/1000). Each failure showed "N of M words could not be searched (network)" and a different top 5 |
| The same 10 queries as `#/search?q=` URLs, one new context per query | 200 / 200 pass |
| The same queries through the form with a backlog-128 server (`tests/e2e/serve_backlog.py`) | 2,000 / 2,000 pass |
| Throttled first queries (`perf-*`, 120 queries) | 1 failure (`slow4g`, 10-term query, run 17): 5 of 10 term shards failed |
| Neighbours of 20 seeded random films vs `data/index/proof-s5000/neighbours.parquet` (rank order, all 50 ids) | 20 / 20 identical; ranks 1-50 in order |
| Film page loads (240) and warm navigations (80) | 0 failed requests |

## 5. Wording, honest states, attribution, privacy

These checks covered 8 pages: landing, film 578, film 20453, film 1 (not in the build), golden query 1, the Hindi
query, a stopwords-only query and a nonsense query.

| Check | Result |
|---|---|
| `%` in UI text, or in data text on these pages | 0 |
| Banned words in UI text (plagiar*, copied, copying, stolen, ripped off, lifted from, knock-off, theft, infring*, inspired, inspiration) | 0. Data text on these pages also had 0 |
| TMDB attribution sentence in the footer | 8 / 8 |
| Snapshot date 2026-12-15 in the footer | 8 / 8 |
| Overview source line ("Source: TMDB overview, snapshot 2026-12-15") on pages that quote overviews | 4 / 4 |
| Honest-state messages | Not-in-build, non-English, no-searchable-words and zero-results each show their fixed text from `strings.js` |
| `<meta name="robots" content="noindex">` | 8 / 8. `robots.txt` is `User-agent: * / Disallow: /` |
| Third-party requests | 0 across every scenario. Every request went to 127.0.0.1:8741 |
| Console messages and exceptions (page and worker sessions) | 0 |

## 6. Allow-list (§2.8)

- **Independent scan** (`tests/integration/scan_published.py`, my own code): exit 0 over 5,134 files.
  - It parsed 519 JSON files and byte-scanned 4,602 binary files.
  - Film records use only `id t ot y l g rt d x m tr`. Cards use only `id t y l`.
  - No denied key is present. No `vote_count`, `imdb` or `tt\d{7,8}` appears anywhere.
  - "popularity" appears 7 times, all inside overview text, plus once as a BM25 vocabulary term. It is never a key.
  - Negative test on a scratch copy: adding `vote_count` to a films record, `imdb_rating` to cards and a `.sqlite`
    file gave 6 findings and exit 1.
- **10's `check_site.py --mode test`:** `"ok": false`, with 1 error: `build_id missing or dirty:
  '2026-12-15-972370d8-s5000-dirty'`. This is the expected result. 5,134 files, 4,247,457 bytes. The largest file is
  the audit file, 700,109 B.
- `web/test/run.mjs` (10.9 KB) is published with the site. It is harmless, but it is not needed.

## 7. Accessibility smoke (keyboard only, headless Chrome)

| Check | Result |
|---|---|
| Tab to the title box, type "jaws", Tab to the first result, Enter | Pass. Jaws opens and focus moves to its `h2` |
| Shift+Tab to the "Synopsis keyword search" tab, Enter, Tab to the textarea, type, Tab to Search, Enter | Pass. The Jaws result is first |
| Visible focus | Pass. Every focused control matches `:focus-visible` and has a 2px solid outline |
| `lang` | `en` |
| Heading order | Film page: h1 → h2 → h3, h3. **The search view has no heading of its own** (only the h1) |
| Form labels | The title box, textarea and buttons all have a label or text |
| ARIA tabs pattern | **ArrowRight on a tab does not move focus.** Both tabs are in the Tab order. This is a deviation from the WAI-ARIA tabs pattern (finding A-1) |

Not checked: colour contrast, screen readers, axe, zoom/reflow, the phone viewport.

## Results table

| Test | Target (source) | Result | Verdict | Label |
|---|---|---|---|---|
| Landing transfer | ≤ 5 MB (ADR 0003 C12) | 49,807 B, 12 requests | Pass | Measured |
| Landing transfer | ≤ 1.5 MB (09 §2.6) and ≤ 300 KB (08 F1) | 49,807 B | Pass | Measured |
| First film page data bytes | 07's 105,336 B | 105,336 B (153,253 B with the shell) | Matches | Measured |
| First 3-term query bytes | 07's 99,338 B | 99,338 B in BM25 files; 251,986 B and 27 requests for the whole query | Matches for BM25 files. The whole query is 2.5x | Measured |
| Usable search box, cold | Laptop ≤ 2.5 s, phone ≤ 5 s p50; p95 ≤ 2x p50 (§2.6) | 28 ms unthrottled; 685 ms `lan4g`; 4,315 ms `slow4g` | Pass (emulation; not the reference devices) | Measured, emulated |
| F3 time to interactive, Fast 4G | ≤ 2 s (08) | 685 ms `lan4g` | Pass (emulation) | Measured, emulated |
| Neighbour list, cold (one shard fetch) | Laptop ≤ 1.0 s, phone ≤ 2.0 s (§2.6) | Film request to list: 8.7 ms; 345 ms `lan4g`; **2,290 ms `slow4g`** | Laptop pass. Phone fail in `slow4g` emulation | Measured, emulated |
| F6 film page to neighbour list, Fast 4G | ≤ 1 s (08) | 345 ms from the film request; 1,033 ms from navigation (`lan4g`) | Pass from the film request; borderline from cold navigation | Measured, emulated |
| Free-text query, cold, p95 | Laptop ≤ 2.5 s, phone ≤ 4 s (§2.6) | 3-term p95: 35 ms; 946 ms `lan4g`; **6,349 ms `slow4g`**. 10-term: 38; 1,042; **6,987** | Laptop pass. Phone fail in `slow4g` emulation | Measured, emulated |
| F4 first BM25 results, Fast 4G | ≤ 1.5 s (08) | 941-1,035 ms (`lan4g`, 3 and 10 terms) | Pass (emulation) | Measured, emulated |
| Free-text query, warm, p95 | Laptop ≤ 0.3 s (§2.6) | 1.4 ms DOM, repeated query; 14.4 ms with new words | Pass | Measured |
| F5 warm BM25, desktop | p50 ≤ 100 ms, p95 ≤ 300 ms (08) | Worker 0.4 / 0.5 ms; DOM 1.1 / 1.4 ms | Pass | Measured |
| Warm second film, same shard / other shard | No target | 0 requests; 12 ms. 2 requests (2,354 B); 15 ms | Recorded | Measured |
| Title search time to first result | ≤ 1.0 s cold (§2.6) | Not timed | Not tested | - |
| F2 typical session, 5 films and 5 queries | ≤ 5 MB (08), ≤ 15 MB (§2.6) | Not run as a session | Not tested | Estimate: under 1 MB, from the rows above |
| Peak JS heap | Laptop ≤ 300 MB (§2.6) | Page plus worker heap after the flow, max 4.06 MB. This is not a peak | Pass, with caveat | Measured |
| Golden BM25 top 5 through the UI | 10/10 every time (03 golden) | 3,194 / 3,200 on the default server; 2,000 / 2,000 with backlog 128; 200 / 200 via URL | **Fail (bug B1)** | Measured |
| Neighbour order, 20 random films | Equal to parquet | 20 / 20 | Pass | Measured |
| No `%`, no banned words | 0 (EF §4, 08 F12/F13) | 0 on 8 pages | Pass | Measured |
| Attribution, snapshot date, noindex | Present (frontend.md §4.4; 10) | 8 / 8 pages; `robots.txt` present | Pass | Measured |
| Third-party requests | 0 (§2.6, 08 F8) | 0 (old shell, no posters) | Pass for the tested build only | Measured |
| Console | Empty | 0 entries | Pass | Measured |
| Allow-list scan | Only allow-listed keys; no IMDb or vote keys (§2.8) | 0 findings; negative test caught all 3 tampers | Pass | Measured |
| `check_site.py --mode test` | Only the dirty build id fails | 1 error, the dirty id | As expected | Measured |
| Keyboard path, focus, lang, labels | 08 F16 smoke | Pass. Two minor issues (A-1, A-2) | Pass with findings | Measured |
| F7 works without WebGPU | All modes pass (08) | The shell has no WebGPU code. Firefox and Safari not run | Not tested | - |
| F9 offline, service worker | 08 | No service worker in this build | Not testable | - |
| Data-gap "insufficient evidence" | §2.6 | No comparisons in this build | Not testable | - |
| WCAG 2.2 AA, axe | 08 F16 | Not run | Not tested | - |

## Findings and bugs

- **B1. Transient term-shard failures change the BM25 results.**
  - Rate: 6 of 3,200 golden queries on `python3 -m http.server`, plus 1 of 20 in the `slow4g` 10-term run. The
    failures were `net::ERR_CONNECTION_RESET` or `net::ERR_SOCKET_NOT_CONNECTED` on `data/v1/bm25/*.bin.gz`. None of
    these requests reached the server log.
  - With a listen backlog of 128 there were 0 failures in 2,000 queries. The likely trigger is the dev server's backlog
    of 5, combined with HTTP/1.0 (one connection per request). This is likely but not proven: Unverified.
  - The page reports the failure honestly ("N of M words could not be searched (network)"). But it shows a wrong
    ranking, and it never retries.
  - Repro: serve with `python3 -m http.server`. Then run
    `node tests/e2e/p1s_acceptance.mjs golden http://127.0.0.1:<port>/ <expected.json> <golden.json> out.json 100`.
    Expect about 0-5 failures per 1,000 queries.
  - Fix owners:
    - 08: retry a failed shard once or twice before reporting it.
    - 10 / 08: document a local server with a larger backlog, or with HTTP/1.1 keep-alive.
    - On Pages (HTTP/2), resets are less likely but still possible: Unverified.
- **F-1. The first BM25 query costs 252 KB in 27 requests, not 99 KB.**
  - Cause: the worker also loads the cards (78 KB), the films index (10 KB) and up to 20 films shards, for the
    snippets.
  - Under throttling, these snippet fetches take most of the wait: about 600 ms of 940 ms (`lan4g`), and about 4 s of
    6.3 s (`slow4g`).
  - Option for 08: render the ranked titles first, then fill in the snippets.
- **F-2. The phone-proxy targets fail in `slow4g` emulation:** neighbours 2.29 s against 2.0 s, and cold query 6.3-7.0 s
  against 4 s. The landing passes. This is an emulation with unthrottled worker CPU, not a phone.
- **A-1.** The tab list uses `role="tab"` without arrow-key support, and both tabs stay in the Tab order. Either add
  the APG keyboard model or drop the tab roles.
- **A-2.** The search view has no heading. Its results have no heading either.
- **N-1.** `web/test/run.mjs` ships in the site (also noted by 08).

## Not checked

- A real phone, the reference mid-range laptop, Firefox, Safari/WebKit and the Pages host (`Content-Encoding`,
  `Cache-Control`, HTTP/2).
- The current `web/` (posters) and the build `2026-12-15-fbdc9429-s5000-dirty`.
- Title-search latency and a full F2 session.
- Peak heap: I took snapshots only.
- Colour contrast, axe and screen readers.
- Whether CDP catches network errors from the worker in the console. The failed fetches above produced no console
  entry. The app catches them.

## Re-run 2: new UI (partial; stopped on owner request, compiled by 00 from 09's raw output)

The owner asked to finish with what was complete, so 00 stopped 09 during this run. 00 copied the numbers below
from 09's raw JSON (`perf-none.json`, `perf-lan4g.json`, `reset.log`; kept in the session scratchpad, not in git).
Setup:
- Site: build `2026-12-15-8150f71e-s5000` with the new UI at commit c74eb25 (`data/_site_qa3`). This is before the
  06 wording fixes in 4ec9eb2, which change copy only.
- Server: `infra/pages/serve.py`, which does not gzip JS, CSS or fonts. Payloads below are therefore raw bytes.
- Browser and machine: Chrome 159 headless on an M4 Pro.
- Throttling: in `lan4g`, CPU throttling reaches the page but not the worker.

All Measured unless marked.

| Test | Unthrottled (median / p95) | `lan4g` (median / p95) | Old UI (Re-run 1) | Target | Verdict |
|---|---|---|---|---|---|
| Landing: ready / FCP | 32 / 36 ms; 28 ms FCP | 817 / 824 ms; 336 ms FCP | - | laptop ≤ 2.5 s, phone ≤ 5 s | Pass |
| Landing bytes at idle (raw) | 357,682 B, 39 requests | same | 49,807 B | ≤ 300 KB (08 F1); ≤ 1.5 MB (§2.6) | **Over 08's 300 KB raw.** The ≈ 228 KB with Pages gzip is the UI session's Estimate, Unverified |
| First film page, title + 10 neighbours (5 films incl. hi/ta) | 43-49 ms | 1,315-1,331 ms | 8.7 ms / 345 ms | laptop ≤ 1 s, phone ≤ 2 s | Pass (emulation) |
| First film page bytes | 484,469-491,330 B, 53 requests | same | 153,253 B, 18 requests | none | **Recorded: 3.2x the old UI** |
| First 3-term search: titles / full (UI marks) | 13.6 / 22.4 ms | 489 / 1,099 ms | 35 ms / 946 ms (full) | laptop ≤ 2.5 s, phone ≤ 4 s | Pass (emulation) |
| First 3-term search bytes | 364,645 B, 52 requests (BM25 files 99,338 B, the same as before) | same | 251,986 B | none | Recorded |
| First 10-term search: titles / full | 14.3 / 23.1 ms | 577 / 1,195 ms | 38 ms / 1,042 ms | as above | Pass (emulation) |
| Shard reset retry (term shards fail 1x / 2x / 3x) | golden top 5: 10/10, 10/10, then the honest failure message | - | no retry (B1) | top 5 correct after transient resets | **B1 fixed** |

Not completed in this run:
- `slow4g` (the log is incomplete);
- warm repeats;
- golden queries × 20 through the new UI (only the reset scenario ran);
- the wording, banned-word and keyboard scans on 4ec9eb2;
- a review of the neighbour-order check output.

00 checked separately:
- In the built-in browser on 4ec9eb2: the new headline and test-build line show, and the console is empty.
- `node web/ui/test/ui.test.mjs`: 14 pass. It locks the 06 wording fixes.

Finding N-2 (for 08 / 07): the new UI's first film page fetches 53 files and about 485 KB raw, against 18 files and
153 KB on the old page. Likely causes: the cards file, fonts and per-neighbour film shards. Measure it before P6.
