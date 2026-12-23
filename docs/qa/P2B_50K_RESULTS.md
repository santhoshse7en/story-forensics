# P2B: independent browser re-measure, desktop and emulated phone

Owner: 09 qa-performance. Date: 2026-12-23. Build `2026-12-22-1ab339b2-s50000-dirty` with the working-tree `web/`
(unchanged during the runs: same file fingerprint before and after). Nothing committed. All numbers are **Measured**
unless labelled. Phone and laptop numbers are **emulated on an M4 Pro**, not real reference devices.

## Verdict

- 08's timings reproduce. One verdict changes: **the phone search p95 does not reliably pass**. Six of seven passes miss
  4,000 ms, by 6-29 ms; pooled p95 is 4,018 ms.
- **The cold Jaws film page fails both targets** (9.18 s phone, 1.40 s laptop).
- 08 is right that 2 s cold on the phone is out of reach. But most of the 9.2 s is round trips, not bandwidth, and the
  HTTP/1.1 effect (1.8 s) is about three times the part 08 described.
- Golden top 5 is 10/10 in every pass. Console empty. No request to wsrv.nl.

## Setup

- Site: `infra/pages/assemble.sh web data/site/2026-12-22-1ab339b2-s50000-dirty <S>/site --noindex`, served by
  `infra/pages/serve.py` on port 8769 (HTTP/1.1, no gzip, `no-cache`).
- Chrome headless over CDP, new context (empty cache) per cold run, viewport 1280x900 in **every** profile, so the
  phone profile covers network and CPU only, not a phone layout.
- Profiles as in P2A: `none`; `lan4g` 10 Mbit/s, 80 ms, CPU 4x (laptop); `slow4g` 1.44 Mbit/s, 562.5 ms, CPU 4x
  (phone proxy). CPU throttling does not reach the worker.
- Harness: `tests/e2e/p2a_50k.mjs`. Its uncommitted diff (15:12, from the interrupted 09 run) only adds a `compare`
  scenario and two watch selectors (`facts`, `pick24`). It does not change the existing scenarios. `compare` was not
  run here. New: `tests/e2e/p2b_film.mjs` (waterfall, in-app selection) and an `SF_CHROME_ARGS` hook in `cdp.mjs`.
- HTTP/2 check: a scratch Node server (`node:http2`, self-signed certificate) on the same files. Controls: the same
  server over HTTP/1.1 + TLS, and HTTP/2 + gzip of text files. This is local, not GitHub Pages.
- **Machine load** was uneven: other work on the machine pushed it up from about 16:40 to 17:16. See the next table.

### Timings from the high-load window

The 1-minute load was 19-92 at the step ends from 16:51 to 17:15; the 5-minute load was already 21 at 16:40.

| Figure | Repeated on the quiet machine (load 1-2)? |
|---|---|
| `slow4g` title search | **Yes.** 1,524 / 1,531 ms replaces 1,526 / 1,829 ms |
| `slow4g` search passes 4 and 5 (and probably the end of 3) | **Yes**, as passes 6 and 7. Same result |
| `lan4g` title search 235 / 249 ms | No. Far inside its target |
| `lan4g` search passes 2 and 3 (16:41-16:45, load about 8) | No. Pass 1, before the window, agrees within 21 ms at p95 |
| HTTP/2 + gzip landing 1,732 / 1,753 ms | No |
| HTTP/2 + gzip search (started at load 41, ended at 6) | No |

## Results against targets

Median / p95 in ms. "Laptop" = `lan4g`, "phone" = `slow4g`. Targets: `P1_ACCEPTANCE_CRITERIA.md` §2.6. P2A values are from
another build and reader. 08's n was 2-3 for pages and 28 for search.

| Measure | Target | P2A | 08 | **09** | n | Verdict |
|---|---|---|---|---|---|---|
| Landing usable, laptop | ≤ 2,500 | 842 / 857 | 635 | **628 / 636** | 20 | Pass |
| Landing usable, phone | ≤ 5,000 | 5,467 / 5,479 | 4,218 | **4,220 / 4,236** | 20 | Pass |
| Jaws 578, 10th neighbour, laptop | ≤ 1,000 | 1,772 / 1,777 | 1,422 | **1,400 / 1,411** | 20 | **Fail** |
| Jaws 578, 10th neighbour, phone | ≤ 2,000 | 11,810 / 11,820 | 9,181 | **9,182 / 9,198** | 20 | **Fail** |
| Film 2856 title, laptop | none | 1,221 / 1,246 | 975 | **959 / 969** | 20 | Recorded |
| Film 2856 title, phone | none | 8,326 / 8,334 | 6,254 | **6,237 / 6,257** | 20 | Recorded |
| Search, row 1 titled, laptop | p95 ≤ 2,500 | 1,128 / 1,181 | 473 / 619 | **473 / 621** | 84 | Pass |
| Search, row 1 titled, phone | p95 ≤ 4,000 | 7,037 / 7,629 | 3,051 / 3,983 | **3,052 / 4,018** | 196 | **Fail by 18 ms** |
| Search, ranked list, laptop | - | 465 / 572 | - | 311 / 453 | 84 | Recorded |
| Search, ranked list, phone | - | 3,030 / 3,719 | 1,980 / 2,936 | 1,990 / 2,941 | 196 | Recorded |
| Search, rows 1-10 titled, laptop | - | 2,047 / 2,216 | 684 / 829 | 685 / 814 | 84 | Recorded |
| Search, rows 1-10 titled, phone | - | 12,856 / 13,650 | 4,472 / 5,466 | 4,488 / 5,497 | 196 | Recorded |
| Title search cold, laptop | ≤ 1,000 | 277 / 306 | 235 / 243 | **235 / 249** | 34 | Pass |
| Title search cold, phone | ≤ 2,000 | 1,528 / 1,538 (n=12) | - | **1,524 / 1,531** | 34 | Pass |
| Explore first tile, laptop | none | 1,238 / 1,240 | - | 916 / 932 | 20 | Recorded |
| Explore first tile, phone | none | 8,155 / 8,156 | 5,889 | 5,896 / 5,930 | 20 | Recorded |
| Repeat query, row 1, laptop | p95 ≤ 300 | 45 / 59 | - | 33 / 34 | 28 | Pass |
| Repeat query, row 1, phone | p95 ≤ 800 | 41 / 47 | - | 66 / 136 | 28 | Pass |

Unthrottled M4 (`none`): landing 29 / 38; Jaws 44 / 53; 2856 35 / 53; Explore 37 / 60 (n=20 each); search row 1 28 / 43,
rows 1-10 30 / 52 (n=28); title search 15 / 24 (n=34).

### Does the phone search p95 pass?

**Not reliably.** Each pass runs 28 scoring queries, and p95 is the second-slowest one.

| Pass | 1 | 2 | 3 | 4 | 5 | 6 (quiet) | 7 (quiet) | Pooled |
|---|---|---|---|---|---|---|---|---|
| p95, row 1 titled (ms) | 4,025 | 4,006 | 4,018 | 4,029 | 4,012 | 3,985 | 4,008 | 4,018 |

Six of seven passes miss, by 6-29 ms. The quiet machine gave one pass and one miss, so load does not explain it. 08's
3,983 ms falls just outside my range (3,985-4,029). The spread between passes (44 ms) is larger than the gap to the target.
In passes 1-5, the same four queries were always slowest, with 7-8 term shards (347-388 KB) each. The slowest was "a man
with short-term memory loss hunts the killer of his wife" (4,088-4,145 ms). So p95 here depends on which queries are in
the set. Passes 8-9 were cancelled by the owner; pass 8's partial output was discarded.

### Requests and bytes (wire, HTTP/1.1, no gzip)

| Flow | P2A | 09 |
|---|---|---|
| Landing at idle | 42 / 550,002 | 34 / 575,916 (341,205 B when usable) |
| Jaws 578 | 44 / 757,035 | 47 / 708,493 (data: 15 / 331,940, equal to 08) |
| Film 2856 | 41 / 435,613 | 38 / 480,641 (data: 6 / 104,088) |
| Explore first screen | 59 / 2,244,481 | 46 / 398,326 |
| Title lookup | 2 / 67,486 | 2 / 67,600 (index + 1 leaf) |
| Synopsis query, `lan4g` median | 1,354,902 B | 33 / 1,362,855 (BM25 files 242,534; films shards 705,504) |

Search bytes per query did not fall: snippets still read about 7 films shards. They now load after the titles.

### Correctness and safety

- `node web/test/run.mjs`: 1227 passed, 0 failed. `node --test ui/test/ui.test.mjs` (in `web/`): 14 pass.
- Golden top 5 through the UI: 10/10 in all 12 cold passes (7 `slow4g`, 3 `lan4g`, 1 `none`, 1 HTTP/2 + gzip) and in both
  halves of all 3 warm runs.
- Console: 0 entries. No failed request to the site itself.
- wsrv.nl: 0 requests; the string appears in no raw result file. The only outside host was image.tmdb.org, blocked here.
- `check_site.py`: 1 error, the known `-dirty` build id.

## Why the film page is slow: 08's explanation checked

| Jaws 578, 10th row (median) | n | Phone | Laptop |
|---|---|---|---|
| serve.py, HTTP/1.1 | 20 | 9,182 | 1,400 |
| Control: Node, HTTP/1.1 + TLS | 10 | 9,150 | 1,397 |
| Node, **HTTP/2** | 10 | **7,328** | **1,127** |
| Node, HTTP/2 + gzip of JS/CSS/HTML/JSON | 10 | 6,477 | 1,010 |
| In-app: landing loaded first, then the film selected (HTTP/1.1) | 20 | 4,162 | **634** |
| In-app, HTTP/2 + gzip | 20 | 3,602 | 551 |

- **Bandwidth floor: confirmed, but it is not the main cost.** Shell (379,585 B), film record and neighbour shard take
  3.45 s at 180,000 B/s, so 2 s from a cold navigation is impossible on this profile. The whole page is 3.94 s of transfer.
  The other 5.2 s or so is latency and request chaining.
- **HTTP/1.1 limit: confirmed, and larger than 08 said.** HTTP/2 saves 1.8 s. The waterfalls show about 0.65 s from the
  second wave of poollabels files, which 08 named. Most of the rest is the shell: 27 files queue on 6 connections and
  finish at about 3.9 s instead of 2.6 s.
- **Serial data chain: confirmed.** Manifest, then indexes, films shard, neighbours shard and poollabels: five steps, each
  waiting for the last. Starting the neighbours shard alongside the films shard would remove up to about 1.2 s on the phone
  profile (Estimate). A film outside the pool would then waste one request.
- **The laptop target is within reach.** HTTP/2 + gzip gives 1,010 ms, 10 ms over. The bandwidth floor there is 0.57 s.
- **The target's start point is ambiguous.** §2.6 says "for a selected film". Timed from an in-app selection, the laptop
  passes (634 ms) and the phone still fails (4.16 s). The verdicts above use navigation, as in P2A. 00 should pick one.

HTTP/2 search was timed only with gzip, one pass, partly under high load: row 1 3,046 / 3,760 ms (under target), but rows
1-10 5,764 / 6,539 ms, slower than HTTP/1.1. The cause was not investigated. **HTTP/2 search without gzip: not measured**
(first attempt failed because I left out the certificate flag; the owner cancelled the retry).

## Regressions against P2A

- **New query in a session that already searched** (n=28): the ranked list is slower. Laptop median 134 to 197 ms, phone
  840 to 1,280 ms. Row 1 median also rose (laptop 175 to 219, phone 890 to 1,490), while its p95 fell (621 to 488; 3,874 to
  3,322). Bigger BM25 term shards are a likely cause (Unverified). No target covers this case.
- Film 2856 transfers 45 KB more and landing 26 KB more, although both are faster.

## Not checked

Real phones or a reference laptop; phone viewport; Firefox and Safari; GitHub Pages; posters (Zscaler blocks
image.tmdb.org); the full E1 build; typed title search; the `compare` scenario; the defined "typical session"; true peak
heap (after the warm runs, page + worker was at most 67 MB).

## Commands

```sh
S=<scratch>; A=http://127.0.0.1:8769/; G='{"golden":"experiments/retrieval/p1s/golden/bm25_proof_s50000_2026_12_22.json"}'
bash infra/pages/assemble.sh web data/site/2026-12-22-1ab339b2-s50000-dirty $S/site --noindex
python3 infra/pages/serve.py $S/site --port 8769 --quiet
node tests/e2e/p2a_50k.mjs landing    $A $S/a.json slow4g 20       # also: film, explore; lan4g, none
node tests/e2e/p2a_50k.mjs bm25-cold  $A $S/b.json slow4g 1 "$G"   # one pass, about 10 min
node tests/e2e/p2a_50k.mjs title-cold $A $S/c.json slow4g 1
node tests/e2e/p2b_film.mjs waterfall $A $S/d.json slow4g
node tests/e2e/p2b_film.mjs inapp     $A $S/e.json lan4g 578 20
```

Raw JSON and the scratch HTTP/2 server (`tlsserve.mjs`) are in
`/private/tmp/claude-503/s/016752031767/scratchpad/qa09`, which is temporary.
