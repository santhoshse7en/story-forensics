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

