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
