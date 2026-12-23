# P2A: 50,000-film engineering proof (00 plan and consolidated report)

Started 2026-12-22 by 00 after the owner's approval of the two-branch proof. Status: **In progress**.

## Owner decisions (2026-12-22)
1. **Visibility.** Do not publish the 1.22 M TMDB-derived records in the existing public repo. `main` = source,
   scripts, tests, docs. `deploy` = production site and approved deployable data only. Source TMDB data stays local
   and read-only. A private working-data repo is allowed, but Pages output is public even from a private repo, and
   private visibility is not permission to redistribute TMDB data. No public full-data deployment until the TMDB
   licensing and redistribution assessment is done and approved.
2. **Infra review.** Review `infra/pages/publish_branch.sh`, `infra/pages/test_publish_branch.sh`,
   `docs/decisions/0005-two-branch-deploy.md`; commit to `main` only; do not create or push `deploy`.
3. **50K proof.** Representative 50,000-record export, kept local and unpublished. Measure: compressed record size,
   JSON shard count, keyword index size, total file count, total size, browser search latency, initial page load,
   poster URL loading, GitHub Pages deploy duration (synthetic or cleared data only).
   Follow-ups (owner, same day): the public deploy-time test runs on a throwaway parentless **`pages-test` branch of
   this repo** (owner chose it over a new repo), synthetic data only, deleted afterwards; `main` never holds it. 03 **embeds the pool films in the sample** (no full-pool run, no download).
4. **Constraints.** No source-data changes; no full 1.22 M export; no full-pool embedding run; no unnecessary model
   downloads; no duplicate P1 work; keep 700 MB and 10,000-file limits; keep atomic deploy and rollback; static only.
5. **Next gate.** After the 50K proof: measured vs estimate; revised 1.22 M projection; Pages results; search
   performance; licensing assessment and open questions; updated timeline; exact work left before full export.
   Do not proceed to the full dataset automatically.

## Decision 2 findings (00, 2026-12-22)
- The three files were already committed as 6307589 on `main`, and that commit is already on `origin/main`
  (`git rev-list --left-right --count origin/main...main` = `0 0`). No `deploy` branch exists locally or on origin
  (`git branch -a`, `git ls-remote --heads origin`).
- Tests re-run by 00: `bash infra/pages/test_publish_branch.sh web data/site/2026-12-15-8150f71e-s5000
  config/site.toml` 17 passed, 0 failed (29 s); `python3 -m unittest infra/pages/test_check_site.py
  infra/pages/test_serve.py` 41 OK.
- Ownership: `infra/` belongs to 10, but 00 wrote these scripts. 10 is asked to review them and take ownership.
- Gaps: rollback (re-pointing `deploy` at `deploy-previous`) is untested; there is no stale-ref (concurrent publish)
  test and no third-publish rotation test; the owner push command fails on a first release, when
  `deploy-previous` does not exist yet.
- Count: ADR 0005 has 1,219,842 films (`adult=0 and video=0`). E1 has 1,219,849, because 7 films have
  `video IS NULL` (Measured: `sqlite3 -readonly ... "select sum(video is null) from movies"` = 7). Use E1.

## Plan
| Wave | Owner | Task | Output |
|---|---|---|---|
| 1 | 10 | Review and take over publish scripts; add rollback, stale-ref and rotation tests; licensing assessment update for Decision 1; synthetic-site generator for the public test | `infra/pages/`, `docs/architecture/{deployment,licensing}.md`, `P2A-10` |
| 1 | 02 | 50,000-film representative sample of E1 (contains the 5,000 proof-slice films), with representativeness table | `data/corpus/proof-s50000/`, `P2A-02` |
| 1 | 00 | ADR 0005 update for Decision 1, status | `docs/decisions/0005-*.md`, `PROJECT_STATUS.md` |
| 2 | 03 | Qwen3 vectors for sample pool films (reuse cache), k = 50 neighbours, BM25 over sample overviews ≥ 40 chars | `data/retrieval/…`, `P2A-03` |
| 2 | 07 | Export the ADR 0005 families at 50K (title index, film records, neighbours, BM25) with shard sizes kept representative of full scale; measurements; 1.22 M projection | `src/storyforensics/export/`, `P2A-07` |
| 3 | 08 | Reader/UI for the new families (title-index search, non-pool films) | `web/`, `P2A-08` |
| 3 | 09 | Browser latency and page-load measurements on the 50K build | `docs/qa/`, `P2A-09` |
| 3 | 10 | Synthetic site of the same shape published to a `pages-test` branch of this repo (owner confirms the push and the Pages source switch); Pages deploy time | `P2A-10` |
| 4 | 00 | Gate report (Decision 5 items 1-7) | this file |

Poster URL loading cannot be measured on this network (Zscaler returns HTTP 403 for image.tmdb.org). It is Unverified
until it is run from another network.

## Gate report (Decision 5), 2026-12-23

Status: **50K proof done; full 1.22 M export NOT started and not recommended yet.** Sources: P2A-02, -03, -07, -08,
-09, -10 reports, `docs/qa/P2A_50K_RESULTS.md`, `PROJECT_STATUS.md` P2A section. 00 re-checked the numbers marked (00).

### 1. Measured vs estimate
| Item | Estimate before | Measured at 50K | Note |
|---|---|---|---|
| gzip bytes per film record | 145.8 B (ADR 0005) | 170.2 B mean (07); 165.9 B (02) | ADR field set Unverified; 07 shape is the real one |
| Film-record shard | ~87 KB | 101 KB mean, 108 KB p95 (84 shards) | moduli scaled so shard size = full scale |
| Neighbours per pool film | 258 B (P1S) | 233 B | 11,485 films, k = 50 (00 re-checked lists) |
| Title index | 2-char prefix, ~21-30 MB full | key ranges, 21.5 B/entry, 24 leaves | 2-char prefixes gave 5,128 tiny leaves (07) |
| BM25 index | 55-80 MB full (unmeasured) | 162 files, 2.48 MB at 40,478 docs | |
| Total 50K build | – | 298 files, 15,411,475 B (00) | validation 49/49, byte-identical re-export |
| Pages deploy, 344 files / 15.9 MB | Unverified | 53 s Save-to-live | real Pages, synthetic data |
| Pages deploy, 7,298 files / 375.9 MB | Unverified (10-min limit) | ~66 s push-to-live; build 22 s, deploy 26 s | far under 10 min |
| Rollback | untested | ~45 s push-to-live | `rollback_branch.sh` |

### 2. Revised 1.22 M projection (Estimate from measured per-file sizes, P2A-07)
films 207.6 MB / 2,049 files; neighbours 65.2 MB / 513; BM25 60.3 MB / 4,097; titles 37.3 MB / ~587; cards 4.2 MB / 1;
other ~1.6 MB / ~51. **Total ≈ 376 MB, ≈ 7,300 files** (limits 700 MB, 10,000). With fix A (+43 MB) and a labels
family for B (+46 MB, +2,048 files): ≈ 465 MB, ≈ 9,350 files: close to the file guard, so B needs a cheaper design.

### 3. GitHub Pages results (synthetic data only, `pages-test` branch of this repo)
- Deploys are fast (above). The CDN: cold edge ~300-450 ms per file, cached ~25 ms; occasional 503 under 16-way
  parallel fetches (3-6 of 7,297, all fine on retry); no 5xx at normal volume (09).
- **Blocker found: pushing.** Parentless deploy commits make git re-upload the whole site on every release (374.7 MB
  pack for an identical tree, Measured). Through this network's proxy, uploads die at ~58 s; the full upload
  succeeded once (82 s) and then failed repeatedly. ADR 0005 must change before production (options in §7).
- Synthetic site gaps (09 F6): ids do not land in their `id mod N` shard, titles index format and kind
  `format_version` missing, so live film/title/synopsis flows were timed at network level only. 10 to fix.

### 4. Search and page performance (09, emulated profiles on M4 Pro; not real devices)
- Laptop profile (lan4g): landing 0.84 s, title search cold 277 ms p50, synopsis list 465 ms p50 / rows titled
  2.0 s: **pass**. Cold pool film page 1.77 s: **fail** (target 1.0 s; cards file is 41 % of bytes).
- Phone profile (slow4g): landing 5.5 s, Jaws neighbours 11.8 s, titled synopsis rows 7.6 s: **fail**.
- Golden top-5 30/30, console empty, 0 failed requests. Warm searches all pass.
- Cost drivers: posters and result-row titles each pull a ~100 KB films shard (Explore first screen 2.24 MB; a
  synopsis query 1.26 MB); cards file (C12); BM25 docs file (3.6 MB at full scale, Estimate).
- Poster loading: **Unverified** (image.tmdb.org blocked by Zscaler here).

### 5. Licensing (10, `licensing.md` §8)
Settled: no TMDB-derived bulk data in the public repo; Pages output is public even from a private repo; posters
hot-linked, never rehosted. Unverified: the TMDB terms text (blocked here). Open owner questions (§8.3), main ones:
scope (all 1.22 M or the 279,624 pool); where the real `deploy` lives; whether a site that a script can mirror in
full is acceptable (it is in practice a bulk dataset); attribution and ML-use clauses.

### 6. Updated timeline (Estimate, agent-days; sequential where dependent)
| Step | Owner | Effort |
|---|---|---|
| Push design change (ADR 0005 amendment) + prototype + test | 10, 00 | 1 |
| Labels family / posters + result titles (B), BM25 doc-length in postings (A), cards split (C12) | 07, 03, 08 | 2-3 |
| Synthetic generator fidelity (F6), re-run live part B | 10, 09 | 0.5 |
| Phone-profile fixes (landing weight, film page) + 09 re-run | 08, 09 | 1-2 |
| 06 wording review of new strings | 06 | 0.5 |
| Blocked top-k neighbours for the 279,624 pool (S5 is O(N²)) | 03 | 1 |
| Owner: licensing answers (§8.3), reference devices | owner | – |
| Then, only with owner approval: full-pool embedding (~96 min), full E1 export, private/test deploy | 03, 07, 10 | 1-2 |

### 7. Exact remaining work before a full-scale export
1. Owner answers `licensing.md` §8.3 and approves the deploy location. No public real-data deploy before that.
2. ADR 0005 amendment for the push problem: (a) deploy commit with the previous deploy as parent (dedup, periodic
   squash; 00 leans here), (b) publish from a network without the upload limit (CI runner), or (c) chunked upload.
   Prototype and time it on `pages-test`.
3. Data-format decisions A (BM25 doc lengths in postings), B (labels for posters/result titles within the file
   guard), C (cards split, C12); implement and re-measure at 50K.
4. 03: blocked top-k neighbour builder (S5 will not scale), then the full-pool embedding run (owner question 1).
5. 08: phone-profile fixes, duplicate fetches (F4), 06 review of new strings.
6. 10: synthetic generator fidelity (F6); re-run 09 part B end to end on the full E1 shape.
7. Commit the P2A work (02, 03, 07, 08, 09 code and docs are uncommitted; owner approval).
8. Clean-up: delete `pages-test` (remote + local) and `data/synth/` (~388 MB), disable Pages, unless the owner keeps
   them for the next round.
