# Project status

Last updated: 2026-12-22 by 00. Phase: **P2A 50K engineering proof done; gate report waiting for the owner** (plan and owner decisions:
`docs/agents/reports/P2A-00-chief-orchestrator.md`). P1 proof slice is on `main`.

## P2A (owner approval 2026-12-22)
- Decision 1: no TMDB-derived bulk data in the public repo; `deploy` = approved deployable data only; no public
  full-data deploy before the licensing assessment is approved. Recorded in ADR 0005 (now Accepted with conditions).
- Decision 2: the three deploy files were already on `main` and `origin/main` (6307589). 00 re-ran tests: publish
  17/17, checker+server 41 OK. 10 fixed 4 defects, added `rollback_branch.sh`, `synth_site.py`; check_site verifies synthetic content
  (00 must-fix). 00 re-ran: publish 60/60, check_site+serve+synth 51 OK. Committed f2d58ba on `main` (not pushed). No `deploy`
  branch exists. E1 count corrected in ADR 0005 to 1,219,849 (7 films have `video IS NULL`).
- Decision 3: 50K proof, local only. Wave 1 running: 02 sample (`data/corpus/proof-s50000/`), 10 infra review,
  licensing update, synthetic-site generator. The public deploy-time test runs on a throwaway `pages-test` branch of this
  repo (owner chose this over a new repo), synthetic data only; the owner confirms the push and the Pages switch. 03 embeds the pool films in the sample (no full-pool run).
- 02 done: `data/corpus/proof-s50000/` (build `2026-12-15-009635ca-s50000-dirty`): 50,000 films, all 5,000
  proof-slice films, all 179 eval pairs, 11,485 pool, 38,603 with poster; every stratum within 0.05 points of E1.
  00 re-checked counts with pyarrow and re-ran `check_e1_sample.py` (ALL PASS). Records are 165.9 B gzip (07 shape),
  not ADR 0005's 145.8 B: E1 film records ≈ 205 MB (Estimate). 03 done
  (`P2A-03`): 6,063 new Qwen3 vectors (51.5 films/s; 422 reused), k=50 lists for 11,485 pool films (00 re-checked:
  50 each, no self, all in pool), BM25 over 40,478 films (73,240 terms, 4.37 MB parquet). Sample-only remake recall
  fwd k=50 20/27 (not sfb-v1). S5 is O(N²): needs blocked top-k before any full-pool run. 07 done (`P2A-07`): build
  `2026-12-15-d19561ee-s50000-dirty`, schema 2, 298 files, 15,411,475 B (00 re-counted), validation 49/49, s5000
  byte-identical. Film record 170.2 B gzip. E1 projection ≈ 376 MB, ≈ 7,300 files (Estimate). Title index uses key
  ranges, not 2-char prefixes (ADR 0005 table to update). Open (00 with 03/08): A BM25 docs file 3.6 MB at full scale
  per first query; B result-row titles; C cards file 4.2 MB (C12). 08 done (`P2A-08`): reader
  schema 1+2, title index search, non-pool pages labelled, lazy row titles; web 986 passed, UI 14 pass (re-run by
  00). 00 checked in the built-in browser (`p2a-s50000` launch config, port 8742): non-pool film 2856 labelled
  "Outside the analysed pool", Jaws shows ranked list, console empty. Open: posters cost a films shard each (~100 KB;
  first Explore screen 1.93 MB, Measured headless by 08), new strings need 06 review. 10 done: schema 2 in config/check_site
  (42+6+13 OK, publish 60/60); synthetic sites (a) 50K shape 343 files 15.85 MB, (b) E1 shape 7,297 files 375.9 MB,
  both 0 check errors. 00 verified `pages-test` (736676e, parentless, 344 files, ids ≥ 1e9, no `p`) and pushed it to
  origin 2026-12-22T16:27Z (14 s, owner-approved, option 1). Pages deploy of the 50K-shape
  synthetic site (Measured, public Actions API + curl): first run built `main` by mistake (setting not saved; 67 s,
  deploy only, no data in `main`). `pages-test` run 51112472522: created 16:40:23Z, build 11 s (no Jekyll, upload
  3 s), deploy 5 s, run done 16:41:17Z, first 200 on a films shard 16:41:16Z: **53 s save-to-live** for 344 files /
  15.9 MB; git push 14 s. All 343 files fetched back with HTTP 200 (00); live site loads, console empty. Note: the
  synthetic mirror shows 14,746 pool / 49,328 films, not 11,485 / 50,000 (synth_site count fidelity; 10 to fix).
- Full E1-shape synthetic deploy (Measured, owner-approved push): 7,298 files / 375.9 MB, commit e2d0928. First
  push failed after 61 s ("remote end hung up"); retry with `http.postBuffer=1 GB` took 82 s (done 17:17:53Z). Run
  51120894830: created 17:17:54Z, build 22 s (upload 13 s), deploy 26 s, manifest live 17:18:59Z: **~66 s
  push-to-live**, far under the 10-minute limit. Fetch-back of all 7,297 files at 16 parallel: 7,294 HTTP 200, 3
  transient 503 (second pass: 6 different 503/connection errors, all 200 on retry). Readers need retries (08 has 2).
  The repo now holds ~376 MB of synthetic objects until `pages-test` is deleted and GitHub GCs.
- Rollback timing (Measured, 2026-12-22): `rollback_branch.sh pages-test` local swap, push 20 s (objects already
  on remote), done 17:52:18Z, rolled-back site live 17:53:03Z: **~45 s push-to-live**.
- Roll-forward FAILED. **Finding (blocks production deploys from this network):** a parentless deploy commit makes
  git re-send every blob, because push only treats a parent commit's tree as known to the remote
  (`git pack-objects --revs --thin --sparse` for e2d0928 ^<commit with the identical tree> = 374.7 MB, Measured).
  So every release re-uploads the whole site (~376 MB), even an unchanged one. Uploads here die at ~58 s ("curl 56
  Connection died"); 80 MB chunks passed at 28-36 s, then all failed for ~10 min. The live site stays on the 50K
  shape (736676e); local refs re-aligned. Temp branch `sf-upload-tmp` created and deleted. Needs an ADR 0005
  change (10/00): e.g. deploy commit with the previous deploy as parent (dedup; periodic squash), or an upload path
  that does not go through this proxy.
- 09 done (`P2A-09`, `docs/qa/P2A_50K_RESULTS.md`; emulated): laptop passes except cold pool film page 1.77 s
  (target 1 s); phone profile fails landing 5.5 s, neighbours 11.8 s, titled synopsis rows 7.6 s; golden 30/30.
  Synthetic site does not match the reader (F6), so live flows were timed at network level only.
- Push fix prototype (10, 2026-12-23): `publish_branch.sh` incremental by default (parent = current tip), upload
  stones ≤ 60 MB to `<branch>-upload`, rollback as forward commit, `squash_branch.sh`; `synth_site.py --faithful`
  fixes F6 (reader checks 8/8). Measured pack: unchanged E1-shape re-publish 223 B, 5 % shards 20.4 MB (parentless
  374.7 MB). 00 re-ran: publish 89/89, infra 62 OK, own scratch check 222 B. ADR 0005 Amendment 1 Proposed; real
  push test done (owner-approved, 2026-12-23, Measured, synthetic only): full E1 shape on top of the 50K shape in
  6 stone pushes of 19-21 s + release push 9 s + cleanup 1 s, 0 retries; live 70 s after the release push. Stone
  pushes to `pages-test-upload` started no Pages build. Unchanged re-publish: 248 B, push 1 s (its build was
  cancelled by the next push). 5 % shards changed: 20.4 MB pack, push 10 s, live 62 s after. Rollback: 263 B, push
  1 s, live 75 s after; roll forward: 267 B, push 2 s, live 79 s after. Remote: pages-test 703327f, previous c684764.
- wsrv.nl poster fallback (owner, 2026-12-23; ADR 0004 Amendment 1): TMDB first, wsrv.nl after a failed load
  (session-sticky), title card if both fail. 08 web/ (web 1036 passed), 10 CSP allow-list + checker (45 tests),
  privacy (deployment.md §9a) and licensing §8.3 item 9. 00 set index.html `img-src 'self' https://image.tmdb.org
  https://wsrv.nl` (no `data:`; 08's test rejects it and the site uses none). 00 saw **real posters for the first
  time** in the built-in browser via wsrv.nl (compare 10775/1422). The first fallback waited 6-14 s for the TMDB
  load to fail on this network (Zscaler), so the first poster is slow here. New notice strings need 06 review.
- **New TMDB snapshot 2026-12-22** (owner, 2026-12-23): `cinematic.sqlite` replaced; old 2026-12-15 kept as
  `cinematic.previous.sqlite`. 00 diff (read-only, by tmdb_id): films 1,290,468 (+4,133 new, −895 removed), 1,483
  overviews changed (1,107 ≥ 150 chars), 878 titles, 4,604 posters; E1 1,222,899. Existing builds stay on
  2026-12-15. 02 refreshing: snapshot read from `_meta`, pool flags rebuilt, new 50K sample, eval-pair impact.
  Then 03 (incremental vectors via text-MD5 cache, neighbours, BM25) and 07 (re-export).
- Poster 4 s timer (08, `POSTER_TIMEOUT_MS` in web/js/util.js; session switch after a real error or 2 timeouts):
  web 1062 passed, UI 14 (re-run by 00). Owner confirmed in their Chrome (Zscaler): posters in about 4 s.
- Gate report: `P2A-00` "Gate report". Full export not started; waiting for the owner.
- Poster URL loading: Unverified here (Zscaler blocks image.tmdb.org).

## Current state
- Organisation: 11 agents defined (`.agents/roles/`, `.claude/agents/`), ownership and ADR 0001 in place.
- P0 deliverables from 01, 02, 03, 06, 10 written; key numbers independently verified by 00.
  Consolidated report: `docs/agents/reports/P0-00-chief-orchestrator.md`.
- No product code. Experiments only in `experiments/retrieval/p0/`. Nothing committed yet.
- Source DB untouched (read-only access only).

## Verified facts (00)
- Films 1,287,230; TV 239,025; snapshot 2026-12-15. Overview ≥ 40 / 150 / 300 chars: 1,036,958 / 717,711 / 359,314.
- Narrative pool (runtime > 40, not adult, not genre 99, overview ≥ 150): 305,122. 77,222 pool films have no genre.
- Existing MiniLM top-200 lists only contain ≥ 25-vote titles; not usable as the retrieval layer.
- Pilot (n = 27): hybrid BM25 + MiniLM beats either alone; cosine can't separate remakes from shared tropes.

## Decisions (owner, 2026-12-22; ADR 0002)
Name final: Story Forensics. Public static site on GitHub Pages, no backend; offline intelligence factory builds all
data. Movies only; `video = 1`, extras and non-narrative entries excluded (reasons kept). Wikipedia conditional on a
licensing assessment. Benchmark Qwen3-Embedding-0.6B + Qwen3-Reranker-0.6B (downloads approved); qwen2.5:7b for
offline extraction. Pilot pairs validated before benchmark use.

## P1 wave 1 results (done 2026-12-22)
- 03 (pilot n = 27, 20,059-film candidate sample, not a benchmark; R@10 re-computed by 00 from
  `experiments/retrieval/p1/results/per_pair_wide.csv`): BM25 0.556, MiniLM 0.519, mpnet 0.593, Qwen3-Embedding
  (instruction) 0.778, RRF BM25+Qwen3 0.815; reranker lifts R@1 0.556 -> 0.630, R@10 unchanged, 2.35 s/query.
  Hard negatives still rank high (e.g. Jaws/Anaconda at 10): scores cannot separate tropes from remakes.
  Hindi/Tamil queries (author-translated): Qwen3 8/9 in top 2, others 0. int8 lossless; <= 256 dims hurts.
  Static sizing: full-pool BM25 17.9 MB (Measured), k=50 neighbours 44.4 MB, recommended site ~153 MB of 1 GB.
  Browser query model >= 567 MB: dense free-text search must be opt-in.
- 01: 33 items resolved; 7 Indian remakes Wikipedia-only; fixes listed in `P1_EVAL_PAIRS.md` section 5.
- 02: pool 279,624 (above). Site subset 8.9 MB (no text) / 40.7 MB (full overview) brotli.
- 04: Story DNA prompt v1 not batch-ready (premise recall 0/10, 9/78 unsupported claims, 0/10 invented endings);
  12.4 s/film.
- 10: deployment (private data repo default) and licensing (owner precedent; 6 owner questions) written.

## P1 wave 2 results (done 2026-12-22)
- 05 scene: catalogue has no scene text (overviews capped at 1,000 chars); scenes only from user-pasted text.
- 06 evidence schema v0.2 (labels L0-L7); blind re-check of Story DNA v1: 88.5 % agreement, κ 0.77 (n = 78);
  influence: I3 possible creative influence, I2 provisional, I1 insufficient evidence.
- 07 build pipeline + static data contract; 12 conflicts settled in ADR 0003; ~310 MB, ~6,170 files (Estimate).
- 08 browser engine + UX; site works with no model; dense search opt-in, desktop-only, from HF Hub.
- 09 benchmark `sfb-v1` spec (300 remake / 300 hard-negative pairs) and acceptance targets.
- 00: `docs/architecture/OVERVIEW.md`, ADR 0003, roadmap P2-P8 revised, consolidated report P1-00.

## P1 proof slice (done locally 2026-12-22, branch `p1-proof-slice`)
Plan: 02 sample (5,000 pool films) -> 03 BM25 + Qwen3 k=50 neighbours -> 07 export to ADR 0003 format under
`data/site/<build_id>/` -> 08 minimal `web/` page -> 09 local acceptance tests. 10 prepares (does not run) a private
test deploy. No full-pool runs, ONNX download, Story DNA batch, push or new repo.
- Found by 00: `.gitignore` `data/` also ignored `docs/data/`, so 02's `docs/data/*.md` were never committed. 00 copied
  them into the branch; 10 is fixing the pattern.
- 02 done: 5,000 pool films (pilot 53, eval_pair 32, indian_pair 123, fill 4,792; Measured, re-counted by 00) in
  `data/corpus/proof-s5000/`; 142 of 179 eval pairs fully inside; 9 pilot members out of pool (overview < 150).
  X31 (369865/496635) has identical overviews: trivially retrieved, flagged for 01. Report `P1S-02`.
- 10 done: `.gitignore` anchored (`/data/`, `/models/`); re-checked by 00 with `git check-ignore`. Test-deploy plan
  in `deployment.md` §12, draft workflow `infra/pages/proof-slice.yml.draft` (not runnable), pre-deploy checker
  `infra/pages/check_site.py` (12 unit tests pass, re-run by 00), allow-list `config/site.toml`. Key finding: a
  Pages site is public even from a private repo (Sourced, GitHub docs); a test deploy with real data is a public
  deploy in licence terms. 5 owner questions in §12.8. Report `P1S-10`.
- 03 done: Qwen3 doc vectors (387 reused from P1 cache, 4,613 new at 50.3 films/s), BM25 (N 5,000, 26,465 terms),
  k=50 `rrf-60-bidir` lists (250,000 rows; 00 re-ran selftest: ok, 50 per film, no self). Golden tokenizer/BM25 files
  for 08. Sample-only pair check (NOT comparable with sfb-v1): remake 23/28 in fwd k=50; hard negatives 6/13 in k=50;
  dense alone beat fusion on remake candidates (47 vs 42 of 59): needs sfb-v1 before any change. Report `P1S-03`.
- 07 done: export `data/site/2026-12-15-972370d8-s5000-dirty/` (S8-S10 in `src/storyforensics/export/`): 5,121 files,
  4,187,996 bytes stored (Measured; re-counted by 00), 36/36 validation checks, byte-identical re-export, 13/13
  reader tests incl. golden BM25 from shards. Cold first film page 105,336 B / 7 files; 3-term BM25 query 99,338 B /
  5 files (bm25 index 78.7 KB is 79 % of it) (Measured by 07). 00 re-checked: content hashes, `public:false`, only
  allow-listed film keys, independent decode of Jaws' neighbour list. 10's `check_site.py` fails only on `-dirty`
  build id (needs commit + rebuild, owner decision). Contract clarifications in `backend.md` §2.7. Report `P1S-07`.
- 08 done: `web/` (plain JS + module Worker, 47,917 B without tests; Measured by 08). Modes A (films like this film)
  and B (BM25 synopsis search), attribution, noindex, honest states, gzip magic-byte check, 404 retry. `node
  web/test/run.mjs` 585 passed (re-run by 00). 00 tested in the built-in browser: Jaws page shows 50 ranked rows with
  "found by" signals and no percentages; BM25 query scored 974 films in 21 ms locally; console empty. 00 found a
  literal "null" under film titles; 08 fixed it and 00 re-checked. Open: query text sits in the URL hash (not
  sent to the server, but kept in history); one unreproduced term-shard load failure (no retry). Report `P1S-08`.
- 09 done (old pre-poster build; M4 Pro, Chrome 159 headless; Measured): landing 49,807 B; first film page data
  105,336 B; laptop targets pass (neighbours 8.7 ms, cold query p95 35 ms); `slow4g` emulation fails phone targets
  (2.29 s vs 2 s; 6.3 s vs 4 s). Bug B1: term-shard fetch resets (6 of 3,200 golden queries), no retry; likely
  local `http.server` backlog. 00 ran 09's allow-list scanner on the poster build: 0 findings. Report `P1S-09`.
- Parallel UI design session (branch `ui-design`) builds the presentation layer on top of 08's engine; engine, export
  and shard format stay with this branch. `poster_path` is not in the proof slice; proposed for P2.

## Decisions (owner, 2026-12-22, confirmed in the proof-slice session)
- Posters: hot-linked on demand from image.tmdb.org, never rehosted. Owner asked for them in the proof slice
  (in progress: 02 adds `poster_path`, 10 allow-list/CSP/licensing, 08 renders, 07 re-exports). Reverses 10's no-images V1 advice. Before it
  ships, 10 updates `licensing.md` (image terms) and `deployment.md` (CSP `img-src`, privacy note: TMDB's CDN sees
  visitor IPs), and 07 adds `p` (poster path) to the allow-list and films shards (P2).
- Fonts: self-hosted SIL OFL fonts allowed (licence files shipped with them).
- Users: both viewers and researchers; evidence stays researcher-grade.
- Scope of the final product: visitors can explore **all films in the snapshot** (1,287,230; owner said "1.4
  million"), lazy-loaded while browsing, not only the 279,624-film comparison pool. Comparison features still need a
  usable overview. Changes ADR 0002/0003 ("V1 publishes the pool only"): needs a new ADR with 02/07/10 sizing in P2.
  **Films only, no TV; explorable set E1** (owner, 2026-12-22): non-adult, non-video, titled films = 1,219,849
  (941,782 with poster; 940,225 outside the comparison pool). 02's options (Measured, `P1S-02` addendum): E1 non-adult, non-video,
  titled = 1,219,849 films (941,782 with poster; 940,225 outside the pool); E3 any overview = 1,036,691; E4 poster or
  overview ≥ 40 = 1,136,330. `adult` flags only 1 film, so it is no content filter (06/10 to review). 07 is sizing it.
- 10 done (posters): `p` allowed in `config/site.toml` (regex `^/[A-Za-z0-9_-]{1,64}\.(jpg|png)$`, matches all 993,147
  real paths, Measured); `check_site.py` enforces CSP `img-src` ⊆ 'self', image.tmdb.org, data: (25 tests pass,
  re-run by 00); `licensing.md` §3a and `deployment.md` §6/§9a updated. TMDB image terms Unverified (Zscaler).
- 07 done (posters): new build `data/site/2026-12-15-fbdc9429-s5000-dirty/` with `p` (4,589 films; 00 re-checked: all
  match 10's regex, only allow-listed keys, `public:false`); films format_version 1 → 2; 38/38 checks; +133,521 B.
  Old build untouched. Full-catalogue sizing (backend.md §6, Estimate, E1 = 1,219,849 films): ≈ 413 MB (year-only
  browse) to ≈ 511 MB (full browse), ≈ 10,140-12,970 files: fits 1 GB but exceeds 10's 10,000-file guard; films key
  mod 2048 needs schema_version 2 + ADR. Correction: neighbours are 257.5 B/film as exported → ≈ 72 MB full pool,
  not 43 MB.
- 08 done (posters): poster on film page (lazy, no-referrer, 2:3 box, placeholder on missing/failed), w92 thumbnails
  in search (no extra data requests), none in the neighbour table (would add ~47 requests / ~132 KB per page,
  Measured by 08). Reader accepts films format 2. `node web/test/run.mjs` 672 passed (re-run by 00). **Zscaler blocks
  image.tmdb.org here** (HTTP 403), so no real poster has been seen; 00 confirmed the placeholder in the built-in
  browser. Real-poster check needs another network.
- Posters in the sample: 4,589 of 5,000 (Measured; 00 re-counted); all 993,147 catalogue paths are `/`+base62+`.jpg`.

## Next
Owner approved the commit (937d5b7 on `p1-proof-slice`, not pushed). Bug fixes done (commit 2; 00 re-ran all suites:
web 825 passed, checker+server 36 OK, export unit tests OK, sample checks ALL PASS): 08 shard retry (2 retries,
deduped), titles-first search, "combined ranking only", mode links with aria-current, search headings; 10
`assemble.sh` include list (no web/test), `infra/pages/serve.py` (backlog 1,024; 0 failures in burst tests where
`http.server` failed), check_site rejects non-site files; 01 rule 6 (copied overviews excluded from recall: X31
identical, 11239→4380 near-identical 0.973); 02 tags them in pairs.csv. Next: clean rebuild, 09 re-run. Still open for the owner: test deploy
(deployment.md §12.8), reference devices.
UI merged (owner request): `ui-design` fast-forwarded into `p1-proof-slice` at c74eb25. web/index.html is the new UI;
engine unchanged. 00 checked: check_site ok on the clean build `2026-12-15-8150f71e-s5000` (passes with 0 errors);
UI tests pass; 3 old-page tests in web/test fail (08 replacing them); console empty; scene limits stated; no
Story DNA on the site (dev sidecar only). ADR 0004 is Proposed, awaiting 00 review. 08 integration done (ef05c71; web
tests 862 pass, re-run by 00). 06 wording review: 7 must-fix, 17 should-fix
(`docs/research/evidence/P1S_UI_WORDING_REVIEW.md`). Owner decision (2026-12-22): headline becomes "Find films that
tell a similar story, and see the evidence." Done: 08 applied M1-M6, S1-S15, S17 (ui tests
14 pass, web 862; re-run by 00; new headline seen in the built-in browser, console empty); 10 blocks the dev Story DNA
sidecar from assembly and check_site (41 tests; re-run by 00). 06 to re-review changed strings before any deploy.
09 re-run on the new UI stopped part-way on owner request ("complete with whatever is completed"). Partial
results are in `docs/qa/P1S_ACCEPTANCE_RESULTS.md` "Re-run 2": laptop and lan4g targets pass; B1 fixed. Landing is
357,682 B raw (over the 300 KB raw target; gzip Unverified). First film page is 485 KB / 53 requests (N-2). Summary:
`P1S-00` §9. The UI design session has ended; 08 maintains web/ui/ on this branch.
Earlier plan:
Owner asked to adopt the UI session's design (branch `ui-design`, uncommitted: web/ui/, web/styles/, web/fonts/ OFL;
uses 08's worker unchanged). Plan sent: after 08's fixes, commit; UI session rebases; posters from `p` (drop sidecar);
no pilot Story DNA on the site without 06 review; then merge, 09 re-run, 06 wording review.
Then 00 writes the ADR for E1 explore + posters (sized ≈ 413-511 MB, ≈ 10-13k files; needs films key mod 2048,
schema 2, and a decision on 10's 10,000-file guard), and P2 starts.

Earlier plan (kept for history):
Owner review of P1, then the P1 proof slice (5,000-film export + minimal page + private test deploy), then P2.

## Owner decisions needed
1. Full-pool Qwen3 embedding run (~96 min) now, or after P1 sign-off?
2. Download one Qwen3 ONNX file (~567 MB) to measure browser speed and vector agreement?
3. 60,275 films with missing runtime (3,033 Indian-language): keep excluded or add back?
4. Data repo for deploys: private data repo (10's default) or other?
5. TMDB terms: confirm §2.A wording and the ML-use clause (page blocked on this network).
6. Accept 09's targets; name a reference laptop and phone; native Hindi/Tamil reviewers.
7. ~~Approve the proof slice~~ Approved 2026-12-22 (commit d18d63a is the P1 baseline).
