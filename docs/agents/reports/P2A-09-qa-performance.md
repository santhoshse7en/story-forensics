# P2A-09 qa-performance: browser timings on the 50K build and the live synthetic site

Owner: 09. Date: 2026-12-22. Branch `main`, working tree. Nothing committed or pushed. `web/` and the builds were not
changed. Full numbers, commands and target verdicts: `docs/qa/P2A_50K_RESULTS.md`.

## Objective

Measure page loads, title search, BM25 synopsis search and the Explore first screen on the local 50K schema-2 build
(cold and warm; unthrottled, `lan4g`, `slow4g`), and the same flows on the live Pages site with real CDN timings.
Compare with the P1 acceptance targets and P1S results.

## Files inspected

Role file, `AGENTS.md`, `PROJECT_STATUS.md` (P2A), reports P2A-00, P2A-07, P2A-08, P1S-09,
`docs/qa/P1_ACCEPTANCE_CRITERIA.md` §2.6, `docs/qa/P1S_ACCEPTANCE_RESULTS.md`, `tests/e2e/{cdp,p1s_ui}.mjs`,
`web/ui/views/{explore,investigate,film}.js`, `web/ui/{components,data,copy}.js` (selectors, timing marks),
`infra/pages/serve.py` and `synth_site.py` (read only), `data/_site_s50000` manifest and indexes, the 50K corpus
parquet (title queries), the live manifest and kind indexes.

## Files modified

| Path | Change |
|---|---|
| `tests/e2e/cdp.mjs` | `idleOrigin` option (idle detection on a remote site); records CDP response timing, protocol, `x-cache` |
| `tests/e2e/p2a_50k.mjs` (new) | scenarios landing, film, explore, title-cold, title-typed, bm25-cold, bm25-warm, probe |
| `tests/e2e/p2a_live_curl.sh` (new) | per-request curl timings for the live site (new vs reused connection) |
| `docs/qa/P2A_50K_RESULTS.md` (new) | results, commands, verdicts, findings |
| this report | |

## Results (Measured; M4 Pro, Chrome 159 headless; median / p95)

| Measure | none | lan4g (laptop) | slow4g (phone proxy) | Target | Verdict |
|---|---|---|---|---|---|
| Landing usable | 29 / 32 ms; 550 KB, 42 req | 842 / 857 ms | 5,467 / 5,479 ms | ≤ 2.5 s / ≤ 5 s | Laptop pass, phone fail |
| Jaws 578: 10 neighbours | 51 / 64 ms; data 7 files 422,941 B | 1,772 ms | 11,810 ms | ≤ 1.0 s / ≤ 2.0 s | **Fail** both |
| Non-pool 2856 | 41 / 48 ms; data 4 files 101,519 B | 1,221 ms | 8,326 ms | - | Recorded |
| Explore first screen | tile 43 ms; 2.24 MB, 59 req (17 films shards = 1.75 MB for posters) | 1,238 ms; settled 4.3 s | 8.2 s; settled 21.8 s | - | Recorded (F1) |
| Title search cold (34 queries) | 49 / 70 ms; 67.5 KB, 2 files | 277 / 306 ms | 1,528 / 1,538 ms (12) | ≤ 1.0 s / ≤ 2.0 s | Pass |
| Title keystroke, cached / new leaf | 0.9 / 2.2; 13 / 25 ms | 1.5 / 3.9; 148 / 297 ms | not run | warm ≤ 0.2 s | Pass cached; p95 over on new leaf |
| BM25 cold: list / row 1 / rows 1-10 titled | 27 / 52 / 131 ms (p95 32 / 59 / 153) | 465 / 1,128 / 2,047 (p95 572 / 1,181 / 2,216) | 3,030 / 7,037 / 12,856 (p95 3,719 / 7,629 / 13,650) | p95 ≤ 2.5 s / ≤ 4 s | Laptop pass; phone fail for titles |
| BM25 bytes per cold query | 1.26 MB: BM25 files 229 KB + 10 films shards 1.0 MB | 1.35 MB | 1.37 MB | - | F2 |
| BM25 warm repeat p95 (list / row 1) | 12 / 35 ms | 15 / 59 ms | 14 / 47 ms | ≤ 0.3 s / ≤ 0.8 s | Pass |
| Golden top 5 | 30/30 cold, 20/20 warm | 10/10, 20/20 | 10/10, 20/20 | all | Pass |
| Console, failed requests | 0, 0 | 0, 0 | 0, 0 | 0 | Pass |
| Live landing (50K-shape synthetic) | cold edge 4,079 ms; warm edge 688 ms; 441 KB wire | - | - | ≤ 2.5 s | Pass warm edge, fail cold edge (n = 1 each) |
| Live CDN TTFB per file | MISS 408 ms median (new conn.); HIT 24-29 ms (reused h2) | - | - | - | No 5xx, no retries in ≈ 380 requests |

## Findings (details in the results file)

F1 posters cost a films shard each (Explore 78 % of bytes; title session 5.6 of 7.3 MB). F2 synopsis row titles cost
~1 MB per query, 4x the BM25 files. F3 cold pool film page misses the 1 s laptop target (cards 41 % of its data; 4.2
MB at full scale, 07 Estimate). F4 engine modules and the manifest are fetched twice (main thread and worker). F5
phone emulation fails three targets. F6 the live synthetic site's data does not match the reader (ids not in their
`id mod 84` shard, titles index not key-range, no `format_version`), so film, title and synopsis flows fail there.
F7 a cold Pages edge adds ≈ 300-450 ms per file.

## Completed

- Part A: all requested measurements on the 50K build, three profiles, cold and warm, golden checks.
- Part B: landing, Explore, film, title and synopsis on the live 50K-shape synthetic site (laptop, cold, 1-2 runs
  each) plus 90 curl timings. About 380 live requests in total.

## Pending

- Re-run part B end to end after 10 fixes `synth_site.py` (F6), and on a full E1-shape deploy if one goes live.
- `slow4g` typed title search; the defined F2 session; a true peak heap.

## Blocked

- Posters: image.tmdb.org is blocked here (Zscaler). Unverified.
- Real phones and a reference laptop (owner question 6); Firefox and Safari (no installs approved).

## Dependencies

08 (F1, F2, F4), 00 with 07/08 (decision B, proposal A, C12 for F2/F3), 10 (F6), owner (devices, another network for
posters).
