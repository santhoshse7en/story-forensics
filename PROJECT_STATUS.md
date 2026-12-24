# Project status

Last updated: 2026-12-24 by 00. Phase: **P2B licensing-independent engineering, in progress** (owner approval 2026-12-23) (plan and owner decisions:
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
  2026-12-15. 02 done (`SNAPSHOT_2026-12-22.md`): pool 279,624 → 280,123 (+726 / −227;
  305 pool overviews changed); E1 with poster 944,187. Eval pairs: no member removed or text-changed (1 title, 1
  year edit). New sample `data/corpus/proof-s50000-2026-12-22/` (49,706 shared with old; 11,472 pool); pool flags
  one file per snapshot; checkers read `_meta`; old samples rebuild identically from `cinematic.previous.sqlite`.
  00 re-checked counts, snapshot tag, 59 vectors needed, checker ALL PASS. 03 running.
  02 committed a531795 (owner request). **07 re-export paused** (owner, 2026-12-23): the owner's parallel P2B
  session has uncommitted edits in src/storyforensics/export/, web/, infra/ and docs; 00 commits only its own
  agents' files by name until that work settles.
  03 done (`P2A_SNAPSHOT_REGRESSION.md`, sample-only, not sfb-v1): 57 vectors embedded + 2 reused from P1 (11,413
  from cache); 11,472 lists; BM25 N 40,472. **No regression** on the same 140 pairs: strict P@10/R@10/NDCG@10
  0.0735/0.7007/0.5470 both; lenient NDCG 0.4265 → 0.4262 (CI includes 0); remakes 18/20 both; hard negatives 2/3
  both; golden top-5 10/10 identical. No improvement either (same misses). List overlap median Jaccard@50 0.96 (not
  quality). 00 re-checked lists (50 each, no self, all in new pool, tagged 2026-12-22); old outputs untouched
  (mtimes 2026-12-22). Found: the vector-cache loader matched tmdb_id only, so after 03's append an old-slice re-run
  would have taken new vectors; the owner's P2B session fixed it (match tmdb_id + text_md5).
  Then 03 (incremental vectors via text-MD5 cache, neighbours, BM25) and 07 (re-export).
  Owner approved this order (2026-12-23) with restrictions: old snapshot and builds untouched; no mixing of
  snapshots; no full-pool embedding, no full 1.22 M export, no publishing real data; keep reproducibility and the
  eval benchmarks. 03 also compares retrieval vs the previous sample; 07 puts the snapshot date in build id and
  manifest. Then a consolidated old-vs-new report; full-pool processing waits for owner approval.
  Added (owner, 2026-12-23): 03 writes a retrieval-quality regression report, old vs new 50K, where labels allow:
  P@10, R@10, NDCG@10, false positives (hard negatives), cross-language, search latency, list overlap (not a quality
  metric by itself), expected top results. Final report separates Measured from Estimate and names any regression
  before recommending the next phase.
- Poster 4 s timer (08, `POSTER_TIMEOUT_MS` in web/js/util.js; session switch after a real error or 2 timeouts):
  web 1062 passed, UI 14 (re-run by 00). Owner confirmed in their Chrome (Zscaler): posters in about 4 s.
- Gate report: `P2A-00` "Gate report". Full export not started; waiting for the owner.
- Poster URL loading: Unverified here (Zscaler blocks image.tmdb.org).

## P2B (owner approval 2026-12-23)
Approved: steps 3-6 of the gate report (payload fixes A/B/C, desktop+mobile benchmarks, 09 independent re-measure,
06 wording review, 03 scalable neighbour builder, full-pool embedding PLAN only). Restrictions: no full-pool
embedding run, no full 1.22M export, no real data published, no production `deploy` branch, no wsrv.nl or other
image proxy until licensing is resolved, source data read-only, keep the two-branch architecture, no duplicate P1S
work. No commit or push until the visible-Chrome timer check (owner's Chrome, Claude in Chrome) and QA are done.
- wsrv.nl: owner chose "off by default" (ADR 0004 Amendment 2): build-time flag, off everywhere, CSP without
  wsrv.nl, checker rejects activation without an owner-approved config flag. Not a licensing approval.
- Running: 07 payload fixes A/B/C; 03 blocked top-k builder + embedding plan; 06 full wording review; 08 proxy flag
  + timer without fallback; 10 checker/CSP for the flag. Then 08 reader for A/B/C, phone fixes; 09 re-measure.
- Local commit 61842f1 (MIT licence, README) is the owner's, not pushed.
- 06 wording review: 3 must-fix, 9 should-fix (`docs/research/evidence/P2B_UI_WORDING_REVIEW.md`); 08 applied all;
  06 re-review: all 12 pass; N1 leftover (`investigate.js:56` "in no indexed synopsis") for 08.
- 08 flag: `POSTER_PROXY_ENABLED = false` in `web/js/poster-proxy.js`; CSP `img-src 'self' https://image.tmdb.org`;
  timer marks `data-poster-state=slow` and `sf:poster-timeout`, no switch. web 1088, UI 14 (00 re-ran).
- 10 flag: `[features] poster_proxy = false`; checker rejects proxy hosts in CSP and any non-false flag assignment;
  public mode needs an owner approval date. test_check_site 57, serve 6, synth 14, publish 89 (10).
- 07 A/B/C: build `2026-12-15-c8467f76-s50000-dirty` (301 files, 18,651,356 B; 00 re-counted), BM25 format 2 (no
  docs file), `labels` kind (2,048 shards full), cards removed. Validation 54/54, s5000 46/46 byte-identical, unit
  26 OK (00 re-ran in `.venv-embed`). Full E1 ≈ 438 MB (≤ 455), ≈ 7,294 files (Estimate). Full-scale cold: Explore
  6.1 MB → 66 KB; 3-term query + 10 labels 4.79 MB → 426 KB; pool film page 4.50 MB → ≈ 550 KB (10 rows titled).
  00 chose option B2 (pool-only labels, +512 files) to cut 50-row titling from ≈ 1.45 MB to ≈ 0.5 MB; 07 building.
  Web tests fail on the newest build until 08 implements the new reader (expected).
- 07 B2 done: build `2026-12-15-8f9d318f-s50000-dirty` (323 files, 18,866,622 B), validation 57/57 (P2B-07 addendum).
- Vector-loader fix committed alone as 69a63b7 (owner-approved, SESSION_SPLIT order 1; not pushed). Measured before
  commit: 10 films have two rows in the Qwen3 cache `10eadc5018d5`; `load_vecs` returns the exact row for all 11,544
  (tmdb_id, text_md5) pairs. SNAP may now rebuild 2026-12-15 slices.
- **50K re-export on snapshot 2026-12-22 done** (P2B, 2026-12-23): profile `proof-s50000-2026-12-22` (same moduli
  84/21/80/84/21, re-derived from 50,000/1,222,899 and 11,472/280,123). Build `2026-12-22-1ab339b2-s50000-dirty`:
  manifest `snapshot_date` 2026-12-22, corpus `2026-12-22-1ec7b2b5-s50000-dirty`; 323 files, 18,858,598 B + manifest;
  50,000 films, 11,472 pool / lists / poollabels, bm25 N 40,472, 38,597 with poster. Validation 57/57 incl. 03's new
  golden (G1) and E9 in-process repeat; separate-process repeat byte-identical over all 323 files (Measured).
  Export unit tests take `SF_TEST_SLICE50`: 22 OK on this build, 5 s5000 tests skipped (no s5000 build for the
  current commit). Old 2026-12-15 builds untouched. Next: 08 reader + 10 checker for labels/poollabels/bm25 2; 09.
- 10 done (`P2B-10`): site.toml labels/poollabels fields; check_site rules for labels/poollabels shards, index-hash
  files, bm25 format 2, no cards; synth `--faithful` emits P2B kinds with exact real counts (fixes 14,746/49,328).
  00 re-ran: test_check_site 76 OK, serve 6 OK, synth 19 OK, publish 89/89; check_site on the assembled
  2026-12-22 build (`--noindex`): only error is the dirty build id (expected). Proxy flag unchanged (false).
  10's synthetic scratch sites (~493 MB, incl. the E1 shape) deleted from the session scratchpad (owner, 2026-12-23).
- 08 done (`P2B-08`): reader for bm25 format 2, labels, poollabels, no cards; Explore pages through labels shards;
  N1 applied; phone fixes (modulepreload, film page without worker, early data reads). 00 re-ran: web 1227 passed
  (golden 10/10 on 8f9d318f and 1ab339b2, max diff 4.98e-7), UI 14 pass; flag false, CSP `img-src 'self'
  https://image.tmdb.org`; check_site on assembled 1ab339b2 + new web: only the dirty build id. 08's own slow4g
  emulation (local HTTP/1.1): landing 4.2 s and search p95 4.0 s pass, Jaws film page 9.2 s fails (target 2 s;
  needs a 07/00 data or target decision). 4 new strings need 06 review. 09 re-measure started.
- 09 re-measure done (`docs/qa/P2B_50K_RESULTS.md`, `P2B-09`; emulated, 1280x900): landing passes both profiles; cold
  Jaws film page fails both (laptop 1,400 ms vs 1 s, phone 9,182 ms vs 2 s); phone search row 1 p95 misses 4,000 ms
  narrowly (pooled 4,018 ms, 6 of 7 passes miss), laptop passes. Owner: the search miss does not hold the commit.
  Golden 10/10, no wsrv.nl request. Phone film page: ~3.45 s is bandwidth floor, ~5.2 s round trips (09).
  **Regression vs P2A** (no target): ranked list for a new query in a session that already searched, median 134 → 197
  ms laptop, 840 → 1,280 ms phone; larger term shards suspected (Unverified). Remaining repeats skipped (owner).
- 06 reviewed 08's new strings (`P2B_UI_WORDING_REVIEW.md` §7-8): U1 title-search claim, U2 words that failed to load,
  U3 details that failed to load. 08 fixed all three plus the Explore title-search race; 06 re-checked in the source:
  pass, nothing blocks the commit. Before any deploy: R1 words typed during a running search are struck as "in no
  indexed synopsis" (from code, not reproduced), R2 "1 words" plural; R3 optional.
- Owner (2026-12-23) approved the P2B commit and push of `main` with the repeat-search slowdown as a known issue.
- **P2B committed and pushed: 29f7fe5** (with 69a63b7), `origin/main` = `main` (Verified). SNAP may now commit its files.
- Follow-up commit after 29f7fe5 (owner approved commit and push, 2026-12-23): 08 fixed R1 and R2 and requests the neighbours shard when the films answer begins,
  cancelled for non-pool films. 00 re-ran web 1248, UI 22 and timed before/after (emulated, n=3, median): Jaws 9,209 →
  8,625 ms phone, 1,410 → 1,331 ms laptop; non-pool 2856 unchanged (6,249 → 6,248; 962 → 974). Targets still missed;
  09's 1.2 s estimate not reached. 06: R1, R2 pass; new minor R4 (say which words were not in the search). Open: R3,
  R4, film page target or data-shape decision.
- `main` pushed at e8342b4 (3d0a9a0 film page and R1/R2; e8342b4 ADR 0005 acceptance, SNAP files). **Clean rebuild**
  from e8342b4 (00, Measured): `2026-12-22-19a0f52a-s50000` (57/57) and `2026-12-15-e2059018-s5000` (46/46); data equals
  the build 09 measured except the audit file. check_site on the 50K build: 0 errors, 0 warnings (test mode). Web 1248,
  UI 22, export 27, check_site 76, serve 6, synth 19 pass; publish 89/89 on s5000.
- Publish test flakiness fixed by 00 (`infra/pages/test_publish_branch.sh`, test only): 2 of 3 runs on the 50K build had
  failed with "unable to migrate objects to permanent storage" from the bare test remote. `receive.autogc=false` in the
  three test remotes: 7 of 7 runs on the 50K build pass (4 from a scratch copy, 3 from the repo), and s5000 passes
  89/89. `publish_branch.sh` unchanged.
- Pre-commit checks by 00 (2026-12-23, Measured): web 1236, UI 21, check_site 76, serve 6, synth 19, publish 89/89,
  export 27 (none skipped), s5_blocked and s3_cache OK. Fresh local builds `2026-12-15-f8782704-s5000-dirty` (46/46)
  and `2026-12-22-119f20bf-s50000-dirty` (57/57); the latter's data files equal the build 09 measured, except the
  audit file named after the build id. No secrets, emails or bulk catalogue data found in the files to commit.
- Owner (2026-12-23): after 09 finishes, 08 applies U1-U3 and the "Show more" fix; commit P2B once 06 has re-checked
  them. This replaces the earlier rule that the commit waits for the owner's Chrome timer check; that check stays
  open. Owner then approved pushing `main` to origin after that commit (includes 69a63b7). P2B files by name; SNAP's own files stay out (`SESSION_SPLIT.md`).
- SNAP (from `SNAP-00-cleanup-2026-12-23.md`): owner accepted ADR 0005 Amendment 1. GitHub Pages disabled,
  `pages-test` branches and `data/synth/` removed (owner-approved).
- **Fixes of 2026-12-24** (owner: "fix everything as much as possible"; `docs/agents/reports/P2B-00-fixes-2026-12-24.md`).
  Committed and pushed (1491854). Film page shows record and synopsis before the list (title, emulated, n=3 median: 8,629 → 6,327 ms
  phone, 1,343 → 997 ms laptop); the 10th similar film is unchanged, so 09's targets are still missed. Also fixed: film
  facts shown under the wrong labels, search stuck after a worker crash, late pages replacing newer ones, compare
  wording, keyboard focus, R3 and R4. Tests: web 1248, UI 22, new robust 21, infra 101, publish 89/89, export 27 (none
  skipped, on builds e2059018 and 19a0f52a). 06 has not re-reviewed R3/R4; no independent UI review.
- Repeat-search slowdown: likely cause is larger word shards (75 → 241 KB median per query, Measured). 160 shards instead of
  80 gives 132 KB. **Owner chose 160 (2026-12-24)**; full scale is 4,096. Builds `2026-12-22-9d5af1af-s50000-dirty` and
  `2026-12-15-ad8e2afb-s50000-dirty`, 57/57 each. Phone emulation, list median: first search 1,964 → 1,362 ms, later
  searches 1,415 → 1,204 ms (n = 15 / 19). Full size ≈ 9,900 files with `web/` (Estimate), about 100 under the guard.
  Committed and pushed (22ebafe). **Clean rebuild** from it (Measured): `2026-12-22-215ee1bb-s50000` and
  `2026-12-15-dcdc0e83-s50000` (57/57), `2026-12-15-d30e7222-s5000` (46/46); same data files as the dirty build that was
  timed. check_site 0 errors, 0 warnings; web 1248, UI 22, robust 21, export 27 (none skipped), infra 101, publish 89/89.
- **Film page list speed** (owner request, 2026-12-24; `docs/agents/reports/P2B-00-film-page-speed-2026-12-24.md`). Committed
  and pushed (46db4c9). `web/ui/early.js` requests a film page's data beside the page code; reader only, no data change. 10th similar
  film, emulated median: phone 8,592 → 6,933 ms (HTTP/1.1), 6,822 → 5,916 (HTTP/2); laptop 1,328 → 1,107 and 1,058 → 898.
  The laptop target (1 s) is met over HTTP/2 only; the phone target (2 s) is not reachable cold (3.45 s of download). Cost: home
  first paint about 0.3 s later on phone HTTP/1.1, same time to usable. Tests all pass. Open for the owner: a top-10 file with
  titles (needs a data-format change and about 512 more files, over the 10,000-file guard), or a new phone target.
- **Film page targets** (owner-approved, 2026-12-24; `P1_ACCEPTANCE_CRITERIA.md` §2.6): 2 s phone target kept for the normal
  network (10 Mbit/s, 80 ms), slow-network limits added. The phone had been judged on the slow profile only. No top-10 file for now.
  Check on 46db4c9 (emulated, HTTP/1.1, medians): normal 1,061 ms (phone 2,000 met; laptop 1,000 missed); slow title 5,570 of
  6,000, 10th film 6,963 of 7,500, picked in the site 3,646 of 4,500. Open: 12 of the first 20 slow loads showed the title at about
  6.7 s, not reproduced in 108 later loads, cause unknown; real phone check.
- **`sfb-v1` benchmark started** (owner request, 2026-12-24; `docs/qa/SFB_V1_SUPPLY.md`, scripts in `benchmarks/sfb_v1/`).
  Candidates only, none validated: 948 remake pairs for test (needs 300), 493 Indian cross-language (needs 60; Wikidata alone gave 32,
  the rest come from Wikipedia remake categories). Missing: hard negatives (need the full-pool Qwen3 run, about 81 min, approved below),
  about 9 Indian influence cases, native-speaker queries. Next: 01 validates in hash order.
- **Full-pool Qwen3 run approved by the owner (2026-12-24)**, snapshot 2026-12-22, local only; not the 1.22 M export. Corpus slice
  `data/corpus/pool-2026-12-22/` built (`pipelines/corpus/p2b/build_pool.py`; 280,123 pool films, text equal to 03's extract). Pre-flight
  passed; backup `data/cache/embed-backup-10eadc5018d5-20261224`. `experiments/retrieval/p2b/run_full_pool.py` waits for mains power,
  runs the pilot (stops below 40 films/s), then the full run. **Not finished**; logs in `data/runs/embed-pool-2026-12-22*.log`.

## Current state
- Organisation: 11 agents defined (`.agents/roles/`, `.claude/agents/`), ownership and ADR 0001 in place.
- P0 deliverables from 01, 02, 03, 06, 10 written; key numbers independently verified by 00.
  Consolidated report: `docs/agents/reports/P0-00-chief-orchestrator.md`.
- P0 had no product code (experiments only, `experiments/retrieval/p0/`). Later phases are recorded above.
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
1. ~~Full-pool Qwen3 embedding run~~ Approved 2026-12-24.
2. Download one Qwen3 ONNX file (~567 MB) to measure browser speed and vector agreement?
3. 60,275 films with missing runtime (3,033 Indian-language): keep excluded or add back?
4. Data repo for deploys: private data repo (10's default) or other?
5. TMDB terms: confirm §2.A wording and the ML-use clause (page blocked on this network).
6. Accept 09's targets; name a reference laptop and phone; native Hindi/Tamil reviewers.
7. ~~Approve the proof slice~~ Approved 2026-12-22 (commit d18d63a is the P1 baseline).
