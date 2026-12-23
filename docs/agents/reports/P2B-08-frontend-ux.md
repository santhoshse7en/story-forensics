# P2B-08 frontend-ux: reader for the P2B data formats, N1 wording, phone fixes

Date: 2026-12-23. Agent: 08 frontend-ux. Phase P2B. Nothing committed or pushed. No downloads.

## Objective

1. Read bm25 format 2 (postings carry tmdb_id gap, tf, dl; no docs file) and reproduce 03's golden files.
2. Read the new kinds `labels` (format 1) and `poollabels` (format 1).
3. Drop the `cards` reads for schema 2 (`web/ui/data.js` `cards()`, worker `loadCards`); use labels and titles.
4. Keep schema 1 (proof-s5000) builds working.
5. Apply 06's N1 fix.
6. Keep the poster proxy flag off.
7. Phone-profile fixes for 09's P2A failures, measured before and after.

Contract: `docs/architecture/backend.md` §2.9 and the addendum in `docs/agents/reports/P2B-07-backend-architect.md`.
07's Python reader `src/storyforensics/export/reader.py` was read, not edited.

## Files modified (all in `web/`, plus my docs)

| File | Change |
|---|---|
| `web/js/engine/binfmt.js` | `parseTermShard` reads format 2: three columns (tmdb_id gaps, u8 tf, varint dl); rejects a zero gap after the first id, a truncated file, and bytes after the last term. Format 1 unchanged. |
| `web/js/engine/bm25.js` | New `scoreBm25Ids` for format 2: same formula, same sorted term order, same tie rule (score desc, tmdb_id asc). |
| `web/js/engine/store.js` | `MAX_FORMAT` bm25 2, labels 1, poollabels 1. Schema 2 needs films, neighbours, bm25, titles, and labels or cards. New: `labelShard`, `labelOf`, `labelsFor`, `labelsPage`, `hasLabels`, `neighbourTitleKind`, `buildLabelShard`, `labelRow`. `bm25Search` reads no docs file for format 2 and checks that the shard format matches the index. |
| `web/js/engine/search.js` | `withLabels`. `bm25Progressive` on labels builds: ranked ids first, then labels shards in two waves (shards of the top 4 rows, then the rest), `onLabels` per shard. |
| `web/js/engine/pages.js` | `filmPage`: neighbour titles from poollabels (else labels, else cards). `titleLimit` option. The neighbours index and title-kind index are requested together with the record. New `titleNeighbourRows`. |
| `web/js/worker.js` | `loadCards` removed. `labels` progress stage. New `warm` message (reads kind indexes ahead of the first query). |
| `web/ui/data.js` | `cards()` and the raw-manifest fetch removed. The manifest and film pages are read by a main-thread `Store`. The worker starts on the first search or when a search view warms it. New: `labelRecord`, `wallSource`, `titleNeighbours`, `warmWorker`, `prefetchRoute`, `NB_TITLED = 10`. Posters with no known path read the labels row, not the films record. |
| `web/ui/app.js` | Calls `prefetchRoute(path)` before loading the view module. |
| `web/ui/views/investigate.js` | N1 fix. Rows are titled from labels as each shard arrives. A row's films record (snippet, director) is read once the row has labels and is near the screen. Filters work once every row has labels. Warms the worker with the bm25 and labels indexes. |
| `web/ui/views/explore.js` | Labels wall: labels shard k is page k (its pool films); "Show more films" reads the next shard; filters and sorting apply to the loaded pages. Schema 1 and 2.8 builds still use cards. |
| `web/ui/views/film.js` | "Show more" titles rows 11-50 before adding them. |
| `web/ui/views/compare.js` | The pick list titles the 24 neighbours it shows. Warms the worker for title search. |
| `web/ui/views/home.js` | The worker starts when the home search box is first focused. |
| `web/ui/copy.js` | New strings (listed below). |
| `web/index.html` | 19 `modulepreload` links: the static module graph of `ui/app.js` and of the landing view. The CSP is unchanged. |
| `web/test/run.mjs` | Tests for all of the above (below). |
| `docs/architecture/frontend.md` | New §2.4b (P2B reading rules); header note. |

Unchanged: `web/js/poster-proxy.js` (`POSTER_PROXY_ENABLED = false`, line 14). CSP `img-src 'self' https://image.tmdb.org`.
No wsrv.nl. Not touched: `infra/`, `config/`, `src/`, `tests/`, `PROJECT_STATUS.md`, `data/` (builds read only).

## Tests (Measured)

Commands, run from `web/`:

```
node test/run.mjs                      # newest build per slice: 39136e2a-s5000 (schema 1), 8f9d318f-s50000, 1ab339b2-s50000 (2026-12-22)
node test/run.mjs ../data/site/<build>  # one build
node --test ui/test/ui.test.mjs
```

| Run | Result |
|---|---|
| `node test/run.mjs` (default: 3 builds) | **1227 passed, 0 failed** (was 1088) |
| `node --test ui/test/ui.test.mjs` | **14 pass, 0 fail** |
| `node test/run.mjs ../data/site/2026-12-15-8150f71e-s5000` (schema 1, clean) | 1049 passed, 0 failed |
| `node test/run.mjs ../data/site/2026-12-15-d19561ee-s50000-dirty` (P2A 2.8: cards, bm25 format 1) | 1060 passed, 0 failed |
| `node test/run.mjs ../data/site/2026-12-15-c8467f76-s50000-dirty` (interim P2B: labels, no poollabels) | 1077 passed, 0 failed |

New tests:
- Synthetic format 2 term shard (raw and gzip): ids from gaps, tf column, dl column. A format-1 reader rejects it. Trailing bytes, truncation and a zero gap are rejected.
- `scoreBm25Ids` on format 2 postings gives the same output as `scoreBm25` on the same format 1 postings, bit for bit (scores, order, matched terms). Ties are broken by tmdb_id ascending.
- Label shards: column alignment, missing `p` column rejected, null year and poster, pool flag from `pool_tiers`, poollabels rows have no `p` and no `tr`.
- Manifest: bm25 2 accepted and 3 rejected. A 2.9 manifest (no cards) is accepted. Schema 2 with neither labels nor cards is rejected. Labels or poollabels format 2 is rejected.
- Real 2.9 builds, labels: every film once, in shard `id mod shards`, sorted. Pool count = `pool_films`. t, y, l, p, tr and the pool flag equal the films records (4 whole films shards). Wall page 0 holds the pool films of shard 0. Poollabels count = pool films.
- Jaws (578) film page reads poollabels only: one file per shard, no labels file. All 50 neighbour t / y / l equal the films records. With `titleLimit: 10`, only the shards of the first 10 rows are read. `titleNeighbourRows` then gives the same titles as a full page.
- Search on labels builds: one labels event per shard, after the head, covering every row. Final rows carry t / y / l / p / pool equal to the films records, and no `x`. Files read are exactly the manifest, the bm25 index, the query's term shards, the labels index and the labels shards of the rows, each once. No films and no docs file.
- Non-pool film page: no neighbours, cards or poollabels shard; at most 5 files after the manifest. Two ~1 KB indexes are now prefetched.
- The `modulepreload` list in `index.html` equals the static import graph of `ui/app.js` + `ui/views/home.js`.
- 10's checker on an assembled copy (`bash infra/pages/assemble.sh web data/site/2026-12-22-1ab339b2-s50000-dirty <scratch>/asm --noindex`, then `python3 infra/pages/check_site.py <scratch>/asm`) reports one error: `build_id missing or dirty`. This is the known `-dirty` build id. 0 warnings.

## Golden results per build (Measured, `node test/run.mjs`)

Each query is checked on: tokens, the top 5 ids in order, scores within `score_tolerance`, the 6th score, and `n_scored`.

| Build | Golden file | bm25 format | Pass | Max abs score diff (tolerance 1e-6) |
|---|---|---|---|---|
| 2026-12-22-1ab339b2-s50000-dirty | bm25_proof_s50000_2026_12_22.json | 2 | **10/10** | 4.82e-7 |
| 2026-12-15-8f9d318f-s50000-dirty | bm25_proof_s50000.json | 2 | **10/10** | 4.98e-7 |
| 2026-12-15-c8467f76-s50000-dirty | bm25_proof_s50000.json | 2 | 10/10 | 4.98e-7 |
| 2026-12-15-d19561ee-s50000-dirty | bm25_proof_s50000.json | 1 | 10/10 | 4.98e-7 |
| 2026-12-15-39136e2a-s5000-dirty (schema 1) | bm25_proof_s5000.json | 1 | 10/10 | 4.89e-7 |
| 2026-12-15-8150f71e-s5000 (schema 1) | bm25_proof_s5000.json | 1 | 10/10 | 4.89e-7 |

Through the UI in headless Chrome (09's harness, `bm25-cold`, build 1ab339b2): golden top 5 **10/10** on `none`, `lan4g` and `slow4g`.

## Browser checks (Measured)

Headless Chrome via 09's `tests/e2e/cdp.mjs`. Local server: `python3 infra/pages/serve.py <scratch>/site22 --port 8761 --quiet`.
`site22` = symlinks to `web/` + `data -> data/site/2026-12-22-1ab339b2-s50000-dirty`. I stopped this server at the end.

- Unthrottled (`node tests/e2e/p2a_50k.mjs film|explore|bm25-cold|landing ... none`). Jaws page: 10 rows. 2856 is labelled outside the pool. Explore: the first page needs 1 labels shard (21,743 B) + its index (2,115 B). In P2A, 09 measured a 173,864 B cards file here, but on a different build and reader. Console 0 in every scenario.
- Flow checks with a scratch script (not in the repo):
  - Film 578: "Show more" gives 50 titled rows, 0 untitled.
  - `#/compare/578`: 24 picks, all titled. A title search for "godfather" finds The Godfather.
  - `#/compare/578/9360` renders.
  - Explore: next pages load. Count texts: "148 of the 11,472 films in the analysed pool loaded"; with a language filter, "13 of 148 loaded films match. The analysed pool has 11,472."
  - Search for the shark query: 20 rows titled, 15 marked outside the pool, filters shown, 3 snippets loaded near the screen.
  - Console empty.
- Posters: every TMDB poster request fails on this network (Zscaler), as before. A real-poster check needs another network (Unverified).

## Phone-profile fixes (Measured, emulated; not real phones)

Setup is 09's harness `tests/e2e/p2a_50k.mjs`, unchanged, on build 1ab339b2 at 1280x900. `slow4g` = 1.44 Mbit/s, 562.5 ms, CPU 4x. `lan4g` = 10 Mbit/s, 80 ms, CPU 4x.

"Before" is this reader with no phone fixes, on the same build. 09's P2A numbers used another build and reader, so they are not compared here. n = runs; for bm25, n = 28 queries with results (one pass over 10 golden + 20 extra queries).

Fixes, in the order they were made:
1. `modulepreload` for the page's static module graph. Before: 6 import levels at one round trip each.
2. Film pages and the manifest are read on the main thread. The worker no longer starts on pages that do not search.
3. The neighbours and poollabels indexes are fetched with the film record.
4. Only the 10 shown neighbours are titled.
5. Search: the labels of the top 4 rows load first. Films-shard snippets wait for a row's labels.
6. The search page reads the bm25 and labels indexes when it opens.
7. `app.js` starts a film route's data before the view module loads.
8. The landing view's modules are preloaded too.

| Measure (`slow4g`) | Target (09) | Before | After 1-5 | After 1-7 | Final (1-8) |
|---|---|---|---|---|---|
| Landing: search box usable, median (n=3) | ≤ 5 s | 5,985 ms | 5,238 | (not re-run) | **4,218 ms: pass** |
| Pool film Jaws 578: 10th neighbour row, median (n=3) | ≤ 2 s | 14,477 ms | 9,939 | 9,198 | **9,181 ms: fail** |
| Jaws data: requests / bytes | | 27 / 455,082 B | 15 / 331,940 | 15 / 331,940 | 15 / 331,940 B |
| Non-pool film 2856: title, median (n=3) | | not measured | 7,000 | 6,247 | 6,254 ms |
| Search: row 1 titled, median / p95 (n=28) | p95 ≤ 4 s | 4,882 / 7,166 ms | 4,235 / 5,179 | 3,067 / 4,020 | **3,051 / 3,983 ms: pass, by 17 ms** |
| Search: rows 1-10 titled, median / p95 | | 6,307 / 7,166 ms | 5,649 / 6,663 | 4,487 / 5,522 | 4,472 / 5,466 ms |
| Search: ranked list shown, median / p95 | | 2,567 / 3,580 ms | 2,571 / 3,518 | 1,978 / 2,943 | 1,980 / 2,936 ms |
| Explore: first tile, median (n=2) | | not measured | | | 5,889 ms |

Laptop (`lan4g`, final code):
- Landing ready: 635 ms (target 2.5 s, pass).
- Jaws 10th neighbour: **1,422 ms (target 1 s, fail)**.
- 2856 title: 975 ms.
- Search row 1 titled: 473 / 619 ms (median / p95). Rows 1-10: 684 / 829 ms. Target 2.5 s, pass.
- Title search, cold: 235 / 243 ms (target 1 s, pass). 2 leaves per lookup, 0 films shards after idle.

Font-preload experiment: I removed the two font preloads, ran landing at `slow4g` (n=3) and put them back. Ready was 5,468 ms against 5,238 ms with them, so no gain.

Why the film page still fails, from the `slow4g` waterfall (scratch script on `cdp.mjs`):
- The shell (HTML, CSS, fonts, JS ≈ 360 KB) arrives at about 3.9 s.
- Then the data reads run in a chain: films shard (105 KB, about 1.1 s), then neighbours shard (137 KB, about 1.3 s), then poollabels shards (8 files).
- The local server is HTTP/1.1. Its 6-connection limit splits the 8 poollabels files into 2 waves. GitHub Pages uses HTTP/2, so this part is a local artifact (Estimate; 09 should measure on Pages).
- 2 s from navigation is below the bandwidth floor of the shell plus the 242 KB record and list. No reader change can reach it. A faster path would need a smaller neighbours shard, the pool flag before the films record (for example in the URL from a list), or a service worker cache. These are 07/00 decisions.
- Worker module requests show as 129-byte revalidations on the local server. Pages sends `max-age=600`, so this may differ there (Unverified).

## New user-visible strings for 06 review

| Key / place | Text |
|---|---|
| `copy.js` `labelRowsNote` (search toolbar while titles load) | "Titles load first. Each synopsis loads when its row comes into view." |
| `copy.js` `exploreLedePages` (Explore lede, labels builds) | "Browse the {pool} films of the analysed pool, a page at a time. Filters and sorting apply to the pages loaded so far. Find any of the {all} films in this build by title." |
| `copy.js` `exploreCountLoaded` (Explore status, no filter) | "{loaded} of the {pool} films in the analysed pool loaded" |
| `copy.js` `exploreCountLoaded` (Explore status, filtered) | "{match} of {loaded} loaded films match. The analysed pool has {pool}." |
| `investigate.js:56` (N1, screen-reader text) | " (in no indexed synopsis)": 06's exact text |

Strings that now appear in new places, with unchanged wording: "Outside the analysed pool" shows on search rows as soon as their labels arrive. Before, it showed only after the row's films record loaded.

## Outstanding issues

- Film page phone and laptop targets fail (9.2 s and 1.4 s against 2 s and 1 s). See "Why" above. 00 and 07 need to decide on the data shape or the target.
- The search p95 of 3,983 ms passes by 17 ms. That is within run-to-run noise (n=28, 1 pass).
- All timings are emulated (`slow4g`, `lan4g`) on the M4 Pro over a local HTTP/1.1 server. They are not real phones or GitHub Pages. 09 should re-measure independently on the final 2026-12-22 build.
- The Explore wall shows the pool page by page. There is no ordering or filtering over the whole pool without a browse family (backend.md §2.9 note). The casebook-first sort only ranks films on the loaded pages.
- The film page renders nothing until the neighbour titles are in. Showing the header first would help perceived speed. Not done.
- A non-pool film page now reads 2 extra small files (neighbours and poollabels indexes, about 1.9 KB at 50K; about 10 KB for the poollabels index at full scale, Estimate from 07's 512 hashes). Each pool page saves 2 round trips in return.
- The landing view's modules (about 23 KB) are now preloaded on every route.
- `infra/pages/serve.py ... --port 8742` was not running when I started (my first `ps` showed no `serve.py`). I did not start or stop it. I used port 8761 and stopped it at the end.

## Dependencies

- 06: review the 4 new strings above. N1 is applied as written.
- 09: independent re-measure on 1ab339b2 with this reader (same harness; `ROW_LOADING` text unchanged). Measure on Pages (HTTP/2) if possible.
- 07 / 00: film page phone target (neighbours shard size, pool hint, or target change).
- 10: nothing needed. `check_site` accepts the new `index.html` (only the known `-dirty` error).

## Completed / Pending / Blocked

**Completed**
- bm25 format 2 reader. Golden 10/10 on both P2B 50K builds (2026-12-22 and 2026-12-15) and on all older builds.
- labels and poollabels readers. Neighbour rows read poollabels. Search rows, title-result posters, compare picks and the Explore wall read labels. Film header, snippet and director read films.
- No `cards` reads on schema-2 P2B builds. Schema 1 and P2A 2.8 builds still work.
- N1 wording fix.
- Poster proxy flag unchanged (off). CSP unchanged.
- Phone fixes, measured before and after. Landing and search titled-rows meet the emulated phone targets. The film page improved from 14.5 s to 9.2 s.
- Tests: web 1227 passed, UI 14 pass.

**Pending**
- 06 review of the new strings.
- 09 independent re-measure.
- 00/07 decision on the film page targets.
- Showing the film header before the neighbours (optional).

**Blocked**
- Real poster loading check: Zscaler blocks image.tmdb.org here.
- Real-phone timings: no reference phone named (owner question 6).

# Addendum 2026-12-23: 06 review §7 fixes (U1, U2, U3) and the Explore race

**Objective.** Apply U1-U3 from `docs/research/evidence/P2B_UI_WORDING_REVIEW.md` §7 and stop a late Explore page from replacing title results.

**What changed**
- U1: `exploreLedePages` and `exploreLedePool` use 06's text.
- U2: words in `res.failed` are not struck. `res.failed` holds query terms from the same tokenizer as the word list, so they compare directly.
- U3: `withLabels` sets `labelFailed: true` on rows whose label shard failed. Film rows and compare picks then show "Film {id}" and "Details did not load.". A record that really lacks a year or language still says "not recorded".
  - `labelsFor` now counts a 404 as a failed shard. Before, one missing shard replaced the whole film page with an error. `labelShard` has already refetched the manifest and retried by then.
  - Retry: film rows have "Try again". `titleNeighbourRows` reads failed rows again, so opening the compare list again retries too.
  - The title card on failed film rows, picks and search rows says "Film {id}", not "Untitled".
- Other label consumers: search rows were already right except for that "Untitled" card. Title results carry no labels. The Explore wall raises an error if a page fails. Home reads films records only. No change needed in those three.
- Explore: a page, a page error or the first load that arrives during a title search leaves the results alone. The page is kept for the wall. Changing a filter now drops title results still on their way (they used to replace the filtered wall). "Show more films" hides as soon as a title search starts.

**Tests (Measured).** `cd web && node test/run.mjs && node --test ui/test/ui.test.mjs`: 1236 passed, 0 failed; UI 21 pass, 0 fail. New: 9 checks in `web/test/run.mjs`; 7 UI tests, 6 of them rendering the real views and worker against a synthetic build with a small fake DOM (`web/ui/test/{views,fixture,fakedom}.mjs`, not deployed). All 7 UI tests fail on the code before this change. Removing each of the four Explore guards in turn makes the Explore test fail.

**Browser (Measured, headless Chrome, 1280 px, build `2026-12-22-1ab339b2-s50000-dirty`, local server on 8767 that can drop or hold a shard).** All checks passed with no page exceptions: film 578 normal, shard dropped, then "Try again"; film 47208 with a neighbour that has no year; picks normal and dropped; search with one term shard dropped; a search row with labels and films shards dropped; the race with "jaws" typed while page 2 was held.

**Not checked.** Phone width, screen reader, real network, posters (blocked here). In the browser: the filter-change race, the first-load race, a failed next page and a 404 shard (Node tests only).

**Outstanding**
- A failed poollabels *index* (not a shard) still gives the full-page error with "Try again".
- Seen, not changed: "1 words could not be searched (network)." has a wrong plural. Words typed while a search is running are struck when it finishes, although they were not in that search (from code, not reproduced). The title card on a search row still loading says "Untitled" for a moment.

**Completed:** U1, U2, U3, Explore race. **Pending:** 06 re-check of the strings. **Blocked:** none.

# Addendum 2026-12-23 (2): R1, R2 and an earlier neighbours request

**Objective.** Owner-approved: R1 and R2 from 06's review §8, and a faster film page. R3 is not approved and not done.

- **R1.** Only words that were in the search can be struck. Words typed while it runs stay plain.
- **R2.** "1 word could not be searched (network). Results may be incomplete." (plural unchanged for 2 or more).
- **Film page.** The neighbours shard is requested when the films shard's answer *begins*, not after it is read. If the record says the film is outside the pool, the request is cancelled.

**Can index data tell pool from non-pool?** No. The indexes hold only counts and tier names (`pool_records`, `pool_tiers`), no ids. The record decides.

**Before / after (Measured, `tests/e2e/p2a_50k.mjs film`, n=5 each, emulated, headless Chrome, local HTTP/1.1).** Data `2026-12-22-119f20bf-s50000-dirty`; before = web/ at 29f7fe5. Median (min-max) ms. Jaws 578 = 10th neighbour row; 2856 = "Outside the analysed pool" shown.

| Profile, film | Before | After (chosen) | Tried: request at once |
|---|---:|---:|---:|
| slow4g, 578 (pool) | 9,147 (9,146-9,170) | **8,590** (8,548-8,607) | 8,573 (8,536-8,580) |
| slow4g, 2856 (non-pool) | 6,245 (6,222-6,247) | **6,241** (6,213-6,249) | 6,773 (6,764-6,782) |
| lan4g, 578 (pool) | 1,428 (1,419-1,443) | **1,328** (1,317-1,329) | 1,327 (1,317-1,332) |
| lan4g, 2856 (non-pool) | 967 (946-981) | **965** (947-979) | 1,034 (1,005-1,039) |

**Trade-off.** Requesting at once is no faster for pool films (17 ms and 2 ms, within noise) and slows non-pool films by about 530 ms and 70 ms, because the two shards share the connection. Waiting for the answer to begin saves about 560 ms and 100 ms on pool films with no measurable cost to non-pool films. The 1.2 s estimate was not reached by either. **Jaws still misses both targets** (2,000 ms phone, 1,000 ms laptop).

Costs: 2.7 KB more JavaScript (raw, about 15 ms on slow4g), and one more request per non-pool page, normally cancelled. On a fast connection the whole shard (~137 KB) can arrive before it is cancelled. The harness does not count bytes of cancelled requests, so that waste is not in its byte totals.

Machine load (1 min) at the start of each run: slow4g 2.7, 10.8, 5.4; lan4g 2.1, 1.9, 1.6 (before, after, at once). Runs were sequential, no tests alongside. The slow4g "after" run started under the highest load.

**Failure behaviour.** A failed, slow or 404 early request on a non-pool page is ignored: no error, no wait, no manifest refetch. On a pool page a failed early request is dropped and the shard is read again with the usual retries, 404 rule and error state. Two pages sharing one shard (compare) cannot cancel each other's request. The real-build test that a non-pool page reads at most 5 files and no neighbours shard is unchanged and passes, but its fetcher does not signal the start of an answer, so it covers the old path only. In a browser a non-pool page can now start one neighbours request; the new tests cover that.

**Tests (Measured).** Web 1248 passed, 0 failed (12 new). UI 22 pass, 0 fail (1 new, covers R1 and R2; each part failed before its fix).

**Browser (Measured, headless, port 8774).** Film 2856 with the neighbours shard normal, dropped, and 4 s slow; film 578 with it dropped, then "Try again"; compare 578/2856. No page exceptions.

**Not checked.** HTTP/2 or real GitHub Pages, real phones, Safari or Firefox, full-scale shard sizes, R1 and R2 in a real browser (Node view tests only).

**Completed:** R1, R2, earlier neighbours request. **Pending:** 06 re-check of R1/R2; 09 re-measure. **Blocked:** film page targets need a data-shape or target decision (00/07).
