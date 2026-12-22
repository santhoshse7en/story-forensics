# P1S-10 devops-security: proof-slice deploy preparation

Date: 2026-12-22. Branch: `p1-proof-slice` (worktree `competent-bun-7261fe`). Nothing committed, pushed, deployed or
created on GitHub.

## Objective

1. Fix `.gitignore` so `data/` stops hiding `docs/data/`; check for other silently ignored paths.
2. Prepare, not run, a private test deploy of the proof slice to GitHub Pages.

## Files inspected

`.agents/roles/10-devops-security.md`, `AGENTS.md`, `PROJECT_STATUS.md`, `PROJECT_ROADMAP.md` (proof slice),
`docs/architecture/{deployment,licensing}.md`, `docs/architecture/backend.md` §1.3-1.4, §2.1-2.6, §3,
`docs/architecture/frontend.md` §6-7, `docs/decisions/0002`, `0003`, `docs/agents/FILE_OWNERSHIP.md`,
`../cinematic-universe/DATA_NOTICE.md` (read only).

## Completed

### 1. `.gitignore`

Change (anchored root dirs; nothing that was ignored before is now tracked, except `docs/data/`):

```diff
-data/
+# Anchored with a leading "/": an unanchored "data/" also matched docs/data/ (fixed 2026-12-22).
+/data/
+/web/data/
 artifacts/
 outputs/
+site-data-*.tar*
+*.tar.zst
 ...
-models/
+# Root only, so a source module named models/ is not hidden; weights anywhere are caught by extension below.
+/models/
 ...
 .claude/settings.local.json
+.claude/worktrees/
```

Why: `/web/data/` stops a local copy of shards in 08's folder from being committed; the tarball patterns cover the
deploy data tarball; `/models/` stops hiding a future source module such as `src/storyforensics/models/` (weights stay
ignored by `*.onnx`, `*.safetensors`, `*.gguf`, `*.pt`, `*.ckpt`). `.claude/worktrees/` was only in the main
checkout's local `.git/info/exclude`, so other clones would see it.

Kept unanchored on purpose (never source, safe to ignore anywhere): `artifacts/`, `outputs/`, `build/`, `dist/`,
`_site/`, `logs/`, `secrets/`, `.cache/`, `node_modules/`, `__pycache__/`.

Ignored paths found (Measured, `git status --ignored --short` before the fix):

| Checkout | Ignored | Rule | Intended? |
|---|---|---|---|
| worktree | `docs/data/` | `.gitignore:5 data/` | **No** (the bug) |
| main (read only) | `docs/data/` | `.gitignore:5 data/` | **No** (same bug; 02's `P0_DATASET_AUDIT.md`, `P1_DATA_ARCHITECTURE.md` exist there and were never committed) |
| main | `data/` (holds `p1/`) | `data/` | yes |
| main | `experiments/retrieval/p{0,1}/__pycache__/` | `__pycache__/` | yes |
| main | `.claude/worktrees/` | `.git/info/exclude:7` | yes |

Search for other directories that an unanchored pattern could hide (Measured): `find <checkout> -type d \( -name data
-o -name artifacts -o -name outputs -o -name models -o -name secrets -o -name build -o -name dist -o -name logs -o
-name _site -o -name node_modules -o -name .cache \)` in both checkouts found only `data/` and `docs/data/`.
`git ls-files` shows no tracked file under such a directory.

Verification (Measured):

```
$ git check-ignore -v docs/data/P1_DATA_ARCHITECTURE.md data/site/x web/x      # exit 0
.gitignore:6:/data/	data/site/x
$ git check-ignore -v -n docs/data/P1_DATA_ARCHITECTURE.md web/x
::	docs/data/P1_DATA_ARCHITECTURE.md
::	web/x
$ git check-ignore -v --no-index web/data/x models/x x.onnx logs/a.log build/x _site/x .env secrets/k \
    site-data-2026.tar.zst .claude/worktrees/x        # all ignored, each by the expected line
```

After the fix, `git status --ignored` in the worktree shows `docs/data/` as untracked (`??`), and only `data/` and
`pipelines/corpus/p1s/__pycache__/` (02's work in progress) as ignored.

### 2. Test-deploy plan

`docs/architecture/deployment.md` §12 "Proof-slice test deploy (prepared, not run)". Also updated §2 (gitignore note)
and the status line. Supporting files (all new, owned by 10):

| File | Purpose |
|---|---|
| `infra/pages/proof-slice.yml.draft` | Workflow draft: `workflow_dispatch` only, build -> deploy -> measure; actions pinned by SHA. Not in `.github/workflows/`, so it cannot run |
| `infra/pages/assemble.sh` | `web/` -> `_site/`, `data/site/<build_id>/` -> `_site/data/`, `--noindex` writes `robots.txt`; refuses `web/data/`, strips `.DS_Store`/`._*`, copies symlink targets |
| `infra/pages/check_site.py` | Pre-deploy gate (12.5): audit sha256 vs files, unlisted files, name hashes, allow-list, IMDb/restricted keys, overview ≤ 600, `public: false`, size ceilings, denied file types, noindex |
| `infra/pages/test_check_site.py` | 12 unit tests on a synthetic tree (no TMDB data) |
| `infra/pages/measure.sh` | Post-deploy headers and bytes on the wire |
| `config/site.toml` | Field allow-list (from licensing.md §3 and backend.md §2.3), deny lists, size ceilings |

### Tests performed (all Measured)

- `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest infra/pages/test_check_site.py -v` -> `Ran 12 tests ... OK`
  (Python 3.14.3). Covers: clean tree passes; public mode refuses an unaccepted licence and a `-s<N>` sample build;
  `public: true` fails test mode; tampered shard (size and sha256); unlisted file, `.sqlite`, image under `data/`;
  `imdb_id` key; `tt0111161` string; 602-char overview; missing noindex; 50-byte file ceiling; `web/data` refused;
  macOS metadata stripped.
- Smoke test: synthetic build -> `assemble.sh` -> `check_site.py` (`"ok": true`, 9 files, 1,615 bytes) ->
  `python3 -m http.server` on 127.0.0.1 -> `/bin/bash infra/pages/measure.sh http://127.0.0.1:8765/ <site>` under
  macOS bash 3.2.57: 7 rows, all 200, wire bytes = local bytes (the local server does not compress; this says nothing
  about Pages).
- Tarball command on macOS bsdtar 3.5.3: `COPYFILE_DISABLE=1 tar --no-mac-metadata --no-xattrs -czf ...` lists only
  the build directory.
- Workflow draft parses as YAML (`python3 -c "import yaml; yaml.safe_load(...)"`: jobs build, deploy, measure).
  `bash -n` passes for both scripts. Not linted with `actionlint` (not installed) and never run on GitHub.

### Sources fetched (2026-12-22, `curl --cacert ~/.config/certs/ca-with-zscaler.pem`, all HTTP 200)

docs.github.com pages: "What is GitHub Pages?", "GitHub Pages limits", "Creating a GitHub Pages site", "Changing the
visibility of your GitHub Pages site" (enterprise-cloud), "Using custom workflows with GitHub Pages", "Unpublishing a
GitHub Pages site", "Deleting a GitHub Pages site", "Configuring a publishing source". Action tags via
`git ls-remote https://github.com/actions/<name>.git`. Facts taken from them are in deployment.md §12.1.

## Key findings

- **Sourced:** Pages on a private repo needs Pro, Team, Enterprise Cloud or Enterprise Server; with Free the repo must
  be public. The site is public on the internet even when the repo is private. Access-controlled ("private") Pages
  needs an Enterprise Cloud organisation.
- So the "private test deploy" is a public, unlisted URL. Its data is exposed to anyone with the link; the licence
  gate applies. Deployment.md §12.2 gives three payloads (real, real without overviews, synthetic).
- **Unverified (from memory of RFC 9309):** crawlers read `robots.txt` only at the host root, so on a project site
  (`<user>.github.io/<repo>/`) our `robots.txt` does nothing. The noindex meta tag in `index.html` (08) is the real
  control, and it does not stop people.
- Risk for 08: if Pages sends `.json.gz` with `Content-Encoding: gzip`, the browser inflates it and a
  `DecompressionStream('gzip')` on top would fail. Reader should check the `1f 8b` magic bytes. Unverified until
  measured.
- Conflict with backend.md §1.3: sample (`-s<N>`) builds are "never deployed". The proof slice is a sample. The checker
  allows `-s<N>` in test mode only; 07 needs the same exception in S10.
- The latest action majors (checkout v7, configure-pages v6, upload-pages-artifact v5, deploy-pages v5) are newer
  than the docs examples (v6/v5/v4/v4). Inputs are unchanged in the draft but this is Unverified.

## Pending

- Fill the deployment.md §6 budget and replace Unverified rows in §1 after a real deploy (needs the deploy).
- Run `check_site.py` on 07's real proof-slice export when it lands (not present in this worktree when I checked).
- `config/site.toml` keys for `dna`, `pairs`, `lookup` and kind indexes (not in the proof slice).

## Blocked

- The test deploy itself: needs the owner answers in deployment.md §12.8 (account/plan, acceptance that the URL is
  public, payload choice and licence acceptance, approval for repo/push/upload/workflow, teardown deadline).

## Not checked

- Whether `gh` is preinstalled on hosted runners, whether a private release asset is readable with the job token,
  and whether `workflow_dispatch` needs the default branch (all Unverified; the draft depends on the first two).
- The TMDB terms (blocked by Zscaler); I followed `licensing.md` and `DATA_NOTICE.md`.
- The owner's GitHub plan.
- `docs/data/*.md` content (02's files; I only confirmed they exist and are no longer ignored).

## Files modified

`.gitignore`, `docs/architecture/deployment.md` (§12 added, §2 and status line edited). New: `config/site.toml`,
`infra/pages/{assemble.sh, check_site.py, test_check_site.py, measure.sh, proof-slice.yml.draft}`, this report.

## Dependencies

- 07: test-mode exception for `-s<N>` builds; confirm the exporter's allow-list equals `config/site.toml [fields]`.
- 08: noindex meta tag for test builds; gzip magic-byte check; no `web/data/`; `web/` servable without a build step.
- 09: browser first-visit transfer measurements after the deploy.
- 00: commit `docs/data/*.md` (now visible to git); record the owner answers.

## Addendum (2026-12-22, later): posters, fonts, explore-all-films

### Objective

Record three owner decisions (confirmed to 00; not re-litigated): (1) posters shown, hot-linked on demand from
`image.tmdb.org`, never rehosted or proxied; (2) self-hosted SIL OFL fonts allowed; (3) the final product lets visitors
explore all films in the snapshot, lazy-loaded. Add the poster field and CSP rule to the deploy gate.

### Files inspected

`config/site.toml`, `infra/pages/check_site.py`, `infra/pages/test_check_site.py`, `docs/architecture/licensing.md`,
`docs/architecture/deployment.md`, `web/index.html` (08's, read only), `data/corpus/proof-s5000/corpus.parquet` schema
(02's, read only), `../cinematic-universe/DATA_NOTICE.md` (read only), source DB table `movies` (read only, `mode=ro`).

### Evidence (Measured)

Poster regex `^/[A-Za-z0-9_-]{1,64}\.(jpg|png)$` (from `config/site.toml`, `re.fullmatch`) on every row of `movies`,
opened `file:.../cinematic.sqlite?mode=ro` (full pass, not a sample):

```
rows 1,287,230; poster_path null or empty 294,083; non-empty 993,147
match 993,147; fail 0
extensions: jpg 993,147; lengths 29 (3), 30 (436), 31 (26,710), 32 (965,998)
non-alphanumeric characters between "/" and ".jpg": none
```

`data/corpus/proof-s5000/corpus.parquet` had no `poster_path` column when read (02 is adding it); not checked there.

`web/index.html` (08's current version), via `check_site.check_csp`: no errors, no warnings. Its CSP has
`img-src 'self' https://image.tmdb.org` and it has `<meta name="referrer" content="no-referrer">`.

### Files modified

- `config/site.toml`: `p` added to `[fields].films`; new `[validate] film_p_pattern`; new `[csp]` section. Additive.
- `infra/pages/check_site.py`: `p` value check (null tolerated, key optional); CSP and referrer meta check on every
  root `.html` page (`index.html` must have a CSP); warnings in `stats.warnings` (do not fail the gate).
- `infra/pages/test_check_site.py`: fixture page now carries a CSP and referrer meta; 13 new tests.
- `docs/architecture/licensing.md`: section 3a (posters, fonts, decisions); poster row in section 3; sections 2, 4, Q5.
- `docs/architecture/deployment.md`: status line; section 6 rows (posters, fonts, full-catalogue placeholder) and the
  budget note; section 9 CSP; new section 9a privacy; section 12.5 rows.

### Tests performed

`PYTHONDONTWRITEBYTECODE=1 python3 -m unittest infra/pages/test_check_site.py -v` -> `Ran 25 tests ... OK` (12 old,
13 new). New tests: valid poster passes; `p` must be in `fields_published`; 12 bad values fail (absolute URL,
protocol-relative, `..`, sub-path, query, `.svg`, no leading slash, trailing newline, bare `/`, `%2e`, integer, empty
string); null tolerated; `poster_path` key still denied; CSP missing; the older 08 policy (`img-src 'self' data:`)
passes; seven broader `img-src` additions fail (`*`, `https:`, `https://*.tmdb.org`, `http://image.tmdb.org`,
`image.tmdb.org`, another host, `image.tmdb.org.evil.example`); TMDB in `connect-src` fails; no explicit `img-src` or
no `'self'` fails; a narrower path `https://image.tmdb.org/t/p/` passes; two CSP tags fail and missing referrer warns;
the real `web/index.html` passes.

### Completed

All four tasks above.

### Pending

- Run the gate on 07's real export once `p` is in it.
- Fill deployment.md section 6 poster/font rows after measurement; 07 sizes full-catalogue explore (P2).

### Blocked

- TMDB terms on images and attribution: Unverified (page blocked by Zscaler). Added to owner question 5.

### Owner-facing caveats

1. Image rights belong to the studios and artists, not TMDB or us. We rely on the owner's precedent and TMDB's
   terms (unread). A takedown request means dropping `p` for that film in the next build, or unpublishing.
2. Every poster request sends the visitor's IP (and User-Agent) to TMDB's CDN. The referrer is suppressed, but the IP
   cannot be. The site needs a one-line notice (deployment.md 9a).
3. TMDB can change or remove images at any time; 08 needs a placeholder on error.
4. Posters must not be cached by the service worker (that would be rehosting on the visitor's device in a grey zone);
   the gate cannot check this. 09 should.
5. OFL fonts: the licence text must ship with the fonts (`LICENSES/fonts/`); Reserved Font Names limit renaming a
   modified/subset font (Unverified per family).
6. Explore-all-films invalidates the pool-based 700 MB plan until 07 sizes it. Poster paths alone add about 40 MB
   raw for all 993,147 films with a poster (Estimate).

### Dependencies

- 07: emit `p` only when it matches the pattern (omit otherwise); add `p` to `fields_published`; plan a poster
  blocklist for takedowns; size full-catalogue explore (P2).
- 08: `referrerpolicy="no-referrer"` and `loading="lazy"` on poster `<img>`; placeholder on error; privacy line;
  no service-worker caching of `image.tmdb.org`; OFL texts under `LICENSES/fonts/`. Note: `assemble.sh` copies all of
  `web/` (`cp -RL`, line 22), so `web/test/` would be published; 08 and 10 to agree whether to exclude it.
- 09: acceptance checks for the items the gate cannot see (img attributes, SW cache, credits page).

## Addendum 2 (2026-12-22): N-1, B1 local server, films only

### Objective

Fix 09's N-1 (`web/test/` published) and give a local preview server for B1 (P1S-09; P1S-00 §4 items 1 and 7).
Record the owner's "films only (no TV)" decision in the deployment budget. No deploy, push, commit or install.

### Files inspected

`docs/agents/reports/P1S-09-qa-performance.md` (B1, N-1), `P1S-00-chief-orchestrator.md` §4, `infra/pages/*`,
`config/site.toml`, `docs/architecture/deployment.md` §6 and §12, the file list of `web/` (not edited).

### Files modified

- `infra/pages/assemble.sh`: `web/` is now copied by an include list of browser file types (`html css js svg ico png
  webp jpg jpeg woff2 txt webmanifest json wasm`) minus an exclude list (any `test/`, `tests/`, `__tests__/`,
  `node_modules/`, `coverage/` dir; any dotfile or dot-directory; `*.test.*`, `*.spec.*`, `*.mjs`, `README*`, `*.md`,
  `CHANGELOG*`, `package*.json`, `*.map`). Every skipped file is printed to stderr with its reason. Symlinks are
  followed (`find -L` + `cp -L`), so real contents are copied, as before. `data/` is still copied whole with `cp -RL`.
  Bash 3.2 compatible.
- `infra/pages/check_site.py`: new `non_site_reason()`; any published path that matches the excludes above fails
  with `non-site file (<reason>): <path>`.
- `config/site.toml [deny]`: `dir_names`, `file_globs` (the checker's lists).
- `infra/pages/serve.py` (new): local preview server. `ThreadingHTTPServer`, listen backlog 1,024, HTTP/1.1
  keep-alive, loopback only (refuses `0.0.0.0` or LAN addresses), refuses a dir without `index.html`, no directory
  listings, `Cache-Control: no-cache`. `.gz` -> `application/gzip`, `.bin` -> `application/octet-stream`, no
  `Content-Encoding`.
- `infra/pages/test_check_site.py`: 5 new tests (25 -> 30). `infra/pages/test_serve.py` (new): 6 tests.
- `docs/architecture/deployment.md`: §6 placeholder row and the explore-all paragraph say films only, no TV; new
  §12.4a Local preview; §12.5 new "Non-site files" row.

**Assumption (Unverified).** Pages serves `.json.gz` / `.bin.gz` byte-for-byte without `Content-Encoding`. The server
copies that assumption; §12.6 measures it on the test deploy. If Pages adds `Content-Encoding: gzip`, the browser
inflates the body and 08's reader must detect the missing `1f 8b` magic (already listed for 08 in §12.9).

**Backlog choice.** I first used 128. At 256 parallel connections it failed 1,144 of 2,560 (Measured, but that run
was partly confounded by ephemeral-port exhaustion, see below). 1,024 costs nothing (macOS `kern.ipc.somaxconn` is
4,096, `sysctl kern.ipc.somaxconn`), so I raised it.

### Evidence

Burst test, one-off script in my scratchpad (not kept): one process per server, N client threads, each request a
fresh HTTP/1.1 connection fetching one 2 KB `.json.gz`, repeated R rounds. Each run started only after
`netstat -an -p tcp | grep -c TIME_WAIT` dropped below 300. Measured, loopback, dev Mac, Python 3.14.3:

| Server | Parallel x rounds | Requests | Failures |
|---|---|---|---|
| stock `ThreadingHTTPServer` (= `python3 -m http.server`, backlog 5) | 24 x 50 | 1,200 | 845 |
| `serve.py` (backlog 1,024) | 24 x 50 | 1,200 | 0 |
| stock | 64 x 20 | 1,280 | 1,102 |
| `serve.py` | 64 x 20 | 1,280 | 0 |
| stock | 128 x 10 | 1,280 | 1,166 |
| `serve.py` | 128 x 10 | 1,280 | 0 |
| `serve.py` | 256 x 5 | 1,280 | 0 |
| `serve.py` | 512 x 3 | 1,536 | 0 |

Failures were `ConnectionResetError`, `BrokenPipeError` and `OSError`. This is a stress test, harsher than a browser
(about 6 connections per host on HTTP/1.1), so the stock failure rate here is not 09's browser rate. A caveat on
method: my first runs back to back exhausted the 16,384 ephemeral ports (16,634 sockets in TIME_WAIT) and then both
servers failed; those runs are discarded.

Real tree (Measured): `bash infra/pages/assemble.sh web data/site/2026-12-15-fbdc9429-s5000-dirty <tmp> --noindex`
printed `skip web/test/run.mjs (test or tooling dir)`, `web: 14 files copied, 1 skipped`, 5,136 files. 08's new
`js/engine/net.js` and `search.js` were copied. `check_site.py --mode test` gave one error only:
`build_id missing or dirty` (expected; this local build is dirty). `serve.py` on that tree: `/` text/html,
`/js/app.js` text/javascript, `/data/manifest.json` application/json, `cards.*.json.gz` application/gzip with no
Content-Encoding and body starting `1f8b`, `/test/run.mjs` 404.

### Tests performed

`python3 -m unittest infra/pages/test_check_site.py infra/pages/test_serve.py` -> `Ran 36 tests ... OK` (25 earlier
tests unchanged and passing, 5 new N-1 tests, 6 server tests). `bash -n infra/pages/assemble.sh` clean.
New N-1 tests: junk `web/` (tests, specs, `.mjs`, README, `.md`, dotfiles, `.github/`, map, package.json, `build.sh`,
Makefile) yields only site files, and the checker passes; symlinked file copied as a real file; real `web/` assembles
without `test/` and with no non-site path; checker flags 11 planted non-site paths, including `js/Tests/` (case) and
`.git/config`; site paths such as `js/engine/test_vectors.js`, `js/latest.js`, `LICENSES/fonts/OFL.txt` and data
shards are not flagged. Server tests: backlog value and HTTP/1.1; `.gz` raw with no Content-Encoding; keep-alive over
one connection; 640 requests at 64 parallel with 0 failures; no directory listing and no `..` traversal; refuses
non-loopback bind and an unassembled dir.

Not checked: the workflow draft on a real Ubuntu runner (it calls the same `assemble.sh`; `find -print0` and
`read -d ''` are standard in bash 5); `serve.py` in a real browser against 08's page (09 can re-run B1 with it).

### Completed

1. N-1 fixed in `assemble.sh` and gated in `check_site.py`, with tests.
2. Local preview server for B1, documented in deployment.md §12.4a, with tests.
3. "Films only (no TV)" recorded in deployment.md §6.
4. This addendum.

### Pending

- 09: re-run the B1 browser check with `serve.py` (and with 08's retries) to confirm 0 resets in the browser.
- Pages `Content-Encoding` / MIME behaviour for `.gz`: measured on the test deploy (§12.6).

### Blocked

Nothing new.

### Dependencies

- 08: a new file type in `web/` (for example `.woff` or `.avif`) must be added to the include list in
  `assemble.sh`, or it is skipped (printed to stderr). Site modules must stay `.js`; `.mjs` is treated as tooling.
  Do not name shipped directories `test`/`tests`.
- 09: use `python3 infra/pages/serve.py <_site>` instead of `python3 -m http.server` in acceptance runs.

## Addendum 3 (2026-12-22): 06 M7, keep the UI preview sidecar off the site

Objective: enforce `copy.js`'s promise that pilot Story DNA "will not appear on the public site". The dev-only
sidecar (`web/tools/ui_preview_sidecar.py` writes it; `web/ui/data.js` fetches `ui-preview/sidecar.json` only with
`?preview`) holds pilot Story DNA that failed QC, and its quotes come from the full overview, so they can pass the
600-character cap. Before this change `assemble.sh` copied any `*.json` in `web/`, and `check_site.py` had no rule.

Files inspected: `docs/research/evidence/P1S_UI_WORDING_REVIEW.md` (M7), `docs/decisions/0004-ui-identity-posters-fonts.md`,
`web/tools/ui_preview_sidecar.py` (output path is caller-chosen; writes `"kind": "ui-preview-sidecar"`), `web/ui/data.js`.

### Rule (config/site.toml [deny])

- `dir_names` += `ui-preview`, `tools`: any path with such a directory at any depth fails.
- `file_globs` += `*.py`, `*sidecar*`: any file name containing "sidecar", any type, any depth, **data/ included**.
  This is stricter than "JSON outside data/ named sidecar". 07's export has no such names (Measured: 0 hits below).
- New `json_kinds = ["ui-preview-sidecar"]`: any `.json`/`.json.gz` outside `data/` whose top-level `kind` is listed
  fails, whatever its name or directory. This catches a renamed sidecar. Unparsable files are left to other checks.
- `assemble.sh` skips `*/ui-preview/*`, `*/tools/*`, `*.py` and `*sidecar*` names, with the reason printed.

### Files modified

`infra/pages/assemble.sh`, `infra/pages/check_site.py` (`dev_json_kind`), `infra/pages/test_check_site.py`
(class `PreviewSidecarTest`, 5 tests), `config/site.toml`, `docs/architecture/deployment.md` §12.5 (new row).

### Evidence (Measured)

```
$ python3 -m unittest discover -s infra/pages -p 'test_*.py'
Ran 41 tests in 12.468s
OK                                  # 36 before + 5 new
$ bash infra/pages/assemble.sh web data/site/2026-12-15-8150f71e-s5000 <scratch>/m7_site --noindex
skip web/tools/ui_preview_sidecar.py (dev-only preview or tooling dir)
web: 42 files copied, 3 skipped
assembled ...: 5164 files, 22092 KiB on disk
$ python3 infra/pages/check_site.py <scratch>/m7_site --config config/site.toml --mode test
"ok": true, files 5164, bytes 4,762,628, errors [], warnings []          # exit 0
$ find <site> -iname '*sidecar*' -o -name '*.py' -o -type d \( -name tools -o -name ui-preview \) | wc -l
0
# Negative: same tree plus ui-preview/sidecar.json and a copy renamed to renamed.json ({"kind":"ui-preview-sidecar"})
exit 1: "dev-only JSON (kind 'ui-preview-sidecar'; 06 M7): renamed.json",
        "non-site file (under ui-preview/): ui-preview/sidecar.json",
        "dev-only JSON (kind 'ui-preview-sidecar'; 06 M7): ui-preview/sidecar.json"
```

Tests cover: assembly skips `ui-preview/` (top level and nested, any case), `tools/`, `*.py`, `*sidecar*`; the checker
flags each such path (including `data/sidecar.json` and `.json.gz`); a renamed sidecar is caught by `kind` (plain and
gzip) while other `kind` values, broken JSON and JSON arrays are not; `ui/data.js`, `tooltip.js`, `toolsbar.css`,
`preview.js` are allowed; the real `web/` ships no `tools/`, `ui-preview/`, `*.py` or sidecar file.

Not checked: the negative run used a hand-made sidecar, not the generator's output. `ui_preview_sidecar.py` could not
open the source DB from this worktree (`DB = REPO.parent / "cinematic-universe/..."` resolves under `.claude/worktrees/`,
"unable to open database file"); it is 08's file. The checker does not look inside JS for inline Story DNA; a
sidecar inlined into a `.js` file would not be caught.

### Completed
1. M7 gate in `assemble.sh` and `check_site.py`, rule in `config/site.toml`, 5 tests, deployment.md §12.5 row.
2. Real proof-slice tree re-assembled and checked: ok true.

### Pending
- 06: re-check M7 against this rule and close it, or name a gap.

### Blocked
Nothing.

### Dependencies
- 08: do not name a shipped directory `tools` or `ui-preview`, or a shipped file `*sidecar*`; they are dropped and fail
  the gate. Keep the sidecar `kind` as `ui-preview-sidecar` (the gate keys on it). Optional: make the generator's DB
  path work from a worktree.
