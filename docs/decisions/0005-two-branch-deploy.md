# ADR 0005: Two-branch deploy and a 1.2 M-film static catalogue

Status: **Accepted with conditions** by the owner (2026-12-22) for the branch model and the 50K proof; the 1.22 M
public deploy is **not** accepted (see Owner conditions). Changes ADR 0003 (pool-only V1) and `deployment.md` §3.

## Owner conditions (2026-12-22)
- The 1.22 M TMDB-derived records are not published in the existing public repo. `main`: source, scripts, tests,
  docs. `deploy`: production site and approved deployable data only. Source TMDB data: local, read-only.
- A separate private working-data repo is allowed. Pages output is public even from a private repo, and private
  visibility is not permission to redistribute TMDB data.
- No public full-data deployment until the TMDB licensing and redistribution assessment is done and approved.
- `deploy` is not created or pushed yet. A 50,000-film proof runs first (local, unpublished); the Pages deploy-time
  test uses synthetic data only, on a throwaway parentless `pages-test` branch of this repo (owner, 2026-12-22), deleted after the test; `main` never holds test data. Plan: `docs/agents/reports/P2A-00-chief-orchestrator.md`.

## Context
The owner asked for (2026-12-22): a static site on GitHub Pages, no server; `main` for source only; a `deploy`
branch holding only the built site and data, used as the Pages source; the final site covers about 1.2 million films.

## Measured facts (2026-12-22)
| Fact | Value | Command |
|---|---|---|
| Films in snapshot | 1,287,230 | `sqlite3 -readonly cinematic.sqlite "select count(*) from movies"` |
| Not adult, not `video` (E1, titled) | 1,219,849 | same, `where adult=0 and coalesce(video,0)=0 and title<>''`; 7 films have `video IS NULL` (`adult=0 and video=0` gives 1,219,842) |
| ... with a poster path | 941,782 (77.2 %; E1, per 02) | same, `and poster_path<>''` |
| gzip-9 JSON bytes per film, 1/61 sample (n = 19,938) | full record 145.8 B, no overview 46.8 B, id+title+year 17.5 B | `tmdb_id % 61 = 7` sample, Python `gzip.compress` |
| Same, with 07's exporter record shape (02, P2A) | 1/61 sample: 165.9 / 65.8 / 18.2 B; 50K sample: 165.9 / 65.1 / 17.7 B | `pipelines/corpus/p2a/measure_records.py`; the earlier row's field set is Unverified, so film records for E1 are ≈ 205 MB at 2,048 shards, not ≈ 178 MB (Estimate) |
| GitHub repo `santhoshse7en/story-forensics` | public | `api.github.com/repos/...` returns `"private": false` |
| Proof-slice build `2026-12-15-8150f71e-s5000` | 5,121 files, 4.32 MB; neighbours 258 B/film | `find`/`stat` over `data/site/` |
| `publish_branch.sh` tests | 17 passed, 0 failed, 31 s | `bash infra/pages/test_publish_branch.sh web data/site/2026-12-15-8150f71e-s5000 config/site.toml` |

Pages limits were fetched today by 10 (`deployment.md` §12.1, Sourced): 1 GB site, 10-minute deploy, 100 GB/month
soft bandwidth, 10 builds/hour soft for branch builds.

## Decision (proposed)
1. **Branches.** `main` holds source, scripts, tests, docs. `deploy` is one parentless commit holding exactly the
   assembled `_site/` (HTML, JS, CSS, fonts, `data/`). It is replaced on each release; the old tip moves to
   `deploy-previous` for rollback. Replacing rather than appending keeps the repo near one site's size (the
   repo-size guidance is 1 GB; an appended history would double with each full data rebuild).
2. **Pipeline** (all local, from a clean `main` commit): export (07) -> `assemble.sh` -> `check_site.py` (schema,
   counts, hashes, field allow-list, denylist, size and file budgets) -> `publish_branch.sh` (re-checks, stages in a
   private index, verifies tree = site, moves `deploy` + `deploy-previous` in one ref transaction) -> owner runs
   the push command that `publish_branch.sh` prints (first release, later release and rollback differ; see `deployment.md` §8.1; rollback via `rollback_branch.sh`). A failed check moves no ref
   (tested). Pages source: "Deploy from a branch", `deploy` / root, with `.nojekyll`.
3. **Mid-release consistency.** Shard names are content-hashed and the manifest is fetched with `no-cache`. A visitor
   holding the old manifest during a swap can hit a 404; the reader reloads the manifest once and retries
   (08's 404 retry). Carrying the previous build's shards for one release is the fallback if that proves not enough.
4. **Data families for 1.22 M films** (sizes are Estimates from the measured per-film bytes above):

   | Family | Covers | Partition | Size (gz) | Files |
   |---|---|---|---|---|
   | title index | all 1.22 M: id, title, original title, year | normalised 2-char title prefix, split to ≤ 64 KB | ~21-30 MB | ~1,000 |
   | film records | all 1.22 M: ADR 0003 fields, overview ≤ 600, poster path | `tmdb_id mod 2048` (~87 KB each) | ~178 MB | 2,048 |
   | neighbours k = 50 | the 279,624 pool only | `tmdb_id mod 512` | ~44-72 MB | 512 |
   | BM25 overview index | overviews ≥ 40 chars (~1.04 M) | term-hash shards | ~55-80 MB | ~4,096 |
   | Story DNA, comparisons | none yet (prompt not ready) | - | 0 | 0 |
   | site code + fonts | - | - | < 1 MB | ~45 |
   | **Total** | | | **~300-360 MB** | **~7,700** |

   Fits the 700 MB and 10,000-file budgets in `config/site.toml`. A film page fetches one film shard (~87 KB) and,
   for pool films, one neighbour shard. A title search fetches one title bucket. Nobody downloads the catalogue.
   Rejected: one big JSON; language partitioning (uneven: English dominates); alphabetical shards for records
   (titles change, ids do not). Non-pool films get metadata and search only, labelled as outside the analysed pool.
5. **Posters.** Only `poster_path` is stored. The browser builds `https://image.tmdb.org/t/p/w{185,342,500}{path}`
   with `srcset`, `loading="lazy"`, a fixed 2:3 box and a text fallback. Already built in the proof slice
   (`web/js/util.js` `posterUrl`, commit c74eb25). No image is downloaded or committed; missing paths stay missing.

## Consequences and blockers
- **Licence (blocks any push of `deploy`).** The repo is public, so `deploy` is a public, clone-able bulk copy of
  TMDB-derived data for 1.22 M films. 10 ruled this out (`deployment.md` §3, `licensing.md` §2). Only the owner can
  accept it, after the TMDB terms check (owner question 5). Alternative that keeps the branch model: a separate
  private repo whose `deploy` branch feeds Pages (needs Pro/Team for Pages from a private repo; the site is public
  either way).
- 02/07 must extend the export beyond the pool, and add the title index and the `mod 2048` film shards (ADR 0003 C4
  change). 03 must size BM25 over 1.04 M overviews (Estimate above is unmeasured).
- Deploy time for ~7,700 files from a branch is Unverified against the 10-minute limit; measure on the first deploy.
- Bandwidth: ~0.3-0.5 MB per investigation (Estimate) gives roughly 200-300 k investigations per month at 100 GB.
- Not production-ready and must not be presented as such: Story DNA (prompt v1 failed), trope-vs-remake separation,
  unvalidated pilot pairs, Wikipedia licensing.

## Amendment 1 (2026-12-23, Proposed by 10, adopted by 00, **Accepted** by the owner 2026-12-23): incremental deploy commits
Replaces "`deploy` is one parentless
commit ... replaced on each release" in Decision 1.
- Each release is a new commit on `deploy` whose parent is the current tip (`publish_branch.sh`, default). Git
  push sends only blobs the parent does not hold at the same path, so a release uploads its changed shards plus
  the indexes and audit file (Measured: unchanged E1-shape re-publish 223 B, 5 % of shards changed 20.4 MB,
  against 374.7 MB for a parentless commit). Normal releases and rollbacks are fast-forwards; leases stay as a
  compare-and-swap.
- A release adding more than 60 MB of new blobs is split by upload stones pushed to `deploy-upload` (never a
  Pages source), so no single push exceeds ~60 MB (this network's proxy kills uploads at ~58 s).
- Rollback is a new commit with the previous release's tree and parents (tip, `deploy-previous`); `deploy` and
  `deploy-previous` both move forward; the push carries no blob.
- The branch is squashed (`squash_branch.sh`) when its reachable blob bytes pass ~1.5x the site or 700 MB, or
  after a full data rebuild (`--no-previous`). A squash is a full upload in stones plus one leased force push.
- Consequence: the repo holds one site plus the changes since the last squash (was: about one site). The 1 GB
  repo guidance still holds with the squash rule. Pushes from a CI runner (option b in `P2A-00` §7.2) remain a
  fallback if the proxy limit changes.
- Verified locally (89 checks, bare remote), then by a real push test on `pages-test` (below).
- 00 re-check (2026-12-23): test_publish_branch 89/89; check_site+serve+synth 62 OK; scratch repo: incremental re-publish of the 50K synthetic site = 222 B pack, parent = previous tip. First real push test on `pages-test` succeeded from this network (2026-12-23; see PROJECT_STATUS.md P2A): stones 19-21 s each, no retries, no Pages builds from the upload branch; no-op 248 B, 5 % change 20.4 MB / 10 s, rollback and roll forward < 300 B. Ready for owner acceptance.
- Owner acceptance (2026-12-23): Amendment 1 is accepted. It changes how deploy commits are built and pushed only.
  The Owner conditions above still apply: no `deploy` branch is created and no real data is published until the
  licensing assessment is approved.
