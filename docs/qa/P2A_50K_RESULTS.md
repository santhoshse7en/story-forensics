# P2A: 50K build and live synthetic site, browser measurements

Owner: 09 qa-performance. Date: 2026-12-22 (runs 17:10-18:34Z). Nothing committed. `web/` and the builds were not
changed. All numbers are **Measured** unless labelled. Raw JSON is in the session scratchpad, not in git.

## Setup

- **Part A site:** `data/_site_s50000` (assembled; build `2026-12-15-d19561ee-s50000-dirty`, schema 2, 343 files,
  16 MB), served by `python3 infra/pages/serve.py data/_site_s50000 --port 8743 --quiet`. serve.py sends no gzip and
  `Cache-Control: no-cache`, so local bytes for JS/CSS are raw and repeat views revalidate. The 8742 preview server
  was not touched.
- **Part B site:** https://santhoshse7en.github.io/story-forensics/ = `pages-test` 736676e, build
  `2026-12-15-synth0001-s49328`: **50K-shape synthetic** (344 files), not the full E1 shape (00 confirmed the E1
  roll-forward failed). Its `web/` is the shell from `main` f2d58ba, not the current working tree (20 JS files on
  the landing page against 27 locally).
- **Machine and browser:** Apple M4 Pro, macOS 27.0, Google Chrome 159.0.8154.113 headless over CDP, Node 24.13.1.
  Viewport 1280x900. Every cold run is a new browser context (empty HTTP cache).
- **Network path:** Zscaler TLS inspection sits between this machine and GitHub (`curl -v` shows a Zscaler-issued
  certificate for `*.github.io`), so part B timings include the proxy. image.tmdb.org is blocked here, so every
  poster request fails and **poster loading is Unverified**.
- **Profiles** (as in P1S): `none` = the M4 unthrottled (best case, not a reference device); `lan4g` = §2.6 network
  profile (10 Mbit/s, 80 ms) + CPU 4x, used for **laptop** targets; `slow4g` = 1.44 Mbit/s, 562.5 ms + CPU 4x, used as
  the **phone** proxy (emulation, labelled). CPU throttling does not reach the worker (P1S), so throttled times
  understate CPU cost.

### Commands (repo root)

```sh
S=<scratch>; B=http://127.0.0.1:8743/; G='{"golden":"experiments/retrieval/p1s/golden/bm25_proof_s50000.json"}'
node tests/e2e/p2a_50k.mjs landing     $B $S/none_landing.json    none 20   # lan4g 10, slow4g 5
node tests/e2e/p2a_50k.mjs film        $B $S/none_film.json       none 10   # ids 578, 2856; lan4g 5, slow4g 5
node tests/e2e/p2a_50k.mjs explore     $B $S/none_explore.json    none 10   # lan4g 5, slow4g 3
node tests/e2e/p2a_50k.mjs title-cold  $B $S/none_titlecold.json  none 1    # 34 queries; slow4g '{"limit":12}'
node tests/e2e/p2a_50k.mjs title-typed $B $S/none_titletyped.json none 1    # lan4g '{"limit":12}'
node tests/e2e/p2a_50k.mjs bm25-cold   $B $S/none_bm25cold.json   none 3 "$G"   # lan4g, slow4g 1 rep
node tests/e2e/p2a_50k.mjs bm25-warm   $B $S/none_bm25warm.json   none 1 "$G"
L=https://santhoshse7en.github.io/story-forensics/
node tests/e2e/p2a_50k.mjs landing $L $S/live_landing.json none 2
node tests/e2e/p2a_50k.mjs explore $L $S/live_explore.json none 1
node tests/e2e/p2a_50k.mjs film    $L $S/live_film.json    none 1 '{"ids":[1000000000,1000014784]}'
node tests/e2e/p2a_50k.mjs title-cold $L $S/live_titlecold.json none 1 '{"titles":["synth zul zullowyn"]}'
node tests/e2e/p2a_50k.mjs bm25-cold  $L $S/live_bm25cold.json  none 1 '{"queries":["zullowyn gormigor kelvo"]}'
bash tests/e2e/p2a_live_curl.sh $L 3 > $S/live_curl.tsv    # 15 files x (new connection, reused h2) x 3 reps
```

Query sets (fixed, in `tests/e2e/p2a_50k.mjs`): 34 title queries (24 Latin incl. "the godf", "jaws", "half past";
10 non-Latin: ja, zh, ko, hi, ta, ru); synopsis = the 10 golden queries of `bm25_proof_s50000.json` (8 scoring, 2
expected-empty: Hindi text and stopwords) + 20 extra queries written by 09 (latency only, no expected top 5).
So 28 scoring queries per pass, 30 in total.

How times are taken: from navigation (`performance.now()`) for page loads; from `requestSubmit()` / the input
event for searches, measured in the page with a MutationObserver. Synopsis result rows on schema 2 fill only when
near the screen; the first screen holds 2 rows (rows are 267-386 px tall), so "top 10 titled" includes a scripted
scroll of up to 400 px every 10 ms until row 10 is titled. Bytes are `encodedDataLength` (wire).

## A. Local 50K build

### A1. Page loads, cold (median / p95)

| Page | Bytes at idle (wire) / requests | Data files / data bytes | `none` | `lan4g` | `slow4g` |
|---|---|---|---|---|---|
| Landing: search box usable | 550,002 / 42 (314-339 KB at ready) | 5 / 216,258 (2 films shards for casebook posters) | 29 / 32 ms (n=20) | 842 / 857 ms (n=10) | 5,467 / 5,479 ms (n=5) |
| Pool film, Jaws 578: title + 10 neighbours | 757,035 / 44 | 7 / 422,941 (cards 173,864; neighbours 136,968; films 105,628) | 51 / 64 ms | 1,772 / 1,777 ms | 11,810 / 11,820 ms |
| Non-pool film 2856 ("Outside the analysed pool" shown) | 435,613 / 41 | 4 / 101,519 | 41 / 48 ms | 1,221 / 1,246 ms | 8,326 / 8,334 ms |
| Explore first screen: first tile | 2,244,481 / 59 (477 KB at first tile) | 22 / 1,925,281 (cards 173,864 + **17 films shards 1,746,188 for 18 posters**) | 43 / 51 ms; settled 1,395 ms | 1,238 / 1,240 ms; settled 4,341 ms | 8,155 / 8,156 ms; settled 21,835 ms |

Data bytes per page equal 08's P2A-08 figures exactly (Jaws 7 / 422,941; 2856 4 / 101,519; Explore 22 / 1,925,281).
12 tiles are in view; 18 posters are requested (IntersectionObserver margin 300 px); all 18 fail here (Zscaler).

### A2. Title search (Explore box)

| Measure | `none` | `lan4g` | `slow4g` |
|---|---|---|---|
| Cold lookup, new context, Explore idle first (34 queries; slow4g first 12) | 49 / 70 ms | 277 / 306 ms | 1,528 / 1,538 ms |
| Bytes for the lookup | titles index 1,738 + 1 leaf ≈ 65.7 KB = 67,486 B, 2 files, every query | same | same |
| ... plus posters of the results (after 900 ms idle) | median 67 KB, p95 370 KB (0-6 films shards) | p95 686 KB | p95 992 KB |
| Typed keystrokes, one context, ≥ 3 chars (192 lookups / 78 on lan4g) | 0.9 / 13.3 ms | 1.9 / 149 ms | not run |
| ... keystrokes that need a new leaf | 13.4 / 24.6 ms (n=17) | 148 / 297 ms (n=10) | - |
| ... keystrokes from cached leaves | 0.9 / 2.2 ms | 1.5 / 3.9 ms | - |
| Typed session, 34 titles: total transfer | 7,261,893 B / 117 requests, of which **55 films shards = 5,597,842 B for posters**; titles 17 leaves 1,117,648 B | 5,291,685 B (12 titles) | - |

All 34 queries returned the expected film first or in the top 3 (e.g. "the godf" → The Godfather Part III, The
Godfather; "君の名は" → Your Name.; "दृश्यम्" → Drishyam; "Сталкер" → Stalker). No request failed, console empty.

### A3. BM25 synopsis search (workspace form)

Cold = new context per query (workspace loaded and idle first). `none`: 3 reps x 30 queries; others 1 x 30.
Times are over the 28 scoring queries.

| Measure (median / p95) | `none` | `lan4g` | `slow4g` |
|---|---|---|---|
| Ranked list on screen (lazy rows) | 27 / 32 ms | 465 / 572 ms | 3,030 / 3,719 ms |
| Row 1 has its title | 52 / 59 ms | 1,128 / 1,181 ms | 7,037 / 7,629 ms |
| First screen (2 rows) titled | 55 / 61 ms | 1,138 / 1,201 ms | 7,100 / 7,723 ms |
| **Rows 1-10 titled** (with scroll) | 131 / 153 ms | 2,047 / 2,216 ms | 12,856 / 13,650 ms |
| Worker scoring | 18 / 23 ms | (not throttled) | - |
| Transfer per query | 1,261,550 / 1,483,558 B, 20 / 24 requests | 1,354,902 B | 1,374,212 B |
| ... BM25 files (index, docs, term shards) | 228,850 / 270,830 B | same | same |
| ... films shards for row titles | 10 / 12 shards, 1,016,423 / 1,221,296 B | 11 shards | 11 shards |
| Golden top 5 (10 queries) | 30 / 30 | 10 / 10 | 10 / 10 |
| Warm, repeat query (same context): list / row 1 | 9.7 / 11.8 ms; 25 / 35 ms | 8.9 / 14.8 ms; 45 / 59 ms | 9.1 / 14.1 ms; 41 / 47 ms |
| Session, new query in a used context: list / row 1 | 12.6 / 19.7 ms; 31 / 40 ms | 134 / 257 ms; 175 / 621 ms | 840 / 1,587 ms; 890 / 3,874 ms |
| Heap after 60 queries (page + worker) | 29.8 + 21.8 MB | 32.5 + 16.0 MB | 28.7 + 16.7 MB |

Golden passed in every pass of `bm25-warm` too (10/10 x 2 per profile). No failed request, no error note, console
empty in every local run. A repeat query costs one 129-byte request: serve.py's `no-cache` revalidation (local only).

## B. Live synthetic site (GitHub Pages, real CDN, laptop profile `none`, cold)

**Fidelity limit (finding F6).** The synthetic data does not follow the reader's format, so only the landing page
and Explore render. Film 1000000000 and 1000014784 show "Film … is not in the published set of this build":
`synth_site.py` puts ids `1e9 + i + k·84` in shard `i`, but `1e9 ≡ 76 (mod 84)`, so no film is in its `id mod 84`
shard. Title search shows "unsupported_format titles norm undefined" (the synthetic titles index has no key-range
leaves). Synopsis search shows "Something did not load" after fetching the BM25 index and docs. So the film, title
and synopsis numbers below are network timings of the same-sized files, not end-to-end flows.

| Action | Result |
|---|---|
| Landing, run 1 (edge cold: 32 MISS, 3 HIT) | search box 4,079 ms, FCP 1,772 ms, document TTFB 669 ms; TTFB median 498 / p95 1,067 ms over 34 requests; 2 TLS connections, connect 398-604 ms |
| Landing, run 2 (35 HIT) | search box 688 ms, FCP 516 ms, document TTFB 411 ms; TTFB median 46 / p95 114 ms |
| Landing bytes (Pages gzip) | 441,017 B at idle, 208,437 B at ready, 35 requests (JS 45.7 KB wire vs 110 KB raw locally; CSS 13.9 KB vs 54 KB; fonts 166 KB either way; 2 films shards 212 KB) |
| Explore first screen | first tile 3,988 ms, settled 6,852 ms; 2,014,378 B / 51 requests; 16 films shards 1,617,557 B + cards 172,742 B; TTFB median 298 / p95 1,426 ms (19 MISS, 32 HIT). 0 poster requests (synthetic records have no `p`) |
| Film page (both ids) | 336 KB / 34 requests; 4 data files 108.8 KB; "not in the published set" (F6) |
| Title lookup | titles index 639 B fetched, then the format error (F6) |
| Synopsis query | bm25 index 2,039 B + docs 148,431 B, TTFB 265-406 ms (MISS), then "Something did not load" (F6) |

Per-request CDN timings with curl (15 files: manifest, films index + shard, neighbours index + shard, cards, genres,
titles index + leaf, bm25 index, docs, 3 term shards; 3 reps, 18:03Z; seconds converted to ms):

| Rep / mode | X-Cache | TTFB median / max | Total median / max | Sum of 15 |
|---|---|---|---|---|
| 1, new connection per file | 15 MISS | 408 / 561 ms (TLS ≈ 81 ms of it) | 416 / 636 ms | 6,968 ms |
| 2, new connection | 15 HIT | 157 / 283 ms | 184 / 352 ms | 2,918 ms |
| 3, new connection | 15 HIT | 100 / 168 ms | 119 / 180 ms | 1,851 ms |
| 1-3, one reused HTTP/2 connection | 45 HIT | 24-29 / 99-147 ms | 25-30 / 99-147 ms | 549-660 ms |

Status codes: all 200. **No 5xx, no connection errors, no retries** in about 380 live requests (≈ 280 browser + 90
curl + ~8 setup). Pages sends `cache-control: max-age=600` (Sourced: response headers). A cold edge (MISS) adds
about 300-450 ms per file; after that, files are served from the edge in about 25 ms on a warm connection.

## Targets (docs/qa/P1_ACCEPTANCE_CRITERIA.md §2.6, 08's F-targets) vs results

| Target | Result (50K local unless stated) | Verdict |
|---|---|---|
| First visit to usable search box ≤ 1.5 MB (09), ≤ 5 MB (10) | 550 KB raw at idle; 441 KB wire on Pages | Pass |
| Landing ≤ 300 KB raw (08 F1) | 314-339 KB raw at ready, 550 KB at idle; Pages wire 208 KB at ready, 441 KB at idle | Fail raw; pass at ready on Pages wire (older shell) |
| Usable search box cold: laptop ≤ 2.5 s, phone ≤ 5 s | lan4g 842 / 857 ms; slow4g 5,467 / 5,479 ms; live 688-4,079 ms (n=2) | Laptop pass; phone **fail** (emulated) |
| Neighbour list cold: laptop ≤ 1.0 s, phone ≤ 2.0 s | Jaws from navigation: lan4g 1,772 ms; slow4g 11,810 ms (P1S re-run 2: 1,315 ms lan4g) | **Fail** both (emulated). From navigation, not from the film request |
| Title search first result cold: laptop ≤ 1.0 s, phone ≤ 2.0 s | lan4g 277 / 306 ms; slow4g 1,528 / 1,538 ms | Pass (emulated) |
| Title search warm: laptop ≤ 0.2 s, phone ≤ 0.5 s | lan4g cached leaf 1.5 / 3.9 ms; new leaf 148 / 297 ms | Laptop pass for cached leaves, p95 over for new leaves; phone not tested |
| Free-text query cold p95: laptop ≤ 2.5 s, phone ≤ 4 s | lan4g list 572 ms, row 1 1,181 ms, rows 1-10 2,216 ms; slow4g list 3,719 ms, row 1 7,629 ms, rows 1-10 13,650 ms | Laptop pass; phone **fail** for titled rows (list alone passes) |
| F4 first BM25 results ≤ 1.5 s (Fast 4G) | lan4g row 1 titled 1,128 / 1,181 ms | Pass |
| Free-text warm p95: laptop ≤ 0.3 s, phone ≤ 0.8 s | repeat query: 14.8 / 59 ms (lan4g), 14 / 47 ms (slow4g) | Pass. A new query in a used session is slower (lan4g row 1 p95 621 ms) |
| Golden top 5 through the UI | 30/30 cold + 20/20 warm (none); 10/10 + 20/20 (lan4g, slow4g) | Pass |
| Typical session ≤ 15 MB (10), ≤ 5 MB (08 F2) | Not run as the defined session. 34 typed title searches alone: 7.26 MB | ≤ 15 MB plausible; 08's 5 MB at risk (Estimate) |
| Peak JS heap laptop ≤ 300 MB | ≤ 54 MB page + worker after 60 queries (not a true peak) | Pass, with caveat |
| Third-party requests only image.tmdb.org | only image.tmdb.org (posters), all blocked here | Pass; poster display **Unverified** |
| Console empty | 0 entries in every local and live run | Pass |
| Poster URL loading | blocked by Zscaler (all poster requests fail; placeholder shown) | **Unverified** |
| Explore first screen | no target. 2.24 MB / 59 requests; 78 % is films shards for posters | Recorded (see F1) |
| Pages: no 5xx under normal use | 0 of ≈ 380 requests | Pass at this volume (00 saw 3-6 transient 503 at 16-way bulk fetch) |

## Findings

- **F1 (08, 00 decision B). Posters cost a films shard each.** Explore first screen: 17 shards, 1.75 MB of 2.24 MB.
  Typed title search over 34 titles: 55 shards, 5.6 MB of 7.26 MB. At full scale the shard size stays ~100 KB, so
  this does not grow per shard but stays the main cost of browsing.
- **F2 (08, 07; decision B / proposal A). Synopsis result titles cost ~1 MB per query.** Titling rows 1-10 fetches
  10-12 films shards (≈ 1.0-1.2 MB) against 229 KB of BM25 files. On `slow4g` the ranked list shows at 3.0 s but row 1
  gets its title at 7.0 s. At full scale the docs file grows to ≈ 3.6 MB (07 Estimate), so the first query gets
  worse unless proposal A lands.
- **F3 (07/08, C12). Cold pool film page misses the laptop target**: 1.77 s from navigation on `lan4g` (P1S new
  UI: 1.32 s). Cards (174 KB) are 41 % of its data; 07 estimates 4.2 MB at full scale, which would make it much worse.
- **F4 (08). Duplicate fetches.** Each page fetches 7 engine modules (`store.js`, `binfmt.js`, `crc32.js`, `bm25.js`,
  `tokenizer.js`, `net.js`, `titles.js`) and `manifest.json` twice (main thread and worker), and Explore fetches the
  manifest 3 times. Small bytes, but on a cold Pages edge each costs a round trip (MISS TTFB ≈ 400 ms).
- **F5. Phone emulation fails** usable-search-box (5.5 s vs 5 s), neighbours (11.8 s vs 2 s) and titled synopsis
  rows (7.6 s vs 4 s). These are `slow4g` emulations on the M4, not phones.
- **F6 (10). Synthetic site fidelity.** Ids are not in their `id mod N` shard (`1e9 ≡ 76 mod 84`), the titles index
  is not `key-range-v1`, and kind entries lack `format_version`, so film, title and synopsis flows fail on the live
  site. Fix `synth_site.py` (e.g. an id base divisible by every modulus and the real index formats) before using
  Pages for end-to-end timings. 00 also noted the pool/film count mismatch (14,746 / 49,328).
- **F7. CDN.** Cold edge MISS: TTFB ≈ 330-560 ms per file; warm HIT on a reused HTTP/2 connection ≈ 25 ms. The first
  visitor after a deploy (or after 600 s) sees the slow path: landing usable at 4.1 s vs 0.7 s warm. Pages gzips
  JS/CSS (≈ 2.4x smaller); `.gz` data files are sent as stored.

## Not checked

Real phones and a reference laptop (owner question 6); Firefox and Safari; posters (Zscaler); full E1-shape site;
the full-scale cards (4.2 MB) and docs (3.6 MB) files (only Estimates by 07); `slow4g` typed title search; a true
peak heap; the defined F2 session; end-to-end flows on Pages (F6).
