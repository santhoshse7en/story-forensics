# Frontend: browser-side investigation engine and UX

Owner: 08 frontend-ux. Date: 2026-12-22. Status: **Planned** (design only, P1 wave 2).
Proof slice (2026-12-22): a minimal page is **In progress** in `web/` (plain ES modules, no build step, modes A and B
only; see `docs/agents/reports/P1S-08-frontend-ux.md`). It departs from §2.1 (TypeScript + esbuild) for the proof
slice only, as the brief asked for no build step.
Claim labels: **Measured** (command shown), **Sourced** (citation), **Estimate**, **Unverified**.
P2B (2026-12-23): the reader also reads backend.md §2.9 (labels, poollabels, bm25 format 2, no cards); see §2.4b.
P2A (2026-12-22): the reader reads schema 1 (s5000) and schema 2 (50K proof, backend.md §2.8); see §2.4a and
`docs/agents/reports/P2A-08-frontend-ux.md`.

Basis: ADR 0002 (static GitHub Pages site, everything runs in the visitor's browser). Inputs, read only:
`docs/research/retrieval/P1_SEARCH_ARCHITECTURE.md` (03, "SA" below), `docs/research/retrieval/P1_MODEL_EVALUATION.md`
(03, "ME"), `docs/architecture/deployment.md` (10), `docs/architecture/licensing.md` (10),
`docs/architecture/narrative.md` (04), `docs/data/P1_DATA_ARCHITECTURE.md` (02),
`docs/research/evidence/P0_EVIDENCE_FRAMEWORK.md` (06, "EF").

**Pending inputs.** 06 is writing the evidence schema and 07 the static data contract (shard layout, manifest) in
parallel. This document uses EF §1.3 (draft report schema) and 10's manifest sketch (`deployment.md` §4) as
placeholders. Every place that depends on them is marked *(pending 06)* or *(pending 07)*.

Nothing here has been run in a browser. Every latency, memory and compatibility figure below is an Estimate or
Unverified unless it is copied from a Measured source.

## 0. What the site can and cannot do

| Capability | How | Model in browser? | Default? |
|---|---|---|---|
| Find a film by title | Prefix-sharded title index | No | Yes |
| "Films like this film" | Precomputed neighbour lists, k = 50 (SA §1) | No | Yes |
| Free-text synopsis search, English | BM25 over term-partitioned shards, S = 4,096 (SA §2) | No | Yes |
| Free-text synopsis search, any language | Opt-in dense search: Qwen3-Embedding-0.6B ONNX + binary d1024 vectors (SA §3) | Yes, ≥ 567 MB | No, opt-in |
| Comparison report for a listed neighbour pair | Precomputed alignment, differences and label (04 §4.3, 06) | No | Yes |
| Comparison report for an arbitrary pair | Browser alignment on shipped Story DNA, restricted labels (04 §4.3) | No | Yes, marked "browser comparison" |
| Story DNA or a label for a visitor's own synopsis | Not possible: needs the 7B LLM (SA §5.3, 04 §4.3) | – | Never |
| Scene comparison | Not possible: no scene text in the data (EF §2) | – | Never |

The site must work fully with dense search switched off. Dense search is an extra, never a dependency.

## 1. Investigation modes

### 1.1 Mode A: films like this film (no model)

Flow: title search → film page → "Films like this one" list → pick one → comparison report.

1. Title box. On first keystroke, fetch the title-prefix shard for the first two normalised characters
   (*pending 07*: shard layout). 03 measured the whole title list at 5.2 MB gzip (SA §1); prefix shards cut that to
   about 0.1-0.3 MB per visit (SA §6, Estimate). Match on title and original title.
2. Film page: identity (title, original title, year, language, genres, runtime, TMDB link), overview excerpt
   (≤ 600 chars, licensing.md §3), source coverage ("synopsis: 281 characters; ending not described"), tier
   (02 §3: `dense_dna`, `dense`, `lexical`).
3. Neighbour list: one neighbour shard (148 KB per 1,000-film shard, or ~37 KB per 250-film shard; SA §1). Each
   row shows rank, title, year, language, and how it was found (lexical, semantic, both). **No score column.**
   The `uint8` score is used for ordering only.
4. Each row links to the comparison report. Rows whose pair has a precomputed report show its label chip
   (*pending 06*: label shipped per pair). Rows without one show "not yet compared" and open a browser comparison
   (§1.4).
5. Films in tier `lexical` or outside the pool show: "This film's synopsis is too short for a narrative comparison
   (fewer than 150 characters). It can be found by search but is not compared." No neighbour list.

### 1.2 Mode B: free-text synopsis search, BM25 (default)

Flow: paste or type a synopsis → ranked catalogue films → film page or "compare with my text".

1. Tokenise in the search worker with the exact rules of 03's index: lowercase ASCII `[a-z0-9]+`, length ≥ 3,
   03's stopword list, no stemming (SA §2). The tokenizer is shipped as code and tested against a golden fixture
   produced by 03's Python tokenizer (`static_sizing_lib.py`). Any mismatch fails the build.
2. Cap long input at the 30 rarest terms (SA §2: pruning to 12 terms cost recall; 20-30 is 03's recommended cap).
   Rarity is known only after the shard is fetched, so the worker fetches all distinct terms' shards up to 40, then
   keeps the 30 with the lowest df. *Estimate*: ≤ 350 KB per pasted overview (SA §2, p90 at ~20 terms).
3. Fetch term shards in parallel (`crc32(term) mod 4096`), score with BM25 using `N`, `avgdl`, `k1`, `b` from the
   manifest, keep the top 1,000 for possible fusion, render the top 20 with titles.
4. Results say "Matched words" per row: the query terms found in that film's index entry. This is an explanation of
   the ranking, labelled "shared words, not evidence of similarity".
5. **Non-English input.** If fewer than half of the letters in the query are ASCII, or the query yields fewer than 2
   index terms, do not show an empty list. Show: "Keyword search covers English synopses only. Your text is mostly
   in another script, so it matched nothing. You can switch on semantic search (large download) or describe the
   story in English." BM25 cannot match Hindi or Tamil at all (ME §4, Measured).
6. "Compare with my text" opens a reduced report (§1.4.4): the visitor's text and the film's overview side by side,
   shared words highlighted, no Story DNA, no label.
7. The visitor's text never leaves the browser. It is kept in the URL fragment (`#/search?q=…`), which browsers do
   not send to the server, and in local history only if the visitor saves it.

### 1.3 Mode C: opt-in dense search

**Off by default.** Switching it on is an explicit choice behind a dialog that states, before anything downloads:

> Semantic search downloads a language model (about 0.6 GB) from Hugging Face, a third-party site, and about
> 37 MB of film vectors from this site. Hugging Face will see your IP address and that you downloaded the model.
> Your search text stays in your browser. The download may fail or be slow; keyword search keeps working either way.
> It needs a recent desktop browser; on phones it may not work.

Where the model comes from:

| Option | Pages size | Pages bandwidth per opt-in | Third party | Verdict |
|---|---|---|---|---|
| Self-host on Pages | 567-579 MB of the 1 GB limit; needs ≥ 6 chunks under the 100 MiB per-file block (SA §3.3) | ~0.6 GB, so ~170 opt-ins use the 100 GB month (SA §3.3, Estimate) | None | Rejected |
| **Load from the Hugging Face Hub at a pinned revision** | 0 | 36.8 MB of vectors only | Hugging Face sees IP, user agent, timing | **Proposed**, pending owner decision (SA §7.1) |
| No dense search | 0 | 0 | None | Fallback if HF loading fails the tests in §3 |

Model: `onnx-community/Qwen3-Embedding-0.6B-ONNX`, revision `c25a394d`, file variant q4f16 (567 MB) plus
`tokenizer.json` (11.4 MB) (SA §3.3, Sourced from the HF API listing). The revision is pinned in the manifest
(`models.query_embedder`, *pending 07*) and the URL uses the revision, never `main`.

Trade-offs, stated on the site's "How it works" page:
- **Privacy.** HF receives a request for the model files. It does not receive the query. With the HF download, the
  CSP `connect-src` must list the HF hosts. The exact hosts (huggingface.co plus its LFS/CDN host) are Unverified
  and are found during the measurement in §3.4. Only the dense worker fetches from them.
- **Availability.** HF outages, rate limits for anonymous browsers and CORS behaviour are Unverified (SA §3.3). If
  the download fails, the site says so, keeps BM25 results on screen, and does not retry in a loop.
- **Integrity.** The HF API lists a SHA-256 for LFS files. The manifest stores the expected SHA-256 of each model
  file; the worker verifies the downloaded bytes before use and discards them on mismatch. Hashing 567 MB with
  `crypto.subtle.digest` needs the whole buffer in memory, which is a further reason to keep dense search
  desktop-only (Estimate).
- **Licence.** Qwen3-Embedding is Apache-2.0 (licensing.md §1, Sourced). The ONNX repo has no `license` field in
  the API metadata (SA §3.3, Unverified). The credits page links the base model licence. Owner/10 confirm.
- **Runtime.** onnxruntime-web (WASM + WebGPU, 10-25 MB, SA §6, Unverified) is **self-hosted on Pages** and loaded
  only on opt-in, so no third-party script ever runs on the page. Loading via Transformers.js or plain
  onnxruntime-web is decided by measurement (§3.4); the smaller working option wins.

Search path once enabled: tokenise and embed the query in the dense worker with the same instruction prefix used
offline (the prefix string ships in the manifest, *pending 03/07*); asymmetric score of the float query against the
binary d1024 vectors (ME §5: either-R@10 0.741 vs 0.778 for fp32, Measured on n = 27); exhaustive scan, no IVF
(SA §3.2); RRF fusion with the BM25 top 1,000; each row is marked lexical, semantic or both.

**Prerequisite before shipping:** 08 measures in a real browser the agreement between ONNX q4f16 query vectors and
the offline PyTorch bf16 document vectors (SA §3.3, Unverified). Needs owner approval to download the 567 MB file.

### 1.4 Mode D: comparison report

One page, two columns on wide screens, stacked with paired anchors on narrow screens. Data: the precomputed report
for the pair if one exists (*pending 06*: report schema; *pending 07*: shard), otherwise a browser comparison.

#### 1.4.1 Layout, top to bottom

1. **Header.** Film A and film B: title, year, language, TMDB link each. Report kind: "Precomputed, reviewed",
   "Precomputed, not yet reviewed" or "Browser comparison (limited)". Scope line, always: "Based on the TMDB
   synopses (snapshot 2026-12-15), at premise level." (EF §4).
2. **Label** (one of the seven, AGENTS.md), with a one-sentence reason from `label_rule_id`, and a link to "What
   this label means". `withheld_labels` are listed with their reasons, e.g. "Possible creative influence: withheld,
   no documented external link was found. Text similarity does not indicate influence."
3. **Known relations** (`relation_checks`, sourced facts): "Same collection", "Documented remake: [citation]".
   Shown as facts with citations, separate from text evidence.
4. **Why they are similar.** One row per similarity: dimension (premise, protagonist, conflict, …), quote from A,
   quote from B, model interpretation (marked "model's reading, not a quote"), and distinctiveness in words:
   "Rare: found in about 4 films in the corpus" or "Common element (trope: revenge), found in about 6,900 films".
   Tropes are shown, greyed and grouped below the distinctive matches, never hidden.
5. **Where they differ.** One row per difference, phrased "Film A's synopsis describes X; Film B's describes Y"
   with both quotes. If none: "No comparable differences found in the available text." (EF §1.3).
6. **What cannot be compared** (`not_comparable`): "The synopsis of Film B does not describe the ending, so endings
   cannot be compared." Scene and structure rows are always present: "Scene-level verification cannot be performed:
   no scene text is available." (EF §2).
7. **Data gaps.** Characters in each synopsis, ending described or not (`has_ending`), boilerplate flag, quotes
   that fall outside the published excerpt (§1.4.3), Story DNA missing for either film.
8. **Technical details** (collapsed): `element_overlap`, `distinctive_overlap`, retrieval rank, each labelled
   "relative score, not a probability" while `calibrated` is false. Provenance: snapshot, build id, extractor model
   and digest, prompt version, review status and checklist version.
9. **Source footer:** "Synopses: TMDB, snapshot 2026-12-15." plus the TMDB attribution line (§4.4).

#### 1.4.2 Quotes

- Quotes are never shipped as free text. The overview excerpt ships once per film, and spans point into it as UTF-16
  offsets (04 §4.1). The report highlights the span inside the full excerpt so the reader sees the context.
- Highlights use an underline and a numbered marker as well as colour, so they are readable without colour.
  Hovering or focusing a similarity row highlights its two spans together.
- The browser checks each span: offsets inside the text, start < end, and, when the shard carries a short quote
  checksum (*pending 07*), that it matches. A span that fails is not drawn; the row shows "Quote could not be shown
  (data error)" and the claim is not counted. Never show a paraphrase in quotation marks.

#### 1.4.3 Overviews longer than 600 characters (finding)

Licensing allows overview excerpts ≤ 600 characters only (licensing.md §3). 33,214 pool films have overviews
≥ 600 characters (02 §3, Measured). Story DNA spans are offsets into the full `overview_norm` (04 §1.1), so some
spans will point past the published excerpt. Proposal for 04/07: the exporter drops (or flags) elements whose span
ends beyond the published cut, and the report shows "N matched elements are outside the published 600-character
excerpt and are not shown". The label must then be computed on what is shown, or the gap must be stated next to the
label. 06 decides which. Until then, this is an open issue (§7).

#### 1.4.4 Browser comparisons and the visitor's own text

- **Arbitrary catalogue pair** (not in either neighbour list): concept-id matching with IDF from the shipped
  vocabulary, role-constrained character alignment, differences from `stated` slots (04 §4.3). No conjunction df,
  no near-matches. The report says "Browser comparison: fewer checks than a precomputed report." The "strong
  narrative similarity" label is withheld in this mode (04's proposal, *pending 06*).
- **Visitor's text vs a film**: no Story DNA, no label. The report shows both texts side by side with shared index
  words highlighted and says: "Story elements cannot be extracted from your text on this site, because that needs a
  language model that does not run in the browser. Only shared words are shown. Shared words are not evidence of
  similarity."

## 2. Engine

### 2.1 Technology

- **TypeScript, no UI framework, built with esbuild** into content-hashed bundles. Reasons: the UI is a few views
  (search, film, list, report, settings) with little shared state; a framework adds bundle weight against the 5 MB
  first-visit ceiling (deployment.md §6) and dependencies to audit. Rendering uses small typed helpers that build
  DOM nodes with `textContent` only (no `innerHTML` with data), which also keeps TMDB text from being parsed as HTML.
- Node 24 is installed (`node --version` → v24.13.1, Measured). esbuild is not installed; adding it is a dev
  dependency, not a model or data download.
- Runtime dependencies, each lazy and self-hosted: a small inflate library (e.g. fflate) only if
  `DecompressionStream` is missing; onnxruntime-web only on dense opt-in. No CDN scripts, fonts or analytics.
- **Routing in the URL fragment** (`#/film/69636`, `#/compare/69636/14070`, `#/search?q=…`). Pages has no rewrite
  rules, and fragments keep user text out of server requests.
- Planned layout: `web/src/{ui,engine,workers}/`, `web/static/`, `web/test/`. Build output goes to the assembly step
  owned by 10.

### 2.2 Threads

| Thread | Work |
|---|---|
| Main | Rendering, routing, input. Never parses shards or scores. |
| Search worker (module worker) | Manifest, title lookup, neighbour shards, BM25 shards, metadata hydration, browser comparison, RRF fusion. |
| Dense worker (created only on opt-in) | Model download and hash check, tokenizer, ONNX inference (WebGPU or WASM), binary vector scan. Terminated when dense search is switched off, which frees its memory. |
| Service worker | Cache-first for immutable build files, network-first for `manifest.json` and `index.html` (deployment.md §7). |

Messages carry query ids; a new query cancels the old one (`AbortController` on its fetches), so fast typing never
shows stale results.

### 2.3 Fetching, decoding and caching

- **Manifest.** `data/manifest.json`, fetched with `cache: "no-cache"` (deployment.md §4). The client needs only
  build id, counts, BM25 parameters, shard counts, model pins and published fields. 4,400 per-file hashes (SA §2)
  would add roughly 0.4 MB (Estimate, ~90 B per entry); since `build_id` already makes every path immutable, I
  propose that 07 keep the per-file list in a deploy-only file and out of the client manifest (*pending 07*).
- **Decode.** Binary shards are stored as `.bin.gz` and inflated with `DecompressionStream('gzip')` (SA §0;
  whether Pages compresses `application/octet-stream` is Unverified). Parsing uses `DataView` over the inflated
  `ArrayBuffer`, no JSON for postings or neighbours.
- **Two caches, two jobs.**
  - *Cache API via the service worker* for every immutable file of the current build (shell, shards, vectors).
    It stores HTTP responses as they are, works offline, and is evicted per build on activate (pattern of the
    owner's `cinematic-universe/site/sw.js`, Sourced as existing; ours keys on `build_id` in the path instead of
    `?v=`).
  - *IndexedDB* for structured state: the visitor's saved investigations and history (local only, exportable as a
    JSON file containing only ids and the visitor's own text), settings, and the decoded dense vector buffer
    (36.8 MB) so it is not re-inflated on every visit.
  - The task brief asked for an IndexedDB shard cache. I propose the Cache API for shards instead, because the
    service worker needs it for offline use and a second copy in IndexedDB would double storage. If the service
    worker is unavailable (private modes in some browsers, Unverified), the engine falls back to an in-memory LRU of
    decoded shards (~20 MB cap, Estimate).
- Before the dense download, call `navigator.storage.persist()` and `navigator.storage.estimate()`. If the free
  quota is below ~700 MB (model + vectors + headroom, Estimate), say so and do not start.
- In-session memory: decoded BM25 shards held in an LRU (they are small: median 3.2 KB, max 41.8 KB gzip, SA §2).

### 2.4 Progressive results

1. Title results as soon as the prefix shard arrives.
2. BM25: when all term shards of the query are in. A shard that fails or times out (5 s, Estimate) is skipped, and
   the result header says "1 of 12 words could not be searched (network)".
3. Metadata for the top 20 rows arrives in id-block shards; rows render with the tmdb_id and fill in titles as their
   block arrives.
4. Dense (if on): when the query vector is ready, fuse with RRF and re-render with a short notice "Results updated
   with semantic matches". Rows keep their position where possible and show what found them.

### 2.4a Schema 2 reading rules (P2A, Implemented in `web/`, not committed)

Contract: backend.md §2.8. Code: `web/js/engine/store.js`, `titles.js`, `pages.js`, `search.js`.
1. `SUPPORTED_SCHEMA = [1, 2]`; `MAX_FORMAT` films 3, titles 1. Schema 2 also requires kind `titles`. Paths come
   from the kind indexes (`shards`, `hashes`, padding `len(str(shards - 1))`; title leaves padded to
   `len(str(len(leaves) - 1))`). No modulus or `v1/`/`v2/` prefix is written in the code.
2. **Pool flag.** A record is in the analysed pool iff films index `pool_tiers` includes `rec.tr`; schema 1 has no
   `pool_tiers`, so every record is a pool film. A non-pool film page fetches the films index and shard (and the
   genres lookup) only: no neighbours, no cards. It is labelled "Outside the analysed pool", with the pool rule
   (`pipelines/corpus/p1/pool_flags.sql`) and "a data rule, not a finding about the film". Empty `x`: "No synopsis
   is published for this film" (also covers an overview withheld for a denied string; the record cannot tell them
   apart).
3. **Title search** (schema 2): `title_norm_v1` in JS, keys recomputed from `t`/`ot` with the index `articles`,
   leaf lookup by code-point comparison (`cmpCodePoints`), prefix match. Query minimum 3 code points of the
   normalised text (2 with Han, Hiragana, Katakana or Hangul). At most 2 leaves per lookup; more leaves in range ->
   "partial, keep typing". Order: exact key, then title/original-title prefix, then article-stripped prefix; newest
   year first. Schema 1 still searches the cards list.
4. **BM25 rows** (schema 2): `N` is the index `N` (docs count). The search fetches no cards and no films shard.
   Rows render as "Loading film details…" and each loads its films record when it comes within 300 px of the
   viewport (IntersectionObserver); records and shards are cached and shared. Filters and sort need all rows, so
   they appear behind a "Load details of all 20 films" button. Interim answer to P2A-07 decision B.
5. Posters without a known `p` (Explore tiles, title results, neighbour rows) load the films record only when the
   tile is near the screen and still there 400 ms later.

### 2.4b Schema 2, P2B revision (backend.md §2.9; Implemented in `web/`, not committed)

Report: `docs/agents/reports/P2B-08-frontend-ux.md`. 2.4a still holds except where this changes it.
1. `MAX_FORMAT` bm25 2, labels 1, poollabels 1. Schema 2 requires films, neighbours, bm25, titles, and labels or
   cards (a P2A 2.8 build with pool-only cards still reads). Schema 1 is unchanged.
2. **bm25 format 2**: postings are (tmdb_id gap, tf, dl) columns; no docs file is read. Scoring
   (`scoreBm25Ids`) is the same formula, term order and tie rule as format 1. Golden files pass on both
   formats (report).
3. **Neighbour rows** read `poollabels` (else `labels`, else cards). The film page titles only the 10 rows it shows
   first; "Show more" titles the rest; the compare pick list titles the 24 it shows.
4. **Search rows** (labels builds): ranked ids first; then the labels shards of the top 4 rows, then the rest; each
   shard's rows are titled as it arrives. A row's films record (snippet, director) is read when the row is near
   the screen and has its labels. Filters and sort work once every row has labels (no "load details" button).
5. **Explore wall**: labels shard k is wall page k (its pool films). "Show more films" reads the next shard.
   Filters and sorting apply to the pages loaded so far, and the page says so.
6. **Posters without a known `p`** (title results, neighbour rows, compare picks) read the film's labels row
   (one labels shard, ~23 KB at full scale) instead of its films record (~100 KB).
7. **Main thread vs worker**: the manifest and film pages are read by a main-thread `Store`; the worker starts on
   the first search, on the search views, or when someone focuses the home search box. `index.html` lists the
   static module graph of `ui/app.js` as `modulepreload` (tested against the imports). `app.js` starts a film or
   compare route's data reads before the view module loads.

### 2.5 Dense inference: WebGPU, WASM fallback, memory

- Try WebGPU first (`navigator.gpu.requestAdapter()`), q4f16 weights. q4f16 needs fp16 shader support
  (`shader-f16`) on the adapter (Unverified). Without it, or without WebGPU, use the WASM backend with threads if
  cross-origin isolation allows (it probably does not on Pages, since COOP/COEP headers cannot be set,
  deployment.md §1, Unverified), else single-thread WASM.
- Whether q4f16 runs on the WASM backend at all, and whether int8 (614 MB) is needed there instead, is Unverified.
  If two files are needed, the dialog states the size for the visitor's backend.
- Query latency proxy: native CPU fp32 4 threads, 119 ms median per query (ME §6, Measured). WebGPU and WASM
  latency are Unverified; single-thread WASM may be several times slower (Estimate).
- Binary scan of 287,278 × 1,024 bits in a worker: native numpy 204 ms (SA §3.2, Measured); JS Unverified.
- **Mobile.** A ~0.6 GB model plus runtime buffers likely exceeds what mobile browsers allow a tab (Estimate; per-tab
  limits are Unverified and differ by device). V1 policy: on devices reporting `navigator.deviceMemory < 4`
  (Chromium only) or on mobile user agents, the switch is shown but disabled with "Semantic search needs a desktop
  browser with at least 4 GB of memory." If the worker crashes or allocation fails on any device, the engine
  records "dense unavailable" for the session and keeps BM25.

### 2.6 Security

- CSP by `<meta http-equiv>` (headers cannot be set, deployment.md §9, Unverified): `default-src 'self';
  script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self' <HF hosts only if dense is
  approved>; img-src 'self'; style-src 'self'; object-src 'none'; base-uri 'none'`. `wasm-unsafe-eval` is needed
  only by onnxruntime-web; if dense search is not approved it is dropped. `frame-ancestors` cannot be set by meta
  (Unverified), so clickjacking protection is limited.
- No `innerHTML` with data; all TMDB and visitor text goes through `textContent`.
- No images in V1 (licensing.md §4), so `img-src 'self'` covers the logo and icons.

## 3. Browser support and acceptance tests

### 3.1 Compatibility matrix (all Unverified; versions from memory, to be checked against MDN / caniuse by 09)

| Feature | Needed for | Chrome/Edge | Firefox | Safari macOS / iOS | If missing |
|---|---|---|---|---|---|
| ES2020 modules, `fetch`, `AbortController` | everything | yes | yes | yes | Static notice: "This browser is too old for Story Forensics." |
| Module Web Workers | search worker | 80+ | 114+ | 15+ | Classic worker build (same code bundled) |
| `DecompressionStream('gzip')` | shards | 80+ | 113+ | 16.4+ | fflate fallback (lazy) |
| Service worker + Cache API | offline, repeat visits | yes | yes (not in some private modes) | yes | Network only + in-memory LRU |
| IndexedDB | saved investigations, vectors | yes | yes | yes | Session-only state, notice shown |
| WebGPU | dense, fast path | 113+ desktop; Android 121+ | partial / recent versions | recent versions only | WASM |
| WASM SIMD / threads | dense fallback | yes / needs cross-origin isolation | same | same | single-thread WASM |
| `navigator.storage.persist` | dense cache | yes | yes | partial | Download may be evicted; warn |

Tier 1 (must pass all MVP tests): current and previous major Chrome, Edge, Firefox, Safari on desktop; Safari iOS
and Chrome Android current major. Dense search is tier 1 only on desktop Chrome/Edge; elsewhere best effort.

### 3.2 Proposed MVP acceptance tests (for 09 to formalise; targets are Estimates)

| # | Test | Target | Method |
|---|---|---|---|
| F1 | Cold load bytes (shell + manifest, empty cache) | ≤ 300 KB transferred; well under 10's 5 MB first-visit ceiling | DevTools / Playwright network log |
| F2 | Typical first session (5 film pages, 5 queries, prefix titles) | ≤ 5 MB (SA §6 estimates ~4 MB) | network log |
| F3 | Time to interactive, cold, "Fast 4G" throttling, mid-range laptop | ≤ 2 s | Lighthouse / Playwright trace |
| F4 | Time to first BM25 results, 6-word query, cold shards, Fast 4G | ≤ 1.5 s | trace |
| F5 | BM25 query latency, warm shards | p50 ≤ 100 ms, p95 ≤ 300 ms on desktop; ≤ 2× on mid-range Android | in-worker timer over 03's pilot queries |
| F6 | Film page to neighbour list rendered, cold | ≤ 1 s on Fast 4G | trace |
| F7 | Works with WebGPU disabled and dense never enabled | all modes A, B, D pass | Chrome `--disable-features=WebGPU` (flag name Unverified), Firefox, Safari |
| F8 | No third-party requests unless dense is switched on | zero non-self origins | network log, CSP violation report in console |
| F9 | Offline after first visit | shell, visited films, visited reports and cached term shards work; new terms show "offline: these words are not cached" | DevTools offline mode |
| F10 | Tokenizer parity with 03's Python | identical tokens and BM25 top-20 on 03's pilot queries and a fixture of 1,000 overviews | unit test against golden file |
| F11 | Quote integrity | every drawn span equals the source slice; failing spans not drawn | unit test with corrupted fixtures |
| F12 | Banned wording (EF §4) | zero matches in UI strings, templates and rendered reports | lint over `web/src` + render of fixture reports |
| F13 | No probability display | no `%` or 0-1 score outside "Technical details" while `calibrated` is false | DOM test over fixture reports |
| F14 | Honest empty states | non-English query, short synopsis, missing Story DNA, no differences, not in source each render their fixed message | fixture tests |
| F15 | Dense opt-in (desktop Chrome, WebGPU) | download size shown before start; hash checked; query latency measured and reported, not gated, in P1 | manual + trace, after owner approves the download |
| F16 | Accessibility | WCAG 2.2 AA on search, film and report pages; keyboard-only flow A→D | axe + manual |

### 3.3 Benchmark fixtures

09 owns frozen benchmarks. For the frontend, 08 will need from 03 a golden tokenizer file and the pilot queries with
their BM25 top-20 from the Python index, so F5 and F10 compare like with like.

### 3.4 Dense measurement plan (blocked on owner approval of one ~0.6 GB download)

Measure in desktop Chrome (WebGPU) and Firefox/Safari (WASM): download time, model load time, peak memory
(`performance.measureUserAgentSpecificMemory` where available, else Task Manager), per-query latency (p50/p95 over
54 pilot queries), and cosine agreement between ONNX q4f16 query vectors and the offline bf16 query vectors for the
same texts, plus pilot R@10 with browser-made queries. Also record which HF hosts are contacted (for the CSP) and
whether anonymous CORS fetches succeed. Results go into this file as Measured or the dense mode is dropped.

## 4. UX rules

### 4.1 Scores and uncertainty

- No percentages, probabilities, "confidence %" or 0-1 numbers in lists or headers while `calibrated` is false
  (role 08 "must not"; EF §4). Lists show rank and how a result was found. Scores appear only under "Technical
  details" with "relative score, not a probability".
- No score bars or gauges either: a bar reads as a probability. Distinctiveness is given as corpus counts in words.
- Label chips use neutral colours. No red/green, no warning icons on similarity labels.

### 4.2 Wording

- The banned list in EF §4 applies to every UI string and generated sentence: plagiarism, copied, stolen, ripped off,
  lifted from, knock-off, theft, infringement, proven or confirmed inspiration, "inspired by" (except a cited
  external quote). Enforced by test F12 and a runtime check that blocks rendering of a report string that matches.
- Required phrases come from EF §4: "Both synopses describe…", "Film A's synopsis describes X; Film B's describes
  Y", "No documented link was found. Text similarity does not indicate influence."
- UI strings live in one file (`web/src/ui/strings.ts`, planned) so 06 can review all wording in one place.

### 4.3 Honest states (fixed messages, each a fixture test)

| State | Message |
|---|---|
| Insufficient evidence | "Insufficient evidence: [reason]. This is not a finding that the films are different." Reasons: synopsis under 150 characters, boilerplate synopsis, fewer than one quoted match. |
| Not in source | "The synopsis of [film] does not describe [the ending / a turning point], so this cannot be compared." Never shown as a difference. |
| No differences | "No comparable differences found in the available text." |
| No Story DNA yet | "Story elements have not been extracted for this film yet. Only search-based similarity is shown." |
| Non-English query, dense off | §1.2 item 5 |
| Zero BM25 results in English | "No synopsis in the catalogue shares these words. That does not mean no similar film exists: keyword search only finds shared words." |
| Scene level | "Scene-level verification cannot be performed: no scene text is available." |
| Film outside the published set | "This film is not in the published set ([reason from 02's exclusion list])." |
| Dense failed | "Semantic search could not be loaded ([reason]). Keyword results are shown." |

### 4.4 TMDB attribution and provenance

- Every page footer: "This product uses the TMDB API but is not endorsed or certified by TMDB." with the approved
  TMDB logo linking to themoviedb.org (wording Sourced from `DATA_NOTICE.md` via licensing.md §1; logo file and
  placement rules Unverified, owner question 5 in licensing.md §5).
- Every quoted synopsis carries "Source: TMDB overview, snapshot 2026-12-15" and a link to the film's TMDB page.
- Credits page (owned with 10): TMDB notice and logo, snapshot date, model licences (Qwen3-Embedding Apache-2.0 if
  dense ships; qwen2.5:7b Apache-2.0 as the offline extractor), Wikipedia/CC BY-SA notices only if that source is
  approved, and a plain statement that the site does not claim or detect plagiarism.
- "How it works" page: what each mode does, the data limits (premise-level synopses, endings rarely present,
  English-only keyword search, 22% of films comparable at most, 04 §5), and the privacy notes.

### 4.5 Poster sources: TMDB only; proxy fallback off behind a build-time flag (owner decisions 2026-12-23; Implemented in `web/`, not committed)

- Only source: `https://image.tmdb.org/t/p/<size><path>` (`util.js posterUrl`), built only from a path that passes
  `POSTER_PATH_RE` and a size in `POSTER_SIZES`; anything else gives no image.
- **Flag.** `export const POSTER_PROXY_ENABLED = false;` in `web/js/poster-proxy.js` (re-exported by `util.js`). It
  is false in every environment. There is no runtime, URL, storage or environment switch. With it false:
  `createPosterSource` never calls `posterFallbackUrl`, so no wsrv.nl URL is built or requested; `next()` always
  returns null; sessionStorage is never read or written (`posterSource()` does not even look it up). The wsrv.nl
  code is kept for possible future use, isolated in `poster-proxy.js` (`POSTER_PROXY_BASE`, `proxyPosterUrl`) and
  the flag-guarded branches of `createPosterSource`. `web/test/run.mjs` checks that `poster-proxy.js` is the only
  shipped file naming wsrv.nl, the only one assigning the flag, and imported only by `util.js`, and that shipped
  code never passes `opts.proxy` (a test-only override).
- **Enabling it needs all four, on purpose:** (1) a source edit of that one line to `true`; (2) a CSP edit adding
  `https://wsrv.nl` to `img-src` in `web/index.html` (without it the browser blocks the request and the title card
  shows); (3) 10's checker config (`config/site.toml` `[features] poster_proxy = true` with an owner approval date);
  `check_site.py` fails any site whose shipped JS assigns the flag anything but `false` or whose CSP names an image
  proxy host unless that is set; (4) privacy notices rewritten for two recipients and reviewed by 06, and the
  licensing item resolved (licensing.md §8.3 item 9). The `run.mjs` CSP and source-scan tests fail on (1) or (2)
  alone, so the change cannot slip in unnoticed.
- **Timer (independent of the proxy).** `util.js createPosterSource(...).load` is a pure per-image state machine
  with an injectable clock. When the lazy `<img>` comes within 300 px of the viewport (`whenVisible`), a
  `POSTER_TIMEOUT_MS` (4,000 ms) timer starts. Flag off: if TMDB has neither loaded nor errored by then, nothing is
  cut off and nothing switches; the state becomes `slow` and the title card stays visible (img opacity 0) until TMDB
  loads (`done`, fade in) or errors (`gone`, img removed, card stays). The timer is cleared on load, error, or when
  the img has left the page (no `slow` then).
- **Observing it in a browser.** `components.js poster()` sets `data-poster-state` on the `.poster` box:
  `tmdb` (loading) → `slow` (timer fired) → `done` or `gone`. A timer that fires also records a User Timing mark
  `sf:poster-timeout` with `detail: {path, size}` (DevTools Performance panel, or
  `performance.getEntriesByName("sf:poster-timeout")` in the console). Checked in headless Chrome 159 with
  TMDB requests held by CDP `Fetch` (§ "P2B poster proxy flag" in `P2A-08`).
- Flag on (tests only today): the earlier behaviour. A TMDB timeout switches that image to
  `https://wsrv.nl/?url=` + `encodeURIComponent("image.tmdb.org/t/p/<size><path>")`; a real TMDB error, or
  `POSTER_TIMEOUTS_TO_SWITCH` (2) consecutive timeouts, switches the session (`sessionStorage["sf-poster-fallback"]`);
  a TMDB success resets the count; a late TMDB answer after a switch is ignored; a failed proxy copy removes the img.
  States add `fallback`.
- `components.js poster()` is the only place posters are rendered; it keeps `loading="lazy"`,
  `referrerpolicy="no-referrer"`, `decoding="async"` and the 2:3 box. `posterSrcset` is unused by the UI and TMDB-only.
- CSP `img-src` is `'self' https://image.tmdb.org` (no wsrv.nl, no `data:`).
- Privacy (06 P2B M1 wording): the footer and `strings.js posterNotice` say TMDB's image server receives the IP
  address and the poster addresses; the About privacy note names GitHub (host: IP and requested files) and TMDB
  (IP, browser type, poster addresses, so which films were viewed). No proxy is named.

## 5. Asset budget, frontend share

| Item | Size | Label | Loaded |
|---|---|---|---|
| Shell (HTML, CSS, JS, workers, strings) | target ≤ 300 KB gzip | Estimate (target) | first visit |
| fflate fallback | ~10 KB | Estimate | only if `DecompressionStream` missing |
| Fonts | 0 (system fonts) | design | – |
| TMDB logo, icons | < 50 KB | Estimate | first visit |
| onnxruntime-web WASM/JS | 10-25 MB | Unverified (SA §6) | dense opt-in only, counts against Pages bytes |
| Data (titles, neighbours, BM25, Story DNA, reports, vectors) | see SA §6, 02 §5, 04 §4.2 | – | lazy, owned by 02/03/04/06/07 |

## 6. Dependencies

- **06** *(pending)*: final report schema; whether labels ship per neighbour pair; the browser-mode label
  restriction (04 §4.3); handling of spans beyond the 600-character excerpt (§1.4.3); review of `strings.ts`.
- **07** *(pending)*: shard layouts (titles, metadata id-blocks, neighbours, BM25, Story DNA, reports), client
  manifest fields (BM25 parameters, query instruction prefix, model pins and SHA-256), whether per-file hashes stay
  out of the client manifest (§2.3), quote checksums.
- **03**: golden tokenizer fixture, pilot queries with Python BM25 top-20; query instruction string.
- **04**: exporter converts offsets to UTF-16 and handles the 600-character cut.
- **10**: CSP final form, credits page, confirmation that the HF hosts are acceptable in `connect-src`, assembly of
  `web/` into `_site/`.
- **Owner**: approve dense opt-in via HF Hub (SA §7.1); approve the ~0.6 GB ONNX download for §3.4; TMDB logo and
  attribution wording; overviews published at ≤ 600 characters (without them, quotes and reports cannot be shown,
  04 §4.1).
- **09**: formalise §3.2 as acceptance tests.

## 7. Open issues

1. Spans beyond the 600-character excerpt (§1.4.3): affects up to 33,214 pool films (02, Measured count of
   overviews ≥ 600). Needs 04/06/07.
2. Dense search viability is entirely Unverified until §3.4 runs.
3. Whether Pages gzips binary types, serves `.gz` with `Content-Encoding`, and its real `Cache-Control` (10 to
   measure on the first private deploy).
4. Deploying ~4,400 data files within the 10-minute limit is Unverified (SA §2).
5. Browser versions in §3.1 are from memory and must be checked.
