# P2A-08 frontend-ux: reader and UI for the 50K schema-2 build

Owner: 08. Date: 2026-12-22. Branch `main`, working tree. Nothing committed or pushed.
Labels: **Measured** (command shown), **Sourced**, **Estimate**, **Unverified**.

## Objective

Make `web/` read the local 50K build `data/site/2026-12-15-d19561ee-s50000-dirty/` (schema 2, backend.md §2.8) and
keep schema 1 (s5000) working. The four points come from P2A-07 "What 08 must change".

## Files inspected

`.agents/roles/08-frontend-ux.md`, `AGENTS.md`, `PROJECT_STATUS.md`, `docs/agents/reports/P2A-00-*.md`,
`P2A-07-*.md`, `docs/architecture/backend.md` §2.8, `src/storyforensics/export/titles.py` (read only),
`tests/unit/export/golden/title_norm_v1.json`, `pipelines/corpus/p1/pool_flags.sql` (pool rule wording),
`docs/data/P2A_CORPUS_S50000.md` (tiers), `infra/pages/assemble.sh` and `serve.py` (run only), `tests/e2e/cdp.mjs`
(09's CDP client, imported, not edited), the 50K manifest and kind indexes, and `web/`.

## Files modified

| Path | Change |
|---|---|
| `web/js/engine/titles.js` (new) | `titleNorm` (title_norm_v1), `titleKeys`, `cmpCodePoints`, `findLeaves`, `minTitleChars`, `prepareLeaf`, `matchLeaves` |
| `web/js/engine/pages.js` (new) | `filmPage(store, id)` (pool-aware film page reads), `titleLookup(store, q)` (titles index or cards) |
| `web/js/engine/store.js` | `SUPPORTED_SCHEMA [1, 2]`; `MAX_FORMAT` films 3, titles 1; schema 2 requires `titles`; `cardsCoverAll`, `hasTitleIndex`, `inPool`, `isPoolRecord`, `titleParams`, `titleLeafPath`, `titleSearch` (≤ 2 leaves) |
| `web/js/engine/search.js` | schema 2: BM25 returns lazy rows (id + matched words), fetches no cards and no films shard |
| `web/js/worker.js` | `film` and `titleSearch` call `pages.js`; summary adds `scope` |
| `web/ui/data.js` | `filmRow(id)` (record + pool flag); `titleSearch` returns an object |
| `web/ui/components.js` | `whenVisible` (IntersectionObserver); record-backed posters load near the screen, 400 ms settle; `filmMeta` hides language when not loaded |
| `web/ui/copy.js` | pool, title-search and lazy-row strings |
| `web/ui/views/film.js` | "Outside the analysed pool" chip, note and pool rule; no list section; completeness rows; DNA note |
| `web/ui/views/investigate.js` | lazy rows filled on scroll; "Load details of all 20 films to filter and sort" |
| `web/ui/views/explore.js` | title-index results, 3-char minimum message, partial hint, pool-only wall lede |
| `web/ui/views/compare.js` | new title-search shape; non-pool film has no list (pick view and "in data" card) |
| `web/test/run.mjs` | manifest schema 2 tests; title golden; code-point order; per-slice BM25 golden; schema-2 build tests; tests the newest build of each slice |
| `docs/architecture/frontend.md` | §2.4a schema-2 reading rules |

## Results

### Tests (Measured)

- `node web/test/run.mjs` -> **986 passed, 0 failed** (was 862). It now tests the newest build of each slice:
  `2026-12-15-cc8b7733-s5000-dirty` (schema 1) and `2026-12-15-d19561ee-s50000-dirty` (schema 2). Same result with
  `node web/test/run.mjs data/site/2026-12-15-8150f71e-s5000 data/site/2026-12-15-d19561ee-s50000-dirty`.
- `node --test web/ui/test/ui.test.mjs` -> **14 pass, 0 fail**.
- title_norm_v1 golden: **35/35** cases, 3/3 film-key cases, 8/8 `find_leaves` cases (JS ICU 78.2, Unicode 17.0 in
  Node 24.13.1; golden from Python 3.14.3, unicodedata 16.0.0). Browser ICU not checked against the golden file.
- BM25 golden from the exported shards: s5000 10/10, s50000 10/10 (`bm25_proof_s50000.json`); `N` 40,478 = docs.
- Schema-2 build checks: 2,334 records from 4 films shards (558 pool, 1,776 outside, 336 empty `x`); pool flag =
  membership in cards for all; 25 non-pool pages fetch no neighbours or cards file; Jaws page has 50 titled
  neighbours; empty-`x` page loads; 300 sampled films found by their normalised title (all leaves allowed), and with
  the 2-leaf limit each is found or reported partial; never more than 2 leaves read.

### Browser (headless Chrome via `tests/e2e/cdp.mjs`, cold cache per action, 1280x900; Measured)

Site: `infra/pages/assemble.sh web data/site/2026-12-15-d19561ee-s50000-dirty <scratch>/site50 --noindex`, served by
`python3 infra/pages/serve.py <scratch>/site50 --port 8742`. I did not use `.claude/launch.json` (it serves
`data/_site_local`, which I did not overwrite) and I had no built-in browser tool in this session, so this is
headless Chrome, not the built-in browser. Bytes = `encodedDataLength` of same-origin `data/` requests.

| Action | Data files | Data bytes | Notes |
|---|---|---|---|
| Pool film page, Jaws 578 | 7 | 422,941 | manifest, films index + shard, genres, neighbours index + shard, cards (173,864) |
| Non-pool film page, 2856 | 4 | 101,519 | manifest, films index, genres, films shard. "Outside the analysed pool" shown |
| Empty-overview non-pool film, 183960 | 4 | 101,519 | "No synopsis is published for this film."; no "Investigate this synopsis" button |
| Explore page load (pool wall) | 22 | 1,925,281 | cards 173,864 + 18 films shards for poster paths of visible tiles |
| Title keystrokes "j", "ja" | 0 | 0 | "ja": "Type at least 3 letters or digits" |
| Title keystroke "jaw" | 2 + 5 | 67,494 + 499,870 | titles index 1,738 + 1 leaf 65,756; then 5 films shards for posters of the visible results |
| Title keystroke "jaws" | 0 | 0 | leaf cached; Jaws ranked first |
| Synopsis search "shark beach town" | 12 | 625,672 | bm25 index, docs 148,367, 3 term shards; films index + 4 films shards for the 4 rows on screen |
| ... then scroll to the bottom | +4 | +394,532 | rows passed over by the jump stay "Loading film details…" (12) until seen |

Console and exceptions: empty in every action (also on `#/compare/2856`, `#/compare/578/2856`,
`#/compare/text/2856?...`). No request failed. Poster requests to image.tmdb.org: no console entries here (posters
are still Unverified on this network).

Schema 1 regression (s5000 clean build `8150f71e`, same script, port 8743): Jaws 7 files / 107,187 B; synopsis search
50 files / 269,692 B (unchanged path: cards + all row shards); title search from cards; console empty.

## Outstanding issues

1. **Posters need a films shard each.** On schema 2, any tile without a known `p` (Explore wall, title results,
   neighbour rows) costs one ~100 KB films shard. Measured: Explore first screen 1.93 MB; title keystroke "jaw"
   0.07 MB for the lookup but 0.57 MB with posters. Lazy + 400 ms settle limits it but does not fix it. This is
   P2A-07 decision B: a small labels family with `t, y, l, p` would cut it. Not created (out of scope).
2. **Cards on the pool film page** (173,864 B here, ≈ 4.2 MB at full scale, Estimate by 07) and on the Explore wall:
   C12, unchanged.
3. **BM25 docs file** (148,367 B here, ≈ 3.6 MB at full, Estimate by 07): proposal A, unchanged.
4. Timing mark `sf:bm25-snippets` fires right after the titles on schema 2 (no snippets in the search itself);
   09 should time row fill separately.
5. Filters and sort on schema-2 results need a click that loads all 20 records (≤ ~20 shards).
6. A withheld overview (denied string) shows the same "No synopsis is published" text as a missing one.
7. Title-search ranking is my choice (exact, title prefix, article-stripped prefix, newest first); not reviewed by
   06/01. "jaw" lists "Jaws vs. the Meg" (2023) before "Jaws" (1975).
8. New copy strings (pool note, pool rule, title messages) need 06's wording review before any deploy.
9. Browser ICU vs the golden file is untested (only Node's ICU). The built-in browser check is still to do.

## Completed / Pending / Blocked

- **Completed:** all four reader points; non-pool and empty-overview pages; title index search with golden tests;
  lazy BM25 rows; schema 1 unchanged; 986 + 14 tests pass; headless-browser check with bytes per action; §2.4a.
- **Pending:** 00 or 09 re-check in the built-in browser; 06 wording review; decisions B, A, C12; 09 timings.
- **Blocked:** none. (`check_site.py` on a schema-2 site still needs 10's config change and a clean build; not mine.)

## Dependencies

07 (schema 2 contract, golden file), 10 (`supported_schema = [1, 2]` and `[fields] titles` in `config/site.toml`),
00 (decision B), 06 (wording).

## wsrv.nl fallback (2026-12-23)

**Objective.** Owner decision 2026-12-23: posters stay on image.tmdb.org; wsrv.nl is a fallback used only after a TMDB
load fails, as in the owner's cinematic-universe site.

**Files inspected (read-only).** `../cinematic-universe/site/assets/js/data.js` (`posterURL`, `posterProxyURL`,
`posterFallbackAttr`), `../cinematic-universe/site/assets/js/main.js` (`_bindPosters` error handler); `web/js/util.js`,
`web/ui/components.js`, `web/ui/data.js`, `web/test/run.mjs`, `web/ui/test/ui.test.mjs`.

**Findings.** The precedent builds `https://wsrv.nl/?url=` + `encodeURIComponent("image.tmdb.org/t/p/<size><path>")`,
with no scheme inside `url=`, and keeps a session flag (`sessionStorage`) after the first failure. Copied that form.

**Files modified.** `web/js/util.js` (`POSTER_FALLBACK_BASE`, `posterFallbackUrl`, `createPosterSource`,
`posterSource`); `web/ui/data.js` (`posterUrl` replaced by `posterPathFor`, returns the validated path);
`web/ui/components.js` (`poster()`: TMDB first, on error one retry via wsrv.nl, then remove the img and keep the title
card); privacy notice text in `web/index.html`, `web/ui/copy.js`, `web/js/strings.js`, `web/ui/views/read.js` (now
names wsrv.nl, which sees the IP when used); `web/test/run.mjs`; `docs/architecture/frontend.md` §4.5.

**Example (Measured by the test).** `/gix9thDBXfjJ8M7rYbihqbQGBcP.jpg` at w342 ->
`https://wsrv.nl/?url=image.tmdb.org%2Ft%2Fp%2Fw342%2Fgix9thDBXfjJ8M7rYbihqbQGBcP.jpg`.

**Tests.** New block 3c2 in `web/test/run.mjs`: URL form and encoding, decode round-trip, 17 invalid paths/sizes
rejected, TMDB first, switch on first TMDB error, session flag set and read back, later posters straight to wsrv.nl,
double failure returns nothing (img removed), unknown failed URL not retried, storage that throws or is missing,
one shared instance; source checks that `poster()` uses `posterSource().next` and only util.js builds the URL. The CSP
test now accepts `img-src` with or without `https://wsrv.nl` (10 owns the change). The footer notice test checks
the new text.
- `node web/test/run.mjs`: 1036 passed, 0 failed (was 986 before this change).
- `node --test web/ui/test/ui.test.mjs`: 14 pass, 0 fail.

**Outstanding.** No DOM test of `poster()` itself (Node has no DOM here); behaviour is covered by the pure
`createPosterSource` tests plus source checks. Not checked in a browser: until 10 adds `https://wsrv.nl` to
`img-src`, the fallback is blocked by CSP and the title card shows. Zscaler blocks image.tmdb.org on this network, so
a browser check here would exercise the fallback path; whether wsrv.nl is reachable here is Unverified.

- **Completed:** fallback URL builder, session switch, component wiring, notices, tests, frontend.md §4.5.
- **Pending:** browser check after 10's CSP change; 06 review of the three notice strings; 10 to add wsrv.nl to
  `licensing.md` / `deployment.md` privacy notes.
- **Blocked:** none.

## Poster timeout (2026-12-23)

**Objective.** Owner decision 2026-12-23: switch a slow TMDB poster to wsrv.nl after a timer; switch the whole session
only on evidence (a real TMDB error, or 2 consecutive TMDB timeouts).

**Files modified.** `web/js/util.js` (`POSTER_TIMEOUT_MS = 4000`, `POSTER_TIMEOUTS_TO_SWITCH = 2`,
`createPosterSource(storage, { timeoutMs, setTimer, clearTimer })` with a per-image `load(p, size, sink)` state
machine: `start`, `loaded`, `failed`, `dispose`); `web/ui/components.js` (`poster()` feeds load/error events into the
state machine and starts the timer via `whenVisible(img, ...)`, not at creation); `web/test/run.mjs`;
`docs/architecture/frontend.md` §4.5.

**Tests (Measured).** New tests in block 3c2 with a fake clock and fake img sinks: timer not armed at creation;
timeout switches one image; one timeout does not set the flag; two consecutive do; a TMDB success in between resets
the count; real TMDB error sets the flag; wsrv.nl failure removes the img and `next()` gives null; timer cleared on
load, error and dispose; img gone when the timer fires is not counted; late TMDB load/error after the switch ignored;
no timer for wsrv.nl loads; one real-`setTimeout` check. Source check on `components.js` wiring.
- `node web/test/run.mjs`: 1062 passed, 0 failed (was 1036).
- `node --test web/ui/test/ui.test.mjs`: 14 pass, 0 fail.

**Outstanding.** No browser check: image.tmdb.org returns 403 through Zscaler here, so only the error path (not the
timeout path) could be exercised on this network. Lazy-load start is approximated by "within 300 px of the viewport";
browsers start lazy requests at that distance or earlier (Unverified per browser), so the timer may start slightly
after the request, never before it is near the screen.

- **Completed:** timer, evidence-based session switch, wiring, tests, frontend.md §4.5.
- **Pending:** browser check on a network that reaches image.tmdb.org (slow-network emulation).
- **Blocked:** none.

## P2B poster proxy flag (2026-12-23)

Objective: owner decision 2026-12-23. wsrv.nl fallback behind a build-time flag, off everywhere; no wsrv.nl URL
generated or requested when off; wsrv.nl out of the CSP; timer works without the proxy; tests. Then 06's P2B wording
review (`docs/research/evidence/P2B_UI_WORDING_REVIEW.md`, M1-M3, S1-S9, accepted by 00). Nothing committed. No
git command that changes files was run.

### Flag
- `web/js/poster-proxy.js` (new): `export const POSTER_PROXY_ENABLED = false;` (one line, one assignment), plus
  the isolated proxy code (`POSTER_PROXY_BASE`, `proxyPosterUrl`). It is the only shipped file that names wsrv.nl.
  `util.js` imports it (only importer) and re-exports the flag.
- `web/js/util.js`: `createPosterSource(storage, opts)` takes the flag as default; `opts.proxy` is a test-only
  override that shipped code never passes (checked by a source scan). Flag off: `src` is always TMDB, `next` is
  always null, no session switch, no timeout count, sessionStorage never touched; `posterSource()` reads
  sessionStorage only when the flag is on. `POSTER_FALLBACK_BASE` removed (now `POSTER_PROXY_BASE` in poster-proxy.js).
- Enabling needs a source edit of that line, a CSP edit, 10's `config/site.toml` `[features] poster_proxy = true`
  with an owner approval date, and new notices reviewed by 06 (frontend.md §4.5). Note for 10: `config/site.toml`
  says the flag is in `web/js/util.js`; it is in `web/js/poster-proxy.js` (util.js only re-exports it, no assignment).
- `web/index.html:7` CSP `img-src 'self' https://image.tmdb.org`.

### Timer, flag off
- Timeout (4,000 ms after the lazy img nears the viewport): state `slow`, src unchanged, title card stays (img
  opacity 0); late TMDB load -> `done` (fades in); TMDB error -> `gone` (img removed, card stays). Timer cleared on
  load, error, dispose, or img no longer in the page.
- Observable: `data-poster-state` on the `.poster` box (`tmdb` / `slow` / `done` / `gone`; `fallback` only with the
  flag on) and User Timing mark `sf:poster-timeout` with `detail {path, size}` (`web/ui/components.js`).
- Headless Chrome 159 via `tests/e2e/cdp.mjs` (Measured; not the built-in browser). Site:
  `infra/pages/assemble.sh web data/site/2026-12-15-d19561ee-s50000-dirty <scratch>/site50 --noindex`, served by
  `infra/pages/serve.py` on port 8761, page `#/film/578`, TMDB requests held with CDP `Fetch.enable`:
  - held then fulfilled: initial `tmdb`; after 5 s `slow`, one mark `{"path":"/lxM6kqilAdpdhqUl2biYp5frUxE.jpg","size":"w500"}`,
    img opacity 0; after release `done`, img `.ready`.
  - held then failed: `tmdb` -> `slow` -> `gone`, img removed, title cards present.
  - Both runs: 0 wsrv requests, 0 exceptions, 0 console errors.

### 06 P2B wording (final text; line numbers in the current working tree)
- M1 `web/index.html:46` and `web/ui/copy.js:164` (`footPosters`): "Posters load directly from TMDB's image server,
  which receives your IP address and the addresses of the posters shown. Posters remain © their rights holders."
  `web/js/strings.js:77` (`posterNotice`): same first sentence. `web/ui/views/read.js:45` (About, Privacy): "This
  site is hosted on GitHub Pages. GitHub receives your IP address and the files your browser requests, as for any
  website. Posters load directly from TMDB's image servers, which receive your IP address, your browser type and the
  poster addresses, so they can tell which films you looked at. No referrer is sent. If a poster does not load, a
  title card is shown instead." (06 text, unchanged.)
- M2 `web/ui/views/read.js:50`: "Films in the analysed pool were indexed two ways. Keyword search (BM25) rewards rare
  words that two synopses share. Search by meaning (a local embedding model) finds synopses that say similar things
  in different words. The two rankings are merged into each pool film's similar-films list, and each film in it is
  marked with how it was found. Films outside the pool have no such list." `web/ui/views/home.js:139`: "Candidates
  come from two searches run offline over the synopses of the analysed pool: shared words (BM25) and similar meaning
  (a local embedding model). In your browser, keyword search runs live on your own text."
- M3 `web/ui/views/read.js:33`: "... It finds films whose synopses share words or describe similar things, and shows
  the evidence: the shared words, quoted from both synopses, the documented facts, and what the data cannot show."
- S1 `web/ui/copy.js:39`: "Your text is not sent to any server. The search runs in this browser on index files
  downloaded from this site." `read.js:40`: "... No model runs on a server, and the text you type is not sent
  anywhere." `read.js:44` appended: "The text stays in your browser history, and a link you copy contains it.
  Searching downloads index files whose names depend on your words, so the host's logs could show roughly which
  words or title letters were searched, never the text itself."
- S2 `copy.js:81`: "This film is outside the analysed pool, so only its TMDB record is shown. It has no similar-films
  list and is not in any other film's list. Keyword search can still find it if its synopsis has 40 characters or
  more. This is a data rule, not a finding about the film."
- S3 `copy.js:82`: "The pool holds films with a recorded runtime over 40 minutes and a TMDB synopsis of at least 150
  characters. Films tagged Documentary on TMDB, concert, stand-up and similar recordings, duplicates and boilerplate
  synopses are left out."
- S4 (counts from the manifest, not hard-coded) `copy.js:15` `testBuild`: "Test build: N films, a sample of the
  catalogue. Similar-films lists are computed among the analysed pool of this sample only." `read.js:23-27,71`:
  schema >= 2 with `counts.pool_films`: "This build is a sample of 50,000 films. Similar-films lists cover the 11,485
  films of the analysed pool and are computed among them only." (schema 1 keeps "...; lists are computed among them
  only."). `home.js:176-185`: schema >= 2 appends " Similar-films lists cover the 11,485 films of the analysed pool."
- S5 `web/ui/views/investigate.js:59`: "Struck words appear in no indexed synopsis of this build." `copy.js:47`: "No
  indexed synopsis in this build shares these words. That does not mean no similar film exists: keyword search only
  finds shared words, and synopses under 40 characters are not indexed."
- S6 `copy.js:155`: "No title in this build starts with these letters. Search matches the start of a title or original
  title, also with a leading article such as 'The', 'A', 'Le' or 'Der' skipped." Differs from 06's text: the
  manifest's article list has 22 entries in several languages (the, a, an, le, la, les, l, el, los, las, der, die,
  das, il, lo, gli, un, una, une, o, os, as; `v2/titles/index.*.json` of the s50000 build), so I named two non-English
  ones. 06 to re-review.
- S7 `copy.js:99`: `dense_dna` "In the analysed pool: similar-films list, keyword and meaning search. Story DNA
  planned, not yet extracted."; `dense` "In the analysed pool: similar-films list, keyword and meaning search".
- S8 `copy.js:170`: "Strong similarity plus a documented external link, such as a remake link recorded in Wikidata
  or a cited statement. Never from text alone."
- S9 `copy.js:84`: "Title search, and keyword search on English words (outside the analysed pool)".
- Optional items (cost note on "Load details", UTF-16 count) not done.

### Tests (Measured)
- `node web/test/run.mjs` -> 1088 passed, 0 failed (was 1062 before this work, per 06's review run). New: flag value
  and single assignment; shipped-file scan (only `js/poster-proxy.js` names wsrv; no other assignment; only util.js
  imports it; no `opts` passed to `createPosterSource`); default source over 8 paths x 6 sizes x 11 event sequences x
  3 storages (incl. a stored `sf-poster-fallback=1`) produces no proxy URL, never switches, never touches storage;
  flag off: TMDB load, error keeps card, timeout -> slow, late load, error after slow, many timeouts switch nothing,
  cleared on load/error/dispose/detach, real setTimeout path; flag forced on: the earlier fallback tests; CSP
  exactly `'self' https://image.tmdb.org`; footer/notice/About texts (06 M1) and pins for M2, M3, S4.
- `node --test web/ui/test/ui.test.mjs` -> 14 pass, 0 fail.

### Outstanding / dependencies
- 06: re-review the strings above (S6 differs from the proposed text).
- 10: `config/site.toml` comment names `web/js/util.js` as the flag location; it is `web/js/poster-proxy.js`.
  `check_site.py` must allow the string "wsrv.nl" inside that JS file (it only checks CSP and the assignment, per
  the config comment). Measured: 10's current working-tree `check_site.py` on the assembled scratch site gives 1
  error, the known dirty build id; no CSP, proxy or flag error.
- 10: `deployment.md` §9a/§6 and `licensing.md` still describe wsrv.nl as active (10 owns them).
- Not checked: built-in browser, real TMDB loads on another network.

Completed: flag, isolation, CSP, timer state + mark, tests, frontend.md §4.5, 06 M1-M3 and S1-S9.
Pending: 06 re-review; 10 checker/config alignment. Blocked: none.
