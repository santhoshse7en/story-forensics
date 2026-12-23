# P2A-10 devops-security: publish/rollback review, licensing assessment, synthetic deploy site

Date 2026-12-22. Agent 10. Nothing committed, pushed or created on GitHub. No downloads. Nothing written under
`../cinematic-universe` (one read-only `grep` of `DATA_NOTICE.md`).

## Objective
P2A wave 1 tasks from 00 (`P2A-00` plan): (1) review and take over `publish_branch.sh` and its tests; (2) add
rollback, stale-ref and rotation tests and document the owner push commands; (3) apply owner decision 1 to
`deployment.md` and `licensing.md` with a licensing assessment; (4) synthetic-site generator for the public
deploy-time test.

## Files inspected
`.agents/roles/10-devops-security.md`, `AGENTS.md`, `PROJECT_STATUS.md`, `docs/agents/reports/P2A-00-chief-orchestrator.md`,
`docs/decisions/0005-two-branch-deploy.md`, `infra/pages/{publish_branch.sh,test_publish_branch.sh,assemble.sh,check_site.py,test_check_site.py}`,
`config/site.toml`, `docs/architecture/{deployment,licensing}.md`, `data/site/2026-12-15-8150f71e-s5000/` (manifest,
audit, index files, one films shard), `../cinematic-universe/DATA_NOTICE.md` (grep, read-only).

## Findings: defects in the 6307589 publish script (fixed)
- **D1 (real).** The script wrote `.nojekyll` into the *input* site after the gate, and `check_site.py` rejects
  dotfiles. So a second publish of the same site dir failed (Measured: first publish rc 0, second rc 1,
  `non-site file (dotfile or dot-directory): .nojekyll`). Fix: the input dir is never modified; `check_site.py`
  allows only an empty root `.nojekyll`.
- **D2 (real).** Old ref values were read just before `update-ref`, so the old-value check only covered a
  millisecond window, not the run. Fix: read at the start; a change during the run aborts with "no ref moved".
- **D3 (real).** Check-then-stage gap: the gate checked the site dir, then staging re-read it. Fix: copy into a
  private snapshot (`cp -RP`), gate the snapshot, stage the snapshot.
- **D4 (real).** Staging used `git add`, which applies `core.autocrlf` and attribute filters; the check compared names
  only. Fix: blobs written with `hash-object -w --no-filters`, index built with `update-index --index-info`, tree
  verified by path *and* blob id. Test: CRLF file with `autocrlf=true` and `* text eol=lf` keeps its bytes.
- **D5 (doc).** The documented push command failed on a first release (no `deploy-previous`) and had no lease on
  `deploy-previous`. Fix: scripts print the exact command for each case (`deployment.md` 8.1).
- Compatible with `assemble.sh` (unchanged) and `check_site.py`. `ls-tree --format` needs git >= 2.36 (local 2.54).

## Files modified / added (all owned by 10)
- `infra/pages/publish_branch.sh` (rewritten; header now owner 10), `infra/pages/rollback_branch.sh` (new),
  `infra/pages/test_publish_branch.sh` (17 -> 60 checks).
- `infra/pages/check_site.py`: empty root `.nojekyll` allowed; synthetic manifests get `max_total_bytes_synthetic`.
  `infra/pages/test_check_site.py`: +1 test. `config/site.toml`: `max_total_bytes_synthetic = 700_000_000`.
- `infra/pages/synth_site.py`, `infra/pages/test_synth_site.py` (new).
- `docs/architecture/deployment.md`: 3b (visibility), option D note, 8.1 (two-branch rollback + push commands), 11, 12.10.
- `docs/architecture/licensing.md`: principles 5 and 7, section 8 (assessment).

## Tests performed (Measured, M4 Pro, 2026-12-22)
| Command | Result |
|---|---|
| `bash infra/pages/test_publish_branch.sh web data/site/2026-12-15-8150f71e-s5000 config/site.toml` | passed 60, failed 0 (1 min 52 s) |
| `python3 -m unittest infra/pages/test_check_site.py infra/pages/test_serve.py` | Ran 42, OK |
| `python3 -m unittest infra/pages/test_synth_site.py` | Ran 9, OK (after the 00 must-fix below) |
| `bash -n` on the three shell scripts | ok |

The 60 checks cover: first publish (parentless, main/index/input untouched, first-release push line); tree = site
byte for byte; second publish with CRLF + filters; gate failure and corrupt shard move no ref; **third publish
rotates** `deploy-previous` (and re-publishing the same dir now works); **stale ref** via `SF_PUBLISH_TEST_HOOK`
(changing `deploy` or `deploy-previous` after the read aborts, no ref moves) and direct `update-ref` all-or-nothing;
**rollback** (deploy = previous tip, listing identical, restored tree passes `check_site`, second rollback rolls
forward, stale rollback aborts, refusal with no `deploy-previous` or a non-site target); **push round trip** against
a local bare remote (first release, second, third, rollback; a stale command is rejected and the remote is unchanged;
a fresh command is accepted).

Synthetic site (Measured):
| Shape | Files | Bytes | check_site test | Generate | Local publish |
|---|---|---|---|---|---|
| Mirror of the 5K proof build | 5,124 | 4,319,840 | ok | 3.8 s | 7.8 s |
| Projected 1.22 M (ADR 0005 family sizes, Estimates) | 7,668 | 361,175,108 | ok | 4 min 8 s | 26.2 s |
Per-kind file counts equal the real build; per-kind stored bytes within 0.1 % (e.g. films 1,439,679 vs 1,439,441).

## Completed
Tasks 1-4 as above; licensing assessment written (`licensing.md` §8: settled, Unverified, 8 owner questions).

## Pending
- Re-run `synth_site.py` on 07's 50K build when it exists, and the projection with 07's measured family sizes.
- Pages deploy timing in the owner's public test repo (`deployment.md` 12.10), after the owner confirms the push.
- ADR 0005 text still shows the old push command; 00 owns it (see Dependencies).

## Blocked
- TMDB terms (redistribution, ML, caching, images, attribution): Unverified, page blocked by Zscaler.
- Any public deploy of real data: blocked by owner decision 1 until `licensing.md` §8 is approved.
- GitHub's atomic-push support and Pages build time: Unverified until a real push.

## Dependencies / notes for 00
- ADR 0005 step 2 push command (`--force-with-lease=deploy:<old> ... deploy deploy-previous`) fails on a first
  release; point it at `deployment.md` 8.1.
- The `SF_PUBLISH_TEST_HOOK` env var runs a shell command before the ref transaction (tests only; documented in
  both script headers). It must stay unset in real use.
- A synthetic manifest (`synthetic: true`) raises the test-mode size ceiling to 700 MB. The 10,000-file guard and all
  content checks are unchanged.

## 00 review must-fix (done, 2026-12-22)
`check_site.py` trusted a self-declared `synthetic: true` to raise the test ceiling. Now, when the manifest says
synthetic, every `id` value in every data JSON (scalar or list, any depth: films, cards, titles) must be an int
>= 1,000,000,000, and no record may carry `p`; otherwise the check fails. The third check (film ids against real
build manifests) was not added: manifests hold no id lists, so it would need reading real shards (00 said the first
two are enough). Tests added in `test_synth_site.py`: a generated build with TMDB-range ids and `p` relabelled
synthetic is rejected; the real s5000 build relabelled synthetic is rejected (films ids, cards ids, `p`);
`synth_site.py` output still passes. Re-run (Measured): synth 9 OK; check_site + serve 42 OK; publish/rollback
60 passed, 0 failed; CLI `synth_site.py ... --check config/site.toml` ok (5,124 files).
Limit: binary shards (`.bin.gz`) cannot be checked for ids; a relabelled real build is still caught through its
films/cards JSON.


## Wave 2 (2026-12-22): schema 2 gate, 50K and E1 synthetic sites, local `pages-test`

Task from 00 after `P2A-07` ("What 10 must change"). Nothing committed or pushed; no remote, `main` or `deploy`
touched.

### Files modified (all owned by 10)
- `config/site.toml`: `supported_schema = [1, 2]`; `[fields] titles = ["id", "t", "ot", "y"]`.
- `infra/pages/check_site.py`: new `is_meta_path()`; audit files in any `v<N>/builds/` count as metadata (was
  `v1/builds/` only). Index files unchanged (`index.*`).
- `infra/pages/test_check_site.py`: `make_build(schema=, titles=)`; new class `Schema2Test` (6 tests: v2 build with
  titles passes; config values; schema 3 fails; titles leaf extra key fails; denied key and IMDb-like string in a
  titles leaf fail; `is_meta_path` positives and negatives).
- `infra/pages/synth_site.py`: takes schema version and `v<N>/` prefix from the real build; columnar title leaves;
  `--single KIND/STEM=BYTES` for non-shard files (bm25 docs, cards); `--web DIR` assembles through `assemble.sh
  --noindex` (temp dir removed); synthetic titles now start with "Synth " (two short generated titles, "Ka Ka" and
  "Ze Ren", equalled real 50K titles by chance; found by the new test).
- `infra/pages/test_synth_site.py`: +4 tests (v2 prefix + columnar titles; `--single`; `--web`; real 50K shape
  without real content, skipped if the build is absent).
- `docs/architecture/deployment.md` §12.10: rewritten (new generator options, measured rows, local `pages-test`,
  owner steps to enable Pages from `pages-test` / root, deploy timing method, cleanup).

### Tests (Measured, M4 Pro, 2026-12-22)
| Command | Result |
|---|---|
| `python3 -m unittest infra/pages/test_check_site.py` | Ran 42, OK (36 before + 6) |
| `python3 -m unittest infra/pages/test_serve.py` | Ran 6, OK |
| `python3 -m unittest infra/pages/test_synth_site.py` | Ran 13, OK (9 before + 4) |
| `bash infra/pages/test_publish_branch.sh web data/site/2026-12-15-8150f71e-s5000 config/site.toml` | passed 60, failed 0 |
| Real 50K build assembled with `web/` (scratch, deleted), `check_site.py --mode test` | 343 files, 15,870,316 B; 1 error only: `build_id missing or dirty` (expected until commit + clean rebuild) |

### Synthetic sites (Measured; scratch `data/synth/`, gitignored: `git check-ignore -v` -> `.gitignore:6:/data/`)
`B50=data/site/2026-12-15-d19561ee-s50000-dirty`; full commands in `deployment.md` §12.10.

| Site | Build id | Files | Bytes | Generate (`/usr/bin/time -p`) | check_site test |
|---|---|---|---|---|---|
| (a) 50K mirror + `web/` | `2026-12-15-synth0001-s49328` | 343 | 15,852,200 | 15.1 s | ok, 0 errors |
| (b) E1 projection + `web/` | `2026-12-15-synth0002-s1197024` | 7,297 | 375,927,569 | 5 min 16 s | ok, 0 errors |

(a) per family equals the real 50K build in file counts; bytes within 1.1 % (titles 1,512,697 vs 1,529,381; others
within 0.7 %). The real 50K build assembled with today's `web/` is also 343 files (15,870,316 B).
(b) per family against 07's table: films 2,049 / 207.8 MB; neighbours 513 / 65.2 MB; bm25 4,098 / 60.4 MB (docs
3.6 MB); titles 588 / 36.9 MB; cards 4.1 MB; audit 1.0 MB. Target ≈ 376 MB, ≈ 7,300 files.

Content checks on (a) (script against the real 50K films/cards/titles shards): 222,497 real strings (>= 4 chars) vs
284,908 synthetic: overlap 0; 152,747 synthetic ids, min 1,000,000,000, 0 below 1e9, 0 shared with real; no `p` key;
no shared shard file name; manifest `synthetic: true`, `public: false`, `test_only: true`, no attribution. (b):
`synthetic_id_errors` empty on every JSON file, no `p`. Both: `robots.txt` = `User-agent: *` / `Disallow: /`;
`index.html` has `<meta name="robots" content="noindex">` (08's `web/`). `.bin.gz` shards are random bytes.

### Local branch `pages-test` (not pushed)
`bash infra/pages/publish_branch.sh data/synth/a-s50000 config/site.toml test pages-test` -> `published
2026-12-15-synth0001-s49328 -> pages-test 736676e (previous: 0000000)`, 1.9 s. One parentless commit, 344 files
(incl. `.nojekyll`). `HEAD`/`main` unchanged (checked), no `deploy`/`pages-test-previous` created, no remote touched.

Push command for 00 (test repo only; **not** `origin`, which is `story-forensics`):
`git push --atomic --force-with-lease=refs/heads/pages-test: https://github.com/OWNER/REPO.git refs/heads/pages-test`
(The script prints it with `origin`; replace with the test repo URL.)

### Completed
Config/check_site schema 2 + titles + `v<N>/builds/`; tests; all four infra suites re-run; sites (a) and (b);
local `pages-test`; `deployment.md` §12.10 owner steps (enable Pages from `pages-test` / root, timing via Actions
run + `gh api .../pages/builds/latest` + first-200 poll of a content-hashed shard URL, cleanup).

### Pending
- Owner: create the public test repo and confirm the push; then the timing runs (a), (b), rollback.
- Local publish time of (b) not measured (would add ~376 MB of blobs to `.git`).
- Whether the Pages CDN caches a 404 per query string (the poll uses `?n=<time>`): Unverified.

### Blocked
- `check_site.py` on the real 50K build: only the dirty build id (needs commit + clean rebuild; owner/00).
- Real-data deploys: unchanged (owner decision 1, `licensing.md` §8).

### Notes for 00
- `publish_branch.sh` prints `origin` in the push line; for `pages-test` the remote must be the test repo URL.
- `data/synth/` holds ~388 MB; delete with `rm -rf data/synth/` after the timing test. `pages-test` objects sit in
  this repo's `.git` (~16 MB) until the branch is deleted and gc runs (§12.10 cleanup).


## Wave 3 (2026-12-23): incremental deploy commits, upload stones, squash, F6

Task from 00 after the failed roll-forward (`PROJECT_STATUS.md` P2A; `P2A-00` gate report §3, §7.2). Worked on
`main`'s working tree (1641818). Nothing committed, nothing pushed, no remote ref touched. Local refs of this repo
untouched (`pages-test` 736676e, `pages-test-previous` e2d0928); all git experiments ran in scratch repos.

### Findings
- **F-W3-1 (Measured): push excludes a parent's blobs only at the same path.** Besides the parentless problem 00
  found, git's sparse object walk (on by default) treats a blob as already on the remote only where the parent tree
  has it at the same path. A first stone design that put chunks under a hidden `.upload/` directory made the final
  commit re-send the full 4.39 MB test site. Stones now write chunks at their real paths.
- **F-W3-2 (Measured): only edge commits count.** In a scratch repo: commit with an unrelated parent whose tree is
  identical to the remote tip's: pack 6.0 MB of 6.0 MB; child of the remote tip with the same tree: 157 B. So a
  rollback commit gets both releases as parents, and after a rollback the way back is another rollback, not a
  re-publish (section 8.1).
- Each incremental release also re-sends the audit file (1.0 MB at E1 scale) and the changed kind indexes.

### Design chosen (and why)
1. **Incremental is the default** in `publish_branch.sh` (parent = current tip). Parentless commits cost a full
   upload per release, which this network cannot do; there is no case in our flow where parentless is better
   except a deliberate squash. `--parentless` stays for measurement.
2. **Upload stones** (`stones.py`, used by publish and squash; `--chunk-mb`, default 60): no push adds more than
   one chunk. Pushed to `<branch>-upload`, never to the Pages branch.
3. **Rollback = roll-forward commit** with parents (current tip, previous release), not the ref swap: both refs
   only move forward (no force), the push is one commit (< 4 KB), and history records the rollback. The swap would
   also send no blobs, but it moves `deploy` backwards (force push) and leaves the withdrawn release reachable only
   through `deploy-previous`.
4. **Squash** (`squash_branch.sh`): rebuild as [stones] -> P' (tree of deploy-previous) -> [stones] -> D' (tree of
   deploy), tree ids checked, one ref transaction; `--no-previous` keeps one site. Honest cost: a full upload of
   the kept trees (~376 MB per E1-scale site) in <= 60 MB pushes, then a tiny leased force push. Run it when
   reachable blob bytes pass ~1.5x the site or 700 MB, or after a full rebuild (`--no-previous`).
All earlier gates are kept: private snapshot, `check_site.py`, `--no-filters` blobs, tree = site by path and blob id,
one ref transaction with old-value checks, test hook for concurrent changes.

### Files modified / added (all owned by 10)
- `infra/pages/publish_branch.sh`: incremental default, `--parentless`, `--chunk-mb`, stones, ancestry check,
  push lines for stones and cleanup, summary line with new-blob bytes.
- `infra/pages/rollback_branch.sh`: roll-forward commit (two parents) instead of the swap; refuses equal trees and
  upload stones; no longer requires a parentless target.
- New: `infra/pages/stones.py`, `infra/pages/squash_branch.sh`, `infra/pages/touch_shards.py` (re-encode N shards
  with the same content and fix every reference; passes `check_site.py`), `infra/pages/check_synth_reader.mjs`
  (08's engine over HTTP: film page, neighbours, title search, synopsis search).
- `infra/pages/test_publish_branch.sh`: 60 -> 89 checks (incremental parent, pack sizes, one-shard change, plain
  fast-forward push, stones, squash, squash `--no-previous`, rollback as roll-forward, stale refs).
- `infra/pages/synth_site.py`: `--faithful` mode (F6); `infra/pages/test_synth_site.py`: +1 test (14).
- `docs/architecture/deployment.md`: §8.1 rewritten; §12.10 `--faithful`; new §12.11 (commands for 00).

### Tests (Measured, M4 Pro, 2026-12-23)
| Command | Result |
|---|---|
| `bash infra/pages/test_publish_branch.sh web data/site/2026-12-15-8150f71e-s5000 config/site.toml` | passed 89, failed 0 (~3 min 50 s) |
| `python3 -m unittest infra/pages/test_check_site.py infra/pages/test_serve.py` | Ran 48, OK |
| `python3 -m unittest infra/pages/test_synth_site.py` | Ran 14, OK |
| `bash -n infra/pages/*.sh` | ok |

Selected measured lines from the publish suite (s5000 site, 4.39 MB pack): parentless re-publish 4,389,457 B;
incremental unchanged 220 B; one shard changed 44,668 B (shard + its index + audit); stones at 1 MB chunks: 4
stones, largest push step 1,019,843 B; squash dropped reachable blob bytes 8,914,135 -> 6,720,210 (= the two
trees' union); rollback push < 4 KB.

### Push sizes for the synthetic sites (Measured; scratch repo borrowing this repo's objects read-only via
`objects/info/alternates`; `git pack-objects --revs --thin --stdout | wc -c` for new ^old)
| Site | (i) first | (ii) unchanged: parentless / incremental | (iii) 5 % shards: parentless / incremental |
|---|---|---|---|
| (a) `data/synth/a-s50000` | 15,659,452 | 15,659,453 / 223 | 15,765,656 / 826,973 |
| (b) `data/synth/b-e1-projection` | 374,714,791 | 374,714,791 / 223 | 377,366,473 / 20,405,455 |
(iii) = `touch_shards.py --fraction 0.05 --seed 7` (a: 14 of 289 shards; b: 362 of 7,243). Local publish of (b): 18 s.
First incremental publish of (b) on 736676e with default stones: 7 pushes, pack bytes 56,914,529 / 58,510,151 /
60,033,329 / 59,942,227 / 60,003,975 / 60,050,263 / 19,013,923; release tree = e2d0928's tree (dbe63545).
Real push times through the proxy: Unverified (no push made).

### F6 (09): synthetic sites now readable by the page (`--faithful`)
Old mode, served by `serve.py` and checked with `check_synth_reader.mjs`: 7 of 8 checks fail (film not in its
shard, no pool tiers, title index has no key-range leaves, BM25 docs "bad magic, expected SFD1"): F6 reproduced.
`--faithful` (schema 2): ids `base + i + k*fm` with base = smallest multiple of lcm(films, neighbours moduli) >=
1e9, so every id is in its `id mod N` shard; 26 % pool films with 50-neighbour lists (07's `write_neighbours`);
BM25 docs + term shards from the synthetic overviews with tokenizer v1 (07's writers; 40 % English stopwords in the
text so lengths are realistic); titles via 07's `build_leaves` (key-range-v1); `format_version` on every kind; real
genre lookup shape. 50K faithful site (`--seed 1`, with `web/`): 336 files, 16,127,749 B, check_site ok, 20.7 s;
`check_synth_reader.mjs` 8/8 pass (pool film 1000000008 with 50 neighbours, non-pool film, title search,
synopsis search top 20 with row titles). Per family vs real 50K (stored bytes): films 8,516,379 vs 8,509,733;
neighbours 3,067,748 vs 2,677,535 (+15 %); bm25 2,785,628 vs 2,476,938 (+12 %); titles 1,089,486 vs 1,529,381
(-29 %, 18 vs 25 leaves); cards 167,664 vs 173,643. Only films is sized to target; other families follow content.
E1-shape faithful site `data/synth/c-e1-faithful` (command in `deployment.md` §12.10; 8 min 42 s, 5.0 GB peak RSS):
7,117 files, 387,535,163 B, check_site ok, reader check 8/8 over `serve.py`. Families: films 207.7 MB; neighbours
87.9 MB (pool share 26 % overshoots E1's 23 %: 338,388 vs 279,624 pool films); bm25 60.0 MB; titles 26.6 MB (408
leaves); cards 3.9 MB. It shares no blob with (b), so pushing it is another full upload in stones.
Not checked: the browser UI rendering on the faithful sites (engine-level check only; 09 owns UI flows).

### Proposed ADR 0005 amendment (text for 00, who owns the ADR)
> **Amendment 1 (2026-12-23, proposed by 10): incremental deploy commits.** Replaces "`deploy` is one parentless
> commit ... replaced on each release" in Decision 1.
> - Each release is a new commit on `deploy` whose parent is the current tip (`publish_branch.sh`, default). Git
>   push sends only blobs the parent does not hold at the same path, so a release uploads its changed shards plus
>   the indexes and audit file (Measured: unchanged E1-shape re-publish 223 B, 5 % of shards changed 20.4 MB,
>   against 374.7 MB for a parentless commit). Normal releases and rollbacks are fast-forwards; leases stay as a
>   compare-and-swap.
> - A release adding more than 60 MB of new blobs is split by upload stones pushed to `deploy-upload` (never a
>   Pages source), so no single push exceeds ~60 MB (this network's proxy kills uploads at ~58 s).
> - Rollback is a new commit with the previous release's tree and parents (tip, `deploy-previous`); `deploy` and
>   `deploy-previous` both move forward; the push carries no blob.
> - The branch is squashed (`squash_branch.sh`) when its reachable blob bytes pass ~1.5x the site or 700 MB, or
>   after a full data rebuild (`--no-previous`). A squash is a full upload in stones plus one leased force push.
> - Consequence: the repo holds one site plus the changes since the last squash (was: about one site). The 1 GB
>   repo guidance still holds with the squash rule. Pushes from a CI runner (option b in `P2A-00` §7.2) remain a
>   fallback if the proxy limit changes.
> - Verified locally only (89 checks, bare remote); first real push pending (`deployment.md` §12.11).

### Completed
Tasks 1-4 and the 00 command set for task 5 (`deployment.md` §12.11); F6 fixed in `--faithful` mode and checked
at 50K with 08's engine; docs updated; ADR amendment text above.

### Pending
- 00: run §12.11 on `pages-test` (first incremental push of (b) in 7 pushes; then unchanged, 5 %, rollback).
  Real push times, whether `pages-test-upload` pushes start Pages builds, and GitHub's handling of atomic pushes
  are Unverified until then.
- 09: re-run part B on a `--faithful` site (UI-level flows not checked by 10).
- 00: ADR 0005 amendment; `PROJECT_STATUS.md`.

### Blocked
- Nothing new. Real-data deploys stay blocked by owner decision 1 (`licensing.md` §8).

### Notes for 00
- `publish_branch.sh` output now has several `push:` lines; run them in order (§12.11 loop). Scripts that
  `eval` all lines at once would push stones and release together, which defeats the chunking.
- `touch_shards.py` is a test/measurement helper; it never runs in a real release.
- `check_synth_reader.mjs` imports `web/js/engine/*` unchanged; if 08 changes the Store API it must follow.

## Addendum 2026-12-23: wsrv.nl poster fallback (owner decision)

**Objective.** Posters stay on `image.tmdb.org`; `https://wsrv.nl` is a fallback used only after a TMDB image load
fails. Allow it in the CSP check, document privacy and the licensing question. web/ not edited (08's).

**Files inspected.** `config/site.toml`, `infra/pages/check_site.py`, `infra/pages/test_check_site.py`,
`infra/pages/synth_site.py` (its CSP is `img-src 'self'`, no images; unchanged), `web/index.html` line 7 (read
only), `deployment.md` §6/§9/§9a/§12 check table, `licensing.md` §3a/§8. Read-only precedent:
`../cinematic-universe/README.md` 484-486, `../cinematic-universe/docs/architecture/SECURITY_CSP_ASSESSMENT.md` 19, 47.

**Files modified.**
- `config/site.toml [csp]`: `img_src_allowed = ["'self'", "https://image.tmdb.org", "https://wsrv.nl", "data:"]`;
  `third_party_origins = { img-src = ["https://image.tmdb.org", "https://wsrv.nl"] }`. The checker logic was already
  config-driven; only its comment changed in `check_site.py`.
- `infra/pages/test_check_site.py`: 3 new tests: owner policy passes with no warnings; look-alikes fail
  (`http://wsrv.nl`, bare `wsrv.nl`, `https://*.wsrv.nl`, `https://images.weserv.nl`, `https://wsrv.nl.evil.example`,
  `https://evil.wsrv.nl`, `https://wsrv.nl:8443`); `wsrv.nl` in `connect-src`, `script-src` or `default-src` fails.
- `deployment.md`: §6 poster row, §9 CSP bullet, §9a fallback privacy table and notice text, §12 check table row.
- `licensing.md`: §3a amendment note and rule row; §8.1 row; §8.3 new item 9 (wsrv.nl vs TMDB image terms,
  Unverified; precedent; reliability).

**Tests (Measured, run after 08's stash/pop; edits re-confirmed present).**
- `python3 -m unittest test_check_site`: Ran 45, OK. `test_serve`: Ran 6, OK. `test_synth_site`: Ran 14, OK.
- `bash infra/pages/test_publish_branch.sh web data/site/2026-12-15-8150f71e-s5000 config/site.toml`: passed 89,
  failed 0.
- `check_csp` on `web/index.html` with line 7's `img-src` replaced by `'self' https://image.tmdb.org https://wsrv.nl
  data:`: no errors, no warnings. The current line 7 (without wsrv.nl) also still passes.

**Needed in web/ (08 / 00).** `web/index.html` line 7: change `img-src 'self' https://image.tmdb.org;` to
`img-src 'self' https://image.tmdb.org https://wsrv.nl data:;`. Without it the browser blocks the fallback.
The "hide posters" toggle, if built, must also stop wsrv.nl requests; the site notice should name both hosts.

**Completed.** CSP check, tests, deployment.md privacy, licensing.md question.
**Pending.** 08's CSP line change; 06 review of the notice wording.
**Blocked.** TMDB image terms and wsrv.nl logging policy: Unverified (Zscaler).

## Addendum 2026-12-23 (2): wsrv.nl poster fallback disabled (owner decision)

**Objective.** Owner decision 2026-12-23: the wsrv.nl fallback is off by default behind a build-time flag, removed from
the production CSP; any activation needs explicit owner approval after the licensing assessment. This is not licensing
approval. 08 changed `web/` in parallel (flag in `web/js/poster-proxy.js`); 10 did not edit `web/`.

**Files modified.** `config/site.toml`, `infra/pages/check_site.py`, `infra/pages/test_check_site.py`,
`docs/architecture/deployment.md` (header, §6, §9, §9a, §12.5), `docs/architecture/licensing.md` (§3a, §8.1 row,
§8.3 item 9). `docs/architecture/security.md` does not exist; nothing to change there.

**Changes.**
- `[csp] img_src_allowed = ["'self'", "https://image.tmdb.org", "data:"]`; `third_party_origins.img-src` = TMDB only.
  `data:` kept: it was allowed before the wsrv.nl change (P1S-10) and the checker tolerates it; the site does not use it.
- `[features] poster_proxy = false`, `poster_proxy_owner_approved = ""`; `[poster_proxy] img_src_extra =
  ["https://wsrv.nl"]`, `proxy_hosts` (wsrv.nl, weserv.nl, i0-i3.wp.com, statically.io, imagekit.io, cloudinary.com,
  imgix.net, imgproxy.net, corsproxy.io, allorigins.win), `source_flag = "POSTER_PROXY_ENABLED"`.
- `check_site.py`, flag off: (a) any CSP directive naming a proxy host (or subdomain, any port, any case, with or
  without scheme) fails with a named error, in addition to the allow-list; (b) every shipped `.js/.mjs/.cjs/.html/.htm/
  .json` outside `data/` is scanned for assignment-like uses of the flag (`=`, `||=`, `&&=`, `??=`, `:`, quoted keys,
  `x["flag"] =`, destructuring defaults); any value other than the literal `false` fails (fails closed: `!0`, `1`,
  `Boolean(1)`, `(true)` all fail). Comparisons and `=>` are not assignments; HTML comments and whole-line JS comments
  are ignored; a trailing `//` comment is cut from the value. (c) A shipped file that names a proxy host while no
  `POSTER_PROXY_ENABLED = false` exists anywhere fails. Flag on: `https://wsrv.nl` allowed in `img-src` only
  (look-alikes and other directives fail as before), a warning is always emitted, and `--mode public` fails without
  `poster_proxy_owner_approved` (YYYY-MM-DD).
- Docs: fallback stated as disabled; privacy: only TMDB's CDN receives IP, User-Agent and poster URLs; activation path =
  licensing answer (8.3 item 9) + owner approval (ADR amendment) + config flag and date + CSP + source change and notice.

**Tests (Measured, 2026-12-23, after 08's change landed; `web/index.html` img-src = `'self' https://image.tmdb.org`).**
- `python3 -m unittest infra/pages/test_check_site.py`: Ran 57, OK (12 new in `PosterProxyTest`; the old
  "wsrv passes" test now asserts wsrv fails by default; the real `web/index.html` CSP test passes with proxy hosts on).
- `python3 -m unittest infra/pages/test_serve.py`: Ran 6, OK. `infra/pages/test_synth_site.py`: Ran 14, OK.
- `bash infra/pages/test_publish_branch.sh web data/site/2026-12-15-8150f71e-s5000 config/site.toml`: passed 89, failed 0.
- Flag scan over current `web/` (non-test files): one assignment, `web/js/poster-proxy.js` = `false`.

**Outstanding / notes for 08 and 00.** Do not write `POSTER_PROXY_ENABLED = true` in a trailing (same-line) comment or in
a block comment line that does not start with `/*` or `*`: the scan would fail the build (by design). Not covered:
runtime overrides such as `Object.defineProperty` or a URL parameter that turns the proxy on without assigning the
flag; the CSP still blocks wsrv.nl in that case. No commits made.
Completed: items 1-4. Pending: none. Blocked: none.
