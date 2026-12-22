# P1S-08 frontend-ux: proof-slice static page

Owner: 08. Date: 2026-12-22. Branch: `p1-proof-slice` (worktree `competent-bun-7261fe`). Nothing committed, pushed,
installed or downloaded. Labels: **Measured** (command shown), **Sourced**, **Estimate**, **Unverified**.

## Objective

Build a minimal static page in `web/` for the 5,000-film proof slice. It has two modes. Mode A shows a film and its
k = 50 neighbours. Mode B is a BM25 keyword search. The page must pass 03's golden files and run on 07's export.

## Files inspected

`.agents/roles/08-frontend-ux.md`, `AGENTS.md`, `PROJECT_STATUS.md`, `docs/architecture/frontend.md`,
`docs/architecture/backend.md` §2.1-§2.7, `docs/decisions/0003-static-data-contract.md`,
`docs/architecture/deployment.md` §12, `docs/agents/reports/P1S-03-nlp-retrieval.md`,
`docs/agents/reports/P1S-10-devops-security.md`, `experiments/retrieval/p1s/golden/*.json`,
`experiments/retrieval/p1s/p1s_lib.py` (tokenizer and BM25), `infra/pages/assemble.sh`, `config/site.toml`,
`src/storyforensics/export/{build,validate}.py` (read only, to confirm the layout), `data/corpus/proof-s5000/genres.json`,
and 07's export `data/site/2026-12-15-972370d8-s5000-dirty/`.

## Files written (all new, owned by 08)

| File | Bytes | What |
|---|---|---|
| `web/index.html` | 2,815 | Shell. Has noindex meta, CSP meta (`'self'` only), referrer off, empty favicon, TMDB attribution |
| `web/style.css` | 2,839 | Plain CSS with light and dark themes |
| `web/js/app.js` | ~13.9 K | Main thread: routing (`#/film/<id>`, `#/search?q=`), rendering with `textContent` only, timing marks |
| `web/js/strings.js` | ~4.3 K | All UI strings, plus the banned-word list |
| `web/js/worker.js` | 3,414 | Module worker: RPC handlers (init, loadCards, titleSearch, film, bm25) |
| `web/js/engine/store.js` | 11,239 | Manifest and schema checks, kind indexes, shard paths, 404 retry, LRU, cards, films, neighbours, BM25 search |
| `web/js/engine/binfmt.js` | 5,612 | Gzip magic check and inflate, SFD1 header, neighbours/docs/term-shard parsers, src bits |
| `web/js/engine/bm25.js` | 1,827 | BM25 scorer |
| `web/js/engine/tokenizer.js` | 1,714 | Tokenizer v1 |
| `web/js/engine/crc32.js` | 685 | IEEE CRC-32 |
| `web/test/run.mjs` | 10,871 | Node test (plain `node`, no packages) |

Total `web/` is **58,343 bytes**, or 47,472 without `web/test/`. This is uncompressed and **Measured** with
`find web -type f | xargs cat | wc -c`. I also changed the status line of `docs/architecture/frontend.md`.

## How to serve locally

From the worktree root:

```sh
rm -rf data/_site_local
bash infra/pages/assemble.sh web data/site/2026-12-15-972370d8-s5000-dirty data/_site_local --noindex
python3 -m http.server 8731 --bind 127.0.0.1 --directory data/_site_local
# open http://127.0.0.1:8731/   (add ?timings to show the timing list on the page)
```

`data/_site_local/` is gitignored by `/data/`. **Measured:** `git check-ignore -v` gives `.gitignore:6:/data/`.

## Results

### Node tests (Measured: `node web/test/run.mjs` → `583 passed, 0 failed`)

- Tokenizer: all 18 cases in `tokenizer_v1.json` pass. The stopword set equals the golden list.
- CRC-32 matches the zlib reference values for "", "hello" and the "quick brown fox" string.
- Synthetic SFD1 shards for neighbours, docs and term shards parse correctly. They parse both gzipped and already
  inflated. Gap decoding and the tf byte are checked. The parser rejects a `format_version` above 1.
- Manifest checks: schema 2 is rejected, format 2 is rejected, and unknown kinds are ignored.
- Banned words: no match in any UI string or in `index.html`. The noindex meta tag is present.
- **BM25 golden on 07's export: 10/10 queries pass.** The test checks the top-5 ids and scores, the 6th score and
  `n_scored`. Max |score diff| is 4.89e-7. That comes from the golden file rounding scores to 6 decimals. Index
  `avgdl` is 35.018, the same as the value computed from the docs file.
- 201 films, sampled evenly from cards: each has a films record and a neighbour list of exactly k = 50. No list
  contains the film itself. Every neighbour id is in cards. `score_u8` never goes up down the list. `src` is present.
  No overview is over 600 code points. Cards count is 5,000 and sorted by id. A film not in the build returns null.

### Headless Chrome (Measured, installed Google Chrome, driven over CDP)

I had no built-in browser tool. Instead I drove the installed Chrome in headless mode over the DevTools protocol,
using Node 24's global WebSocket. The script is in my scratchpad (`cdp_check.mjs`), not in the repo. Command:
`node cdp_check.mjs http://127.0.0.1:8731/ experiments/retrieval/p1s/golden/bm25_proof_s5000.json <tmp profile>`.
The browser cache was disabled.

| Check | Result |
|---|---|
| `#/film/578` (Jaws) | Shows the title, "1975 · English · Horror, Thriller, Adventure · 124 min" and "Directed by Steven Spielberg". The overview has its source line ("Source: TMDB overview, snapshot 2026-12-15…") and a TMDB link. The table has 50 rows: rank, title, year, language, "Found by". The page has no `%` |
| Sample banner, footer | Banner: "Test sample: this build holds 5,000 films…". Footer shows the manifest attribution string, the snapshot date and the build id. `meta robots` = `noindex` |
| Title search | "godfather" finds The Godfather (1972). Nonsense input shows the fixed no-match message |
| BM25 through the UI | The top-5 ids equal the golden ids for all 10 queries. Hindi gives the non-English message. "the and of a" gives the no-searchable-words message. Nonsense words give the zero-results message |
| Unsupported schema (manifest edited to `schema_version: 2` on the fly) | The page reloads once (2 manifest fetches), then shows "The site is updating…" |
| Manifest HTTP 500 | Shows "Data could not be loaded (HTTP 500)…" |
| Films shard 404 | The manifest is refetched once (2 fetches total), then the page shows "The site's data changed while this page was open. Reload the page." |
| `.gz` served already inflated (simulates `Content-Encoding: gzip`) | The magic-byte check skips the inflate. The page renders 50 neighbour rows |
| Console (page plus auto-attached worker sessions) | No messages, no exceptions |

Timing marks are in `window.__sfTimings`, as `performance.mark`/`measure`. With `?timings` they also show on the
page. On one localhost run, cache disabled, the measured values were: manifest 18.6 ms, cards 5.9 ms, first
neighbour list from the first film request to render 10.5 ms, and BM25 query 0.7 ms end to end (0.4 ms in the
worker). These are localhost numbers on the owner's Mac. They say nothing about Pages or a phone.

### Contract vs 07's real output

I found no mismatch. The reader follows backend.md §2.7. It handles omitted optional keys and `cards.y` = null. It
uses absolute neighbour offsets and treats the first doc gap as the doc id. A null hash means "do not fetch". The
`docs` path is relative to `data/`, and `lookup.genres` is read. Unknown manifest keys are ignored. I confirmed the
layout by reading 07's `build.py`/`validate.py` and by the tests above.

### Other observations

- 10's checker on the assembled tree reports `"ok": false` with one error: `build_id missing or dirty`
  (**Measured:** `python3 infra/pages/check_site.py data/_site_local --config config/site.toml --mode test`). This
  is the dirty-worktree build id, which is 07's and 10's concern. There were no page-related errors, and the noindex
  check passed.
- The bm25 kind index is 78,735 bytes of plain JSON (4,096 hashes plus stopwords). It is loaded on the first
  search. 03 and 10 may want it gzipped.
- The cards file is 78,385 bytes gzip for 5,000 films (**Measured**, `ls -l`).
- `assemble.sh` copies `web/test/run.mjs` (10.9 KB) into the site. It does no harm, but it could be excluded.
- The neighbour list for Jaws puts Anaconda at rank 1. This is the known hard negative (03). The page says the rank
  orders the list and that similar overviews do not show influence.

## Design changes requested by 00

- `web/style.css`: `.banner` (L15) and `.overview` (L28) no longer use a thick coloured left border. Both now have a
  1px hairline border on all sides, a light background tint and 4px rounded corners.

## Deviations from frontend.md (proof slice only)

- Plain JS without a build step, instead of TypeScript plus esbuild (§2.1), as the brief asked.
- The cards file is used for title search (ADR 0003 C12), not prefix shards.
- Not done: the 30-rarest-terms cap for long queries (§1.2 item 2), because the brief asked for 03's exact BM25.
  The 5 s shard timeout is also not done. A failed shard is skipped and reported.
- No service worker, Cache API or IndexedDB. Decoded shards are kept in an in-memory LRU of 400 files.

## Completed

- Modes A and B, the honest states, attribution, the noindex tag, timing marks, and the gzip magic-byte check.
- The mid-deploy 404 retry and the unsupported-schema reload.
- The Node test passes both golden files on the real export.
- Headless Chrome checks pass with no console errors.

## Pending

- 09: formal acceptance runs (F1-F16) on a reference laptop and phone, and accessibility checks (axe, keyboard).
- Test on the real Pages host after the deploy: `Content-Encoding`/MIME of `.gz`, and first-visit bytes.
- 06: review of the wording in `web/js/strings.js`.
- The query-term cap, shard timeout, service worker and comparison reports are for later phases.

## Blocked

- Nothing.

## What I did not check

- Firefox and Safari. I only tested headless Chrome, on macOS.
- Mobile layout, screen readers, and full keyboard-only use.
- Real network conditions, throttling, or the Pages host.
- Whether CDP auto-attach caught every worker console message. Worker exceptions would also have failed the checks.
- Every film's page. I checked 201 films in Node and Jaws in the browser.

## Dependencies

- 07: keep backend.md §2.7. If the corpus changes, 03 regenerates the golden files and `node web/test/run.mjs` must
  be rerun.
- 10: a clean (non-dirty) build id for `check_site.py`. Optionally exclude `web/test/` from the assembly.

## Fix 1 (2026-12-22): literal "null" under the film title

**Bug.** 00 found it in the built-in browser. On `#/film/578`, a paragraph reading "null" showed under the title.
`renderFilm` and `renderSearch` return arrays that can hold `null`, for example `f.ot ? … : null` when a film has no
original title. `box.replaceChildren(...arr)` turns each `null` into the text "null". My earlier browser check did
not catch it: it read only `h2` and `p.meta`, not stray text nodes.

**Fix.**
- New DOM-free helper `web/js/util.js` `compact(list)`. It flattens the list and drops `null`, `undefined` and
  `false`. It keeps `0` and `""`.
- `app.js` uses `compact()` at both call sites: `replaceChildren(...compact(renderFilm(r)))` and
  `replaceChildren(...compact(renderSearch(r)))`.
- The `h()` helper already dropped nulls among its children, so nested rows were not affected.

**Tests.**
- New Node test 3b checks `compact()` directly.
- It also scans `app.js` and fails if any `replaceChildren(...list)` call skips `compact()`.
- `node web/test/run.mjs` now gives **`585 passed, 0 failed`** (Measured).
- The headless Chrome check now tests for the word "null" in `#film-detail` and `#search-results`. It found none
  (Measured). It ran 4 times: after the fix, then 3 repeats.

**Seen during the re-check.** On the first headless run after the fix, 1 BM25 term shard failed to load for one
query ("Mafia don's son…"). The page showed "1 of 7 words could not be searched (network).", so the top 5 differed
from the golden file. Three repeat runs passed 10/10, and the server log showed no errors. The cause is
**Unverified**. The local server's log was discarded on that run, so it was likely a transient local fetch failure.
The engine does not retry a failed term shard. One retry would be a cheap later improvement. The Node golden test
reads from disk and was not affected.

Sizes after the fix: `web/` is 59,435 bytes, or 47,917 without `web/test/` (Measured, `find web -type f | xargs cat | wc -c`).
Files changed: `web/js/util.js` (new, 390 B), `web/js/app.js`, `web/test/run.mjs`, this report.

## Fix 2 (2026-12-22): posters

**Objective.** Owner decision (2026-12-22, via 00): show posters hot-linked from TMDB's image CDN, never rehosted or
proxied. 07 publishes the optional films key `p` in build `2026-12-15-fbdc9429-s5000-dirty`.

**Changes (web/ only).**
- `web/js/util.js`: `posterPath`, `posterUrl(p, size)`, `posterSrcset(p)`. A URL is built only when `p` matches
  `^/[A-Za-z0-9_-]+\.(jpg|png)$` and the size is one of w92/w185/w342/w500. Anything else gives `null`. This is the
  only place an image URL is made.
- `web/js/app.js`, film page: poster in a 2:3 box (185 CSS px wide, 120 px on narrow screens). `src` is w342, `srcset`
  is w185/w342/w500, with `sizes`, `width=342 height=513`, `loading="lazy"`, `decoding="async"`,
  `referrerpolicy="no-referrer"`, alt "Poster for <title> (<year>)". If `p` is missing or the load fails (`error`
  listener, no inline handler), a typographic placeholder of the same size shows the title, the year and "No poster".
  It has `role="img"` and a label.
- Search results: a w92 thumbnail (46 x 69 CSS px, alt "", lazy, no referrer). The worker already loads the films
  record of each of the 20 rows for the snippet, so `p` comes with it. A missing or failed image becomes an empty box.
- Neighbour table: **no thumbnails** (decision below).
- `web/js/engine/store.js`: `MAX_FORMAT.films` is now 2. 07 bumped films to `format_version` 2 for the new key, as
  backend.md 2.6 requires. Without this the page refused the new build ("unsupported_format"). Format 1 still reads.
- `web/js/worker.js`: search rows carry `p`.
- `web/index.html`: CSP `img-src 'self' https://image.tmdb.org`. Everything else is unchanged. The favicon was
  `data:,`, which that `img-src` would block, so it is now `web/favicon.svg` (122 B). New footer line, after the TMDB
  attribution: "Posters load from TMDB's image server, which sees your IP address."
- `web/js/strings.js`: poster strings. `web/style.css`: poster, placeholder and thumbnail rules. These are plain
  1 px borders with no accent bars. The list number lines up with the title, not the thumbnail.

**Decision: no neighbour thumbnails (Measured).** The neighbour table only has cards data (title, year, language).
`p` is only in the films shards. Showing 50 thumbnails would need the films shards of all 50 neighbours. Measured on
this build with the Node store and on-disk shard sizes (scratch script `nbcost.mjs`, Jaws plus every 250th film,
21 films):
- Jaws: 48 extra shard requests, 130,399 bytes.
- Mean: 47.3 requests, 131,596 bytes.
- Full pool: films shards are <= 110 KB each (backend.md, Estimate), so about 48 x 110 KB, or about 5 MB, per film page
  (Estimate).
That is not cheap. Cheaper options for later: add `p` to cards, or add a per-neighbour poster key. Either one is 07's
call and would add about 30 B/film before gzip to the global cards file (Estimate).

**Bytes and requests added per page (Measured, headless Chrome, cache disabled, CDP Network events).**
| Page | Data requests | Data bytes | Image requests to image.tmdb.org |
|---|---|---|---|
| Film page, Jaws (old build 972370d8 / new build fbdc9429) | 7 / 7 | 106,695 / 107,068 (+373 B, the `p` keys in the films shard) | 0 / 1 (w185 at DPR 1) |
| Film page, no `p` (378368, La Chaste Suzanne) | 7 | 7,443 | 0 |
| Search "a great white shark…" (old / new) | 32 / 32 | 156,321 / 161,096 (+4,775 B) | 0 / 13 before scroll, 18-19 after scroll |
| Shell | +1 request (`favicon.svg`, 122 B) | | |

I could not measure image bytes. This network's Zscaler proxy blocks image.tmdb.org. A typical poster is a few KB at
w92 and tens of KB at w185/w342 (Estimate, Unverified).

**Zscaler (Measured).** `curl -sS -I https://image.tmdb.org/t/p/w92/lxM6kqilAdpdhqUl2biYp5frUxE.jpg` returned
`HTTP/2 403`, `content-type: text/html`, `server: Zscaler/6.2`. In Chrome every poster request failed with
`net::ERR_BLOCKED_BY_ORB`. So I could not see a real poster on this machine.

**Tests.**
- `node web/test/run.mjs` gives **672 passed, 0 failed** on the new build. It also gives 672/0 with the old build
  passed explicitly (Measured).
- New test 3c covers the URL builder. It checks valid jpg/png paths, the srcset, and unknown sizes. It checks 25 bad
  inputs: undefined/null/number/object/array, no leading slash, gif/jpeg/JPG, `//host`, `..`, subdirectories,
  query/fragment, spaces, newline, full URL, `%2F`, trailing slash, `javascript:`, non-ASCII.
- Test 3c also checks that app.js holds no image URL, and that both img builders set lazy and no-referrer.
- New tests check that the CSP `img-src` is exactly `'self' https://image.tmdb.org` and the other directives are
  `'self'`. They also check the poster notice and TMDB attribution, that no `data:` URL is left, that films format 2
  is accepted and 3 rejected, and that every sampled films `p` passes the path check (180/201 sampled have `p`).
- On the whole new build, 4,589/5,000 films have `p`, all valid; 411 have none (Measured, scratch `pcount.mjs`
  over every films shard).
- Browser check: I assembled `infra/pages/assemble.sh web data/site/2026-12-15-fbdc9429-s5000-dirty
  data/_site_local_p` and served it with `python3 -m http.server 8751 --bind 127.0.0.1`. I stopped the server
  afterwards. I did not touch ports 8731 or 8741. The script is scratch `cdp_posters.mjs`. Results, the same on 3 runs:
  - Jaws (578) requests `https://image.tmdb.org/t/p/w185/lxM6kqilAdpdhqUl2biYp5frUxE.jpg`. Zscaler blocks it. The
    placeholder "Jaws / 1975 · No poster" shows at 185 x 277.5 px, so the layout does not move.
  - Film 378368 (no `p`) shows the placeholder with no image request.
  - Forced load failure (CDP `Fetch.failRequest`) shows the placeholder.
  - Simulated success: CDP answered image.tmdb.org with a local synthetic PNG, because the real host is blocked.
    The `img` shows, with alt "Poster for Jaws (1975)", `currentSrc` w185, lazy/async/no-referrer, 185 x 277.5 px.
    Search thumbnails: 19 img for 20 rows, 46 x 69 px, 13 loaded before scrolling (lazy).
  - No `securitypolicyviolation` events and no CSP console messages. The only console entry is Chrome's network log
    line for the Zscaler-blocked w185 poster (`net::ERR_FAILED`).
  - Hosts requested: only `127.0.0.1:8751` and `image.tmdb.org`.
  - No "null" text on either page. The neighbour table has no images.

**Not checked.**
- A real poster image from TMDB (Zscaler blocks it).
- Real image bytes.
- High-DPR selection of w342/w500.
- Firefox and Safari.
- Screen-reader output of the placeholder.

**Notes for others.**
- 09: search result links are now `li > div.with-thumb > div > a`, not `li > a`.
- 10: `check_site.py` should allow `favicon.svg` in the shell; `site.toml` already allows `.svg` outside `data/`.
- 07: no action. Films format 2 is now read.
- 00's note (films format 2 accepted, 3+ rejected; check_site CSP rule) is covered: `MAX_FORMAT.films = 2`, tested
  both ways. `python3 infra/pages/check_site.py --mode test data/_site_local_p` (assembled with `--noindex`) reports
  0 warnings. Its only error is the known one, `build_id missing or dirty` (a dirty build id). The CSP and the favicon
  pass (Measured).

Size: `web/` is 67,455 bytes, or 52,909 without `web/test/` (Measured, `find web -type f | xargs cat | wc -c`).
Files changed: `web/index.html`, `web/style.css`, `web/favicon.svg` (new), `web/js/app.js`, `web/js/util.js`,
`web/js/worker.js`, `web/js/strings.js`, `web/js/engine/store.js`, `web/test/run.mjs`, this report.

## Fix 3 (2026-12-22): P1S bugs (B1, F-1, "not recorded", A-1, A-2)

Source of the bugs: `docs/agents/reports/P1S-09-qa-performance.md`, `docs/qa/P1S_ACCEPTANCE_RESULTS.md`,
`docs/agents/reports/P1S-00-chief-orchestrator.md` section 4. Edited only `web/` and this report. Nothing was
committed, pushed, installed or downloaded.

**B1: retry on network errors.**
- New `web/js/engine/net.js`: `resilientFetcher(fetchBytes, {delays, sleep})`. The `Store` constructor wraps every
  fetch with it, so every kind (term shards, films, neighbours, cards, docs, manifest) is covered.
- It retries only when the fetcher throws (`TypeError` from a reset, refused connection or broken body). Two retries,
  after 100 ms and 300 ms. It never retries an HTTP status (404 keeps the manifest-refetch path in `withRetry`; 5xx is
  returned as before), an `AbortError`, or a format / unsupported-format error.
- Concurrent requests for the same path (and the same `noCache` flag) share one promise and one retry sequence.
- If all 3 attempts fail, the word goes to `failed` as before and the page shows "N of M words could not be searched
  (network)". New: when no row is found and some words failed, the page no longer also says "No synopsis in the
  catalogue shares these words", which would be untrue.

**F-1: titles first, then snippets.**
- New `web/js/engine/search.js`: `bm25Progressive(store, q, {onTitles, onFilm})`. The worker posts interim
  `{qid, progress}` messages: first `stage: "titles"` (scored rows with card title, year, language), then one
  `stage: "film"` per row as its films record arrives (`x`, `p`). The final result repeats `x`/`p`.
- `app.js` renders the ranked list on `titles`, with a same-size thumbnail placeholder per row. Snippets and
  thumbnails fill in per row. The results box has `aria-busy="true"` until all rows are filled, so screen readers do not
  announce 20 inserts.
- Marks: `sf:bm25-titles` (and `sf:bm25-end` at the same moment, kept for 09's harness; `sf:bm25` measure is now
  start to titles), `sf:bm25-snippets`, measure `sf:bm25-full`.
- Files fetched are the same set as before. Test 6 checks this file by file for 3 golden queries.

**"Found by".** `foundByLabels()` in `util.js`. Neither bit0 nor bit1 gives "combined ranking only". The reverse bit
still adds "via the other film's list". A legend (`#found-by-legend`, linked by `aria-describedby`) under the table
explains all four labels, using 03's bit meanings (P1S-03 section 5). If a build records no `src` at all, the column
and legend are left out. The words "not recorded" no longer appear anywhere.

**A-1.** I dropped the tab roles. The two modes are now links in `<nav aria-label="Investigation mode">`
(`a#tab-film` `href="#/"`, `a#tab-search` `href="#/search"`). The current one has `aria-current="page"`. They change
the URL, so links are the honest semantics. After a search, the search link's `href` carries the last query.
`aria-selected`, `role=tab/tablist/tabpanel` and `aria-controls` are gone.

**A-2.** The search view starts with `<h2 id="search-heading">Synopsis keyword search</h2>`. The results start with
`<h3 id="results-heading">Results</h3>`, and the `ol` is labelled by it. The order is h1, h2, h3. The film view is
unchanged: h1, then the film title as h2, then h3 sections.

**Tests (Measured).**
- `node web/test/run.mjs data/site/2026-12-15-fbdc9429-s5000-dirty`: **825 passed, 0 failed** (was 672). The same
  on `972370d8`.
- New 3d: mocked fetcher. Covers 2 failures then success (3 attempts, backoff [100, 300]), 3 failures (gives up and
  rethrows), 404 and 503 (1 attempt), AbortError / status / format errors (1 attempt), in-flight sharing, and a
  refetch after settle. At Store level, on a synthetic in-memory build: a films shard with 2 resets loads; 3 resets
  fail and are not cached; a 404 fetches the manifest again exactly once; an unreadable shard is fetched once.
- New in section 6 (real build): every term shard resets once, or twice, and all 10 golden queries still give the
  golden top 5 with `failed` empty. A shard that always fails is tried 3 times and its word is reported.
- New 3e: labels for src 0-15; "combined ranking only" for 0, 4 and 8; reverse wording kept; legend covers every
  label; no "not recorded" text.
- New 3f: no tab roles and no `aria-selected`; nav links with one `aria-current`; the search h2 and results h3;
  F-1 marks present.
- F-1 (section 6): titles come before any films file is fetched, one update per row, and the final rows carry the
  overview.
- Mutation checks: with retry delays set to `[]`, the run fails. With films loaded before `onTitles`, it gives 3
  FAILs.
- Headless Chrome 159 run. Site assembled from current `web/` plus `data/site/2026-12-15-fbdc9429-s5000-dirty` into
  a scratch `data/_site_local_f3`, served with `python3 -m http.server 8751` (removed and stopped afterwards; 8731 and
  8741 untouched). Scratch scripts: `cdp_fix3.mjs` and `cdp_f1.mjs`, which reuse 09's `tests/e2e/cdp.mjs`.
  - Golden query 1: same top 5. 20 rows, 20 snippets, 0 placeholders left, `aria-busy="false"`. 32 data requests, 32
    unique (the same count as Fix 2). 0 exceptions. 0 console entries apart from blocked posters.
  - Headings on search: H1 Story Forensics, H2 Synopsis keyword search, H3 Results. 0 elements with tab roles.
    `aria-current` moves between the links. Enter on a focused link switches mode.
  - Jaws: 1 row "combined ranking only", legend rendered, `aria-describedby` set. Over 30 neighbour pages: 42
    "combined ranking only" rows, 0 "not recorded", 0 empty cells.
  - B1 in the browser. CDP `Fetch.failRequest` (ConnectionReset) on term shards, enabled on the page session, which
    also catches the worker's requests:
    - Each shard reset once: every shard needed 2 attempts. Golden top 5, no error.
    - Reset twice: 3 attempts. Golden top 5, no error (2 queries).
    - Reset 3 times: 3 attempts, then "7 of 7 words could not be searched (network)."
- F-1 timing in 09's profiles (emulated, CPU throttle does not reach the worker; n = 5; "shark beach town", from
  `sf:bm25-start`):
  - `lan4g`: titles 488-496 ms; snippets filled 932-953 ms.
  - `slow4g`: titles 3,291-3,300 ms; snippets filled 6,376-6,412 ms.
  - So ranked titles appear in about half of the old wait. The total stays the same, because the same files are
    fetched.

**Notes for 09 (`tests/e2e/`).**
- The tabs are now links. `#tab-film` and `#tab-search` keep their ids. Your `[role=tab]` / `aria-selected` probe
  (`tab_tabindex`) now finds nothing. Check `nav a[aria-current="page"]` instead.
- `sf:bm25-end` now marks when the titles render, not when everything has loaded. Use `sf:bm25-snippets` (and the
  `sf:bm25-full` measure) for "fully filled". `sf:bm25-titles` equals `sf:bm25-end`.
- Search-row selector: `#search-results ol.results > li > div.with-thumb > div > a` (from Fix 2). Snippets
  (`p.snippet`) arrive after the titles. Wait for `sf:bm25-snippets` before reading them, or before the wording scan.
- The heading probe now sees H2 and H3 in the search view. The neighbour table has a new `#found-by-legend` block
  under it; it is UI text, not data.
- A search with zero rows and failed words shows only the error line, not the "no synopsis shares these words" info
  line.

**Not checked.** Firefox and Safari. A real network reset on Pages. Screen-reader output for `aria-busy` and
`aria-current`. The full 09 suite (it is 09's to rerun).

**Files changed.** `web/js/engine/net.js` (new), `web/js/engine/search.js` (new), `web/js/engine/store.js`,
`web/js/worker.js`, `web/js/app.js`, `web/js/strings.js`, `web/js/util.js`, `web/index.html`, `web/style.css`,
`web/test/run.mjs`, this report. Size: `web/` is 90,136 B, or 61,384 B without `web/test/` (Measured).

## Fix 4 (2026-12-22): new UI integration

**Objective.** The owner adopted the UI session's design (`web/index.html` -> `web/ui/app.js`, views in
`web/ui/views/`, data layer `web/ui/data.js`). The engine is unchanged except as listed below. Tasks from 00: move the
old-page source checks in `web/test/run.mjs` to the new shell and views, remove dead old-page files, make the BM25
final result complete, smoke the new UI.

**Test checks moved to the new UI (`web/test/run.mjs` 3b, 3c, 3e, 3f).** They read every `web/ui/*.js` and
`web/ui/views/*.js`:
- 3b: `dom.js` `h()` drops null/undefined/false/"" children; no `replaceChildren/append/prepend(...list)` in `web/ui`
  bypasses `h()` or `compact()`.
- 3c: no `web/ui` file contains `image.tmdb.org` or `/t/p/`; `data.js` `posterUrl` delegates to `util.js`
  `posterUrl`; every `h("img", ...)` has `loading: "lazy"` and `referrerpolicy: "no-referrer"`; no `innerHTML`,
  `createElement("img")` or `new Image(`.
- 3e: Found-by chips come from `util.js` `foundByLabels` ("combined ranking only" kept); the film page shows the
  `S.howLegend` legend; zero rows with failed words do not claim that nothing shares the words.
- 3f: `index.html` loads `ui/app.js` and no old page file; the five nav entries are links, no buttons; `app.js`
  moves `aria-current`; ARIA tabs only in the mode console (labelled tablist, `aria-selected`, roving tabindex, arrow
  keys, set on load); every view renders an h1; investigate view has its h1, read-panel h2 and results h2 that labels
  the results section; `data.js` records `sf:bm25-start/-titles/-end/-snippets` and exposes `window.__sfTimings`;
  no neighbour score (`s`, `score_u8`) is read, and a percent sign appears in code only as a CSS position; the
  preview sidecar is fetched only with `?preview`.
- Rule checks unchanged: CSP, TMDB attribution, poster IP notice, no `data:` URLs, noindex, banned words in
  `strings.js` and `index.html`.

**UI fixes found while moving the checks (web/ui).**
- `components.js` `howChips` hand-built labels and showed **nothing** for src 0 or 8 (neither ranking alone). It now
  uses `foundByLabels`, so those pairs read "Combined ranking only". New `howLegend()` (S.howLegend in a disclosure)
  under the film page's similar-films list. Two CSS rules in `web/styles/components.css` (`.how-legend`).
- `views/investigate.js`: zero rows with failed words showed "No shared words found". It now shows the error state,
  "N words could not be searched (network), so the search is incomplete.", with a Try again button.
- `data.js`: the 09 timing marks (`sf:bm25-start`, `-titles`, `-end` alias, `-snippets`, measures `sf:bm25` and
  `sf:bm25-full`, `window.__sfTimings`) were lost with the old page; restored in `keywordSearch`.
- `data.js`: the dev-only sidecar (`ui-preview/sidecar.json`, ADR 0004: never deployed) was fetched on every film
  page, so a deployed site logged a 404 in the console. It is now fetched only when the URL has `?preview` (before
  the `#`). Without it, the pilot Story DNA strand does not show.

**API change (engine/search.js, additive).** `bm25Progressive` now returns the complete result:
`{queryTerms, indexTerms, failed, scored, asciiShare, scoreMs, rows: [{...card row, x, p}]}` (the head fields again,
rows with card fields plus `x` / `p`). The progress messages are unchanged and the head object is not mutated.
`worker.js`'s comment ("the final result repeats them") is now true. `web/ui/data.js` already returns a final result
that has `queryTerms` as is; the merge with the head is kept for an older engine. New test in section 6 (F-1).

**Files removed.** `web/js/app.js`, `web/style.css`. Checked first: nothing in `web/index.html`, `web/ui/*`,
`web/js/worker.js`, `web/test/run.mjs`, `infra/pages/*` loads them (`infra/pages/test_check_site.py` only uses
synthetic files with those names). `web/js/strings.js` is kept (UI imports `BANNED` and `S`). `web/favicon.svg` is
also unused now (`index.html` uses `ui/icon.svg`); left in place, not asked.

**Tests (Measured).**
- `node web/test/run.mjs data/site/2026-12-15-8150f71e-s5000`: 862 passed, 0 failed (was 822 / 3).
- `node web/ui/test/ui.test.mjs`: 7 pass, 0 fail.
- `python3 -m unittest discover -s infra/pages -p 'test_*.py'`: 36 tests OK.

**Smoke (Measured, headless Chrome 159.0.8154.113, port 8751 only).** `infra/pages/assemble.sh web
data/site/2026-12-15-8150f71e-s5000 data/_site_local_08 --noindex` (5,164 files); `python3 infra/pages/serve.py
data/_site_local_08 --port 8751 --quiet`; driver `tests/e2e/cdp.mjs` from a scratch script; server stopped and
`data/_site_local_08` removed afterwards.
- Home: h1 "Investigating the DNA of every story.", nav `aria-current` on home, mode tabs Synopsis selected, footer
  snapshot filled. Console empty.
- Jaws `#/film/578`: h1 "Jaws", nav current "explore"; after "Show more", 50 neighbour rows, every row has Found-by
  chips; kinds seen: Shared keywords, Similar meaning, Via the other film's list, Combined ranking only; legend
  present. Imgs lazy + no-referrer; image.tmdb.org requests fail (`net::ERR_BLOCKED_BY_ORB` here, Zscaler), so the
  title-card placeholders stay (51). Console empty (before the sidecar change: one 404 for `sidecar.json`).
- Search "a great white shark terrorises a small island beach town": 20 rows, Jaws first, 20 snippets, marks
  `sf:bm25=13 ms`, `sf:bm25-full=16.6 ms` (local, no throttling); no percent, no "null"/"undefined" text. Console
  empty.
- Retry: CDP `Fetch.failRequest` (ConnectionReset) on the first attempt of every `*/data/v1/bm25/*.bin.gz`: 8 term
  shards took 2 attempts each; same 20 rows and top 3; no error note; console empty.

**Not checked.** Firefox, Safari, mobile layouts, screen readers. Reset 2x / 3x in the new UI (unit tests cover
them). `?preview` with a real sidecar. Real poster rendering (blocked on this network).

**Dependencies.**
- 09: `tests/e2e/p1s_acceptance.mjs` targets the old markup (`#film-detail`, `table.neighbours`, `#view-search`,
  `#tab-film`). New selectors: neighbour rows `[aria-labelledby=sim-h] ol.strips > li` (10 shown, "Show more" button
  in `.more-row`), Found-by chips `.chip-how`, film h1 `h1.profile-title`, search via
  `#/investigate?mode=synopsis&q=...`, results heading `#results-h`, rows `ol.strips .strip-title a`, snippets
  `.strip-snippet`, errors `.note.error` / `.state-title`. Timing marks unchanged.
- 00 / UI session: the sidecar now needs `?preview` in the URL to show pilot Story DNA.

**Files changed.** `web/js/engine/search.js`, `web/ui/data.js`, `web/ui/components.js`, `web/ui/views/film.js`,
`web/ui/views/investigate.js`, `web/styles/components.css`, `web/test/run.mjs`, this report. Removed
`web/js/app.js`, `web/style.css`.

Completed: tasks 1-4. Pending: none from this list. Blocked: none.

## Fix 5 (2026-12-22): wording (06 review)

Source: `docs/research/evidence/P1S_UI_WORDING_REVIEW.md` (06, line numbers at c74eb25). Owner decision on M1 relayed
by 00: use 06's headline everywhere, keep the test-build line under the H1, update `PRODUCT.md`.

| Item | File(s) | Done | Note |
|---|---|---|---|
| M1 headline | `web/ui/copy.js` (`HEADLINE`, `C.tagline`), `web/ui/views/home.js` (H1), `web/index.html` (`<title>`), `web/ui/views/read.js` (About lede via `C.tagline`), `web/ui/app.js` (title via `C.tagline`, unchanged), `PRODUCT.md` | Done | "Find films that tell a similar story, and see the evidence." One constant; the static `<title>` repeats it and a test fails if they differ. Old tagline absent (test). `PRODUCT.md` line notes the change and reason. Hero H1 size lowered from `--fs-84`/12ch to `--fs-64`/17ch so the longer line keeps the console in the first screen. |
| M1 status line | `copy.js` (`testBuildStatus`), `home.js` | Done | Directly under the H1, count from `manifest.counts.published_films`, test builds only (`!m.public`). Replaces the old `hero-sample` line below the console. |
| M2 | `web/ui/casebook.js` | Done | All five `kind: "Remake (Wikidata)"`; fact sentences unchanged. |
| M3 | `copy.js` (Story mode get/limit), `read.js`, `views/investigate.js` | Done | 06's texts. No rarest-words claim remains; engine unchanged. |
| M4 | `home.js` principles | Done | 06's texts; heading "Tropes are named (planned)". |
| M5 | `home.js` casebook lede | Done | 06's text. |
| M6 | `copy.js` (`relationNone`, `relationNoneBody`), `views/compare.js` | Done | "Not checked" + 06's explanation. |
| M7 | `infra/pages/*` | Not mine | Release gate, owned by 10/07. |
| S1 | `copy.js` (`relationNote`), `compare.js` | Done | Note added under the kind; card not moved. |
| S2 | `casebook.js` | Done | "same director" dropped (kind is "Remake (Wikidata)" for all; director is in the facts table). |
| S3 | `home.js` specimen caption | Done | 06's text. |
| S4 | `copy.js` (`sharedCount`), `compare.js` | Done | "First 30 shared words" when the 30 cap is hit. |
| S5 | `copy.js` `compareScope` | Done | |
| S6 | `copy.js` `inData` | Done | |
| S7 | `copy.js` `differBody` | Done | |
| S8 | `copy.js` `comparable` | Done | "Stated in both, not matched". |
| S9 | `copy.js` (mode 1 get, `resultsSummary`) | Done | |
| S10 | `home.js` hero lede | Done | |
| S11 | `investigate.js` header | Done | |
| S12 | `copy.js` LABELS (Structural similarity) | Done | |
| S13 | `read.js` facts section | Done | Reworded to avoid nested brackets: "remake links recorded in Wikidata as P144 "based on" or P4969 "derivative work"". |
| S14 | `home.js` limits, `read.js` limits | Done | Count from `manifest.counts.published_films`. |
| S15 | `film.js`, `investigate.js`, `web/styles/components.css` | Done | New `.chip-status` (dashed, plain); no longer `chip-label`. |
| S16 | `components.js` | Already done | Committed in ef05c71 (Fix 4). Not re-checked here beyond the smoke. |
| S17 | `read.js` | Done | "will be rejected by code". |

**Tests (Measured).**
- `node web/test/run.mjs` -> `862 passed, 0 failed`.
- `node --test web/ui/test/ui.test.mjs` -> `tests 14, pass 14, fail 0` (7 before, 7 new: M1 headline + old tagline
  absent + `<title>` sync, M1 status line, M2 no "official" anywhere + all kinds, M3 no rarest-words claim, M4/M5,
  M6 "Not checked" present and "None recorded" absent, S-items: no hard-coded "5,000 films", "will be rejected",
  "Not assessed" not `chip-label`, retired phrases absent, `sharedCount`).
- Note: `node --test web/ui/test/` (directory form, as in the file header) fails on Node 24.13.1 with
  MODULE_NOT_FOUND before any test runs; pass the file path instead. Unrelated to this change.

**Smoke (Measured).** `infra/pages/assemble.sh web data/site/2026-12-15-8150f71e-s5000 data/_site_local_08 --noindex`
(5,164 files; `check_site.py`: 0 errors, 0 warnings), `serve.py --port 8751`, headless Chrome over CDP
(`tests/e2e/cdp.mjs`). Home: new H1 and `<title>`, status line "Test build: 5,000 films. Story DNA is not published
yet. ...", casebook 5x "Remake (Wikidata)", "It holds a sample of 5,000 films". `#/compare/10775/1422`: relation
note shown. `#/compare/578/9360`: "Not checked" + body. Methodology: "All three modes run the same search", "will be
rejected by code", count from manifest. Investigate (story mode): "Struck words appear in no synopsis of this
build."; "Not assessed" chip class `chip chip-status` (also on `#/film/578`). No "30 rarest", "every story", "DNA of",
"None recorded" on any page; one "official" is TMDB synopsis text (Jaws), not UI copy. No page exceptions. Mobile
emulation 390 px: no horizontal overflow, H1 105 px tall. Server stopped; `data/_site_local_08` removed.

**Not checked.** Other browsers; screen readers; the hero at widths between 390 and 1440 px other than by CSS
reasoning. M7 remains open with 10/07.

**Files changed (Fix 5).** `web/ui/copy.js`, `web/ui/casebook.js`, `web/ui/views/home.js`, `web/ui/views/read.js`,
`web/ui/views/compare.js`, `web/ui/views/investigate.js`, `web/ui/views/film.js`, `web/index.html`,
`web/styles/components.css`, `web/styles/pages.css`, `web/ui/test/ui.test.mjs`, `PRODUCT.md` (one line, on 00's
instruction), this report. No commits.

Completed: M1-M6, S1-S15, S17. Pending: none. Blocked: none. Not mine: M7 (10/07).
