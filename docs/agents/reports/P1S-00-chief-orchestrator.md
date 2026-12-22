# P1S-00: proof slice, consolidated report (chief-orchestrator)

Date: 2026-12-22. Branch: `p1-proof-slice` (not committed, not pushed). Labels: **Measured** (command or report
cited), **Sourced**, **Estimate**, **Unverified**. "Re-checked" means 00 re-ran it independently.

## 1. Verdict

The static architecture (ADR 0002, ADR 0003) works end to end on 5,000 films on this laptop. The steps were: TMDB
snapshot (read-only), sample, Qwen3 + BM25 neighbours, content-hashed static shards, and a plain-JS page that reads the
shards in a Web Worker with no model and no server. Laptop latency targets pass by wide margins. Not yet proven:
1. **A real deploy.** It is prepared but not run, and needs the owner's approval.
2. **A real phone.** Throttled emulation misses two phone targets.
3. **Real posters.** Zscaler blocks `image.tmdb.org` on this network.
4. **Full-catalogue scale.** Only estimated.

## 2. What was built

| Step | Owner | Output | Key result |
|---|---|---|---|
| Sample | 02 | `pipelines/corpus/p1s/`; `data/corpus/proof-s5000/` | 5,000 pool films (pilot 53, eval_pair 32, indian_pair 123, fill 4,792), with Indian languages at their pool share. 142 of 179 eval pairs have both films inside. 9 pilot members are outside the pool (overview < 150). Measured; counts re-checked |
| Retrieval | 03 | `experiments/retrieval/p1s/`; `data/index/proof-s5000/` | Qwen3 document vectors: 387 reused from the P1 cache, 4,613 new at 50.3 films/s. BM25 with N 5,000. Neighbour lists use `rrf-60-bidir`, k = 50 (250,000 rows). Golden tokenizer and BM25 files. Measured; selftest re-run |
| Export | 07 | `src/storyforensics/export/`, `tests/unit/export/` | Build `2026-12-15-fbdc9429-s5000-dirty`: 5,121 files, 4,321,544 B stored. 38/38 validation checks pass. Re-export is byte-identical. Measured; hashes, allow-list and one neighbour decode re-checked |
| Page | 08 | `web/` (52,909 B without tests) | Modes A and B, posters, honest states, attribution, noindex, CSP. `node web/test/run.mjs`: 672 passed. Measured; re-run, and checked in the built-in browser |
| Acceptance | 09 | `docs/qa/P1S_ACCEPTANCE_RESULTS.md`, `tests/e2e/`, `tests/integration/scan_published.py` | See §3 |
| Deploy plan | 10 | `deployment.md` §12, `infra/pages/` (draft workflow, `assemble.sh`, `check_site.py`), `config/site.toml` | 25 checker tests pass (re-run). Nothing deployed |

## 3. Measured performance (09; Apple M4 Pro, Chrome 159 headless, local `http.server`, old pre-poster build)

| Item | Result | Target |
|---|---|---|
| Landing transfer | 49,807 B, 12 requests | ≤ 5 MB (C12) / ≤ 1.5 MB (§2.6) / ≤ 300 KB (08): pass |
| First film page, data | 105,336 B, equal to 07's own figure | none |
| First 3-term query | BM25 files 99,338 B (equal to 07's figure); whole query 251,986 B in 27 requests | none; snippets cost 2.5x |
| Neighbour list, cold: unthrottled / `lan4g` / `slow4g` | 8.7 ms / 345 ms / 2,290 ms | laptop ≤ 1 s pass; phone ≤ 2 s **fail (emulation)** |
| Free-text query, cold p95: unthrottled / `lan4g` / `slow4g` | 35 ms / 946 ms / 6,349 ms | laptop ≤ 2.5 s pass; phone ≤ 4 s **fail (emulation)** |
| Warm query | 1.4 ms (repeat), 14.4 ms (new words) | ≤ 0.3 s pass |
| Golden BM25 top 5 through the UI | 3,194 / 3,200 | 100 %: **fail (B1)** |
| Neighbours of 20 random films vs parquet | 20 / 20 | pass |
| Third-party requests, console errors, banned words, `%` | 0 / 0 / 0 / 0 | pass (pre-poster shell) |

The emulation throttled CPU on the page but not in the worker, so the throttled numbers understate the CPU cost.
On the poster build, 00 ran 09's allow-list scanner: 0 findings. 10's `check_site.py` gives 1 error, the `-dirty`
build id only.

## 4. Bugs and findings (owner, action)

1. **B1 (08).** Term-shard fetches sometimes fail with a connection reset, and the engine never retries. The page
   says honestly which words were not searched, but the ranking is then wrong. 09 found the likely cause: the
   backlog of 5 in `python -m http.server`, since a backlog of 128 gave 0 failures in 2,000 queries. Fix: retry each
   failed shard once or twice, and document a better local server (10). Whether Pages over HTTP/2 shows this is
   Unverified.
2. **Snippet cost, F-1 (08).** The first query also loads cards and up to 20 films shards for snippets, about 64 % of
   the throttled wait. Fix: show the ranked titles first, then fill in the snippets.
3. **"Found by: not recorded" (03 + 08).** 7,429 of 250,000 neighbour entries (3.0 %) have neither the BM25 nor the
   dense bit set. They reach the fused top 50 without being in either method's own top 50 (Measured by 00). The
   wording should say so, for example "ranked by combined score", or the bit definition should change.
4. **Fusion vs dense (03; the benchmark decides).** On this sample, dense alone finds more remake candidates (47 of
   59) than fusion (42). Fusion also lets in more hard negatives (6 of 13 vs 4). This sample is not comparable with
   `sfb-v1`. No change before the benchmark.
5. **Validated remakes far down the lists.** Drishyam ml→hi ranks 453/376 and ml→kn 566/745. Pokiri/Wanted ranks
   95/69. Cross-language remakes need the benchmark and possibly the reranker.
6. **X31 (01).** Two films have identical overviews (369865/496635), so they trivially retrieve each other. 01 should
   drop or tag the pair.
7. **Accessibility (08).** A-1: the tabs have no arrow-key behaviour. A-2: the search view has no heading. N-1:
   `web/test/` is published (10's `assemble.sh` copies all of `web/`).
8. **Sample builds are deployable only as tests (00 decision needed).** `backend.md` §1.3 says `-s<N>` builds are
   never deployed. 07 and 10 added an explicit test-only path instead (`--allow-test`, `check_site --mode test`).
   I accept this for the proof slice. A dirty build is still refused, so a commit and a rebuild are needed first.
9. **Size correction (07).** Neighbours cost 257.5 B per film as exported, so about 72 MB for the full pool, not
   43 MB (`backend.md` §2.4).
10. **`.gitignore` (fixed by 10).** `data/` also hid `docs/data/`, so 02's P0/P1 data docs were never committed. They
    are now in the branch.

## 5. Owner decisions recorded today
- **Posters:** hot-linked from image.tmdb.org, never rehosted. Implemented in the slice as the films key `p`
  (format 2), with lazy loading and no referrer, a placeholder, a CSP limited to that host, and a privacy line.
  Licensing (`licensing.md` §3a) is updated; TMDB's image terms are Unverified (Zscaler).
- **Fonts:** self-hosted SIL OFL fonts are allowed.
- **Users:** viewers and researchers.
- **Scope:** visitors can explore all films, lazy-loaded. 02's options are 1,036,691-1,219,849 films (E1-E6;
  Measured). 07's sizing for E1 (Estimate): about 413-511 MB and about 10,140-12,970 files. That fits the 1 GB
  Pages limit but exceeds 10's 10,000-file guard. It also needs a new films shard key (`mod 2048`, schema 2) and an
  ADR, owned by 00 in P2.

A parallel UI design session (branch `ui-design`) builds the presentation layer on 08's engine, with the split
agreed by message.

## 6. Owner questions
1. **Approval to commit** `p1-proof-slice`. This is needed for a clean build id and a passing `check_site.py`.
2. **Test deploy.** Needed: a GitHub account or org with a Pro or Team plan, acceptance that a Pages site is public
   even from a private repo (Sourced, GitHub docs), the payload choice (real data, data without overviews, or
   synthetic), and approval of each step (`deployment.md` §12.8).
3. **Scope of "all":** films only (1.29 M), or TV too (239,025)? Which explorable set (E1-E6)?
4. **Reference laptop and phone** for real-device numbers (open since P1).
5. **Order of the full-pool steps:** the Qwen3 embedding run (about 96 min, Estimate), and 03's scalable kNN (S5
   compares every film with every other, so it won't scale as written).

## 7. Not checked
A real Pages deploy (compression, cache headers, HTTP/2, deploy time); real phones; Firefox and Safari; screen
readers and contrast; real TMDB poster images and their bytes; 09's browser run on the poster build (only the
scanner and the checker were run there); full-catalogue sizes (Estimate only); TMDB terms (blocked).

## 8. Completed / Pending / Blocked
- **Completed:** steps 1-4 of the proof slice; posters; full-catalogue counts and sizing.
- **Pending:** B1 retry, snippet ordering, "not recorded" wording, A-1/A-2 (08); X31 (01); 09's re-run on the poster
  build; ADR for full-catalogue explore and posters (00, P2).
- **Blocked:** the deploy (owner approval); real poster check (Zscaler); real-device tests (owner question 6).

## 9. Addendum (later on 2026-12-22): commits, bug fixes, new UI

**Owner decisions.**
- Commit the branch.
- Films only (no TV).
- The explorable set is E1 (1,219,849 films).
- Adopt the UI session's design.
- Headline: "Find films that tell a similar story, and see the evidence."
- Finish with what is complete.

**Commits on `p1-proof-slice`** (none pushed):

| Commit | What it holds |
|---|---|
| 937d5b7 | the proof slice |
| e6a3d6e | bug fixes |
| c74eb25 | the UI, fast-forwarded from `ui-design` |
| ef05c71 | UI integration |
| 4ec9eb2 | 06's wording fixes and the sidecar guard |
| final commit | 09's partial re-run, this addendum and the status update |

**Fixed and re-checked by 00:**
1. **B1:** fetches retry on network errors. 09 measured the golden top 5 correct with 1-2 resets per shard.
2. **Progressive search:** ranked titles show first, then snippets.
3. **"Found by":** the label reads "combined ranking only", with a legend.
4. **Accessibility:** the mode switch uses links with `aria-current`, and the search view has headings.
5. **Publishing:** `web/test/` and dev tools are not published, and `infra/pages/serve.py` replaces
   `http.server`.
6. **Evaluation rule 6:** copied overviews are excluded from recall. This covers X31 and *Shall We Dance?*.
7. **Story DNA kept off the site:** the dev Story DNA sidecar can't be deployed (`assemble.sh` skips it and
   `check_site.py` rejects it).
8. **06 must-fix items:** M1-M6 fixed, and M7 is enforced by item 7.

**Clean build.** `2026-12-15-8150f71e-s5000` (no `-dirty`). 10's `check_site.py` reports ok:true, 0 errors and
0 warnings on the assembled site (5,164 files). It is still marked `test_only` because it is a sample.

**Test counts at 4ec9eb2** (re-run by 00):
- `web/test`: 862 pass.
- UI tests: 14 pass.
- `infra/pages`: 41 tests OK.
- Export unit tests: OK.
- Sample checks: ALL PASS.

**New-UI performance.** Partial results, in `docs/qa/P1S_ACCEPTANCE_RESULTS.md` "Re-run 2":
- Laptop and `lan4g` targets pass.
- Landing is 357,682 B raw, over 08's 300 KB raw target. The gzip figure is an Estimate.
- The first film page is about 485 KB in 53 requests, 3.2x the old page. This is finding N-2 for P2.

**Still open:**
- 09's remaining checks: `slow4g`, warm repeats, golden queries × 20 and the wording/keyboard scans on the new UI.
- 06 re-reviews the changed strings before any deploy.
- 00 reviews ADR 0004 (Proposed).
- 00 writes the ADR for E1 explore.
- The test deploy needs the owner's answers (`deployment.md` §12.8).
- Real phone and reference laptop; real poster check off Zscaler.
