# Deployment: static site on GitHub Pages

Owner: 10 devops-security. Status: **Planned** (design only, P1, 2026-12-22). Nothing is deployed. No `.github/`
workflow exists yet. Proof-slice test deploy: prepared, not run (section 12). 2026-12-22: posters hot-linked
from TMDB, self-hosted OFL fonts, explore-all-films recorded (sections 6, 9, 9a, 12.5). Basis: ADR 0002 (`docs/decisions/0002-static-site-and-p1-scope.md`).
P2A update (2026-12-22, 10): owner decision 1 on repository visibility (section 3b); two-branch publish and rollback
scripts reviewed, fixed and tested (section 8, ADR 0005); synthetic deploy-timing site (section 12.10).
2026-12-23 (owner decision, 10): the `wsrv.nl` poster fallback is **disabled** by default behind a build-time flag and
removed from the CSP (sections 6, 9, 9a, 12.5). This is not licensing approval.

**Gate.** No public deploy of TMDB-derived data until (1) the owner accepts `docs/architecture/licensing.md`, (2) the owner has read the
TMDB API terms and answered the questions there, and (3) the owner approves the first deploy. Until then the site is
built and served locally only.

Claim labels as in `AGENTS.md`. I had no web access for this document. GitHub facts marked Sourced come from the
GitHub docs page "GitHub Pages limits" (https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits),
as supplied by 00 on 2026-12-22. Everything else about GitHub behaviour is Unverified and must be checked before use.
Section 12 adds GitHub docs pages that 10 fetched on 2026-12-22 (listed there).

## 1. Constraints

| Constraint | Value | Label |
|---|---|---|
| Published site size | ≤ 1 GB | Sourced (GitHub Pages limits) |
| Bandwidth | soft limit 100 GB / month | Sourced |
| Deployment time | times out after 10 minutes | Sourced |
| Builds | soft limit 10 / hour, not applied to custom Actions workflows | Sourced |
| Source repository | recommended ≤ 1 GB | Sourced |
| Use | not intended for commercial sites or e-commerce | Sourced |
| Custom response headers (`Cache-Control`, CSP, `_headers` files) | not configurable | Unverified. Upstream `cinematic-universe/site/_headers` states "GitHub Pages ignores this file" (Sourced, that repo's comment, not GitHub docs) |
| Default `Cache-Control` on Pages | believed `max-age=600` | Unverified; measure with `curl -sI` after the first private test deploy |
| Gzip/brotli for text files | believed automatic for text types | Unverified; measure |
| Per-file size limit on Pages | not stated in the facts supplied | Unverified. Git hosting warns at 50 MB and blocks at 100 MB per file (Unverified, from memory) |
| Runtime secrets | none; the site is static | By design (ADR 0002) |

Consequence for the browser model: the Qwen3-Embedding-0.6B int8 ONNX export is ~1.1 GB (Sourced, Qdrant repo card,
cited in ADR 0002). It cannot be hosted on Pages (over 1 GB alone) and one download per visitor would use the whole
100 GB month in about 90 visits. If dense free-text search ships, the model must be smaller or loaded from a third-party
CDN as an opt-in (that is an external dependency; ADR 0002 forbids it being mandatory). 03 and 08 decide; this file
only states the budget.

## 2. Repository layout

```
web/                      site source (HTML, CSS, JS), in git (owner: 08)
web/static/               fonts, icons, licence/credits page source
data/site/<build_id>/     offline factory export (shards + manifest), gitignored (owner: 07)
_site/                    assembled publish tree, gitignored, never committed
infra/pages/              build/verify scripts for the deploy (owner: 10), Planned
config/site.toml          non-secret build settings (base URL, budget limits), Planned
```

Assembled publish tree (`_site/`):

```
index.html, 404.html, credits.html, robots.txt
assets/<content-hash>.js|.css
data/manifest.json                 small, never cached long, points at the current build
data/<build_id>/...                immutable shards; a new build gets a new directory
LICENSES/                          third-party licence texts (Apache-2.0 for any shipped model, CC BY-SA if used)
```

`/data/` (root only, since 2026-12-22; the unanchored `data/` also hid `docs/data/`), `/web/data/`, `build/`,
`dist/` and `_site/` are gitignored.

## 3. Getting offline data into the deploy

The factory runs on the owner's Mac (ADR 0002). Shards must reach the Pages artifact without being committed to the
code history. Options:

| Option | How | Limits and facts | Licence/exposure | Verdict |
|---|---|---|---|---|
| A. Release asset on the same repo | Owner packs `data/site/<build_id>/` into `site-data-<build_id>.tar.zst`, uploads it to a GitHub Release tagged `data-<build_id>`. Workflow downloads it with `GITHUB_TOKEN`, checks SHA-256, assembles `_site/`. | Per-asset limit believed 2 GiB; release assets do not count toward repo size (both Unverified). No LFS needed. `gh` CLI is not installed (Measured: `which gh` → not found); upload via web UI or install `gh` with owner approval. | On a public repo the tarball is a public bulk dataset download. | **Ruled out**: bulk/raw datasets are No (`licensing.md` sections 2 and 3, owner precedent §2.A). |
| B. Separate private data repo | Tarball (or orphan-branch shards) in a private repo. Workflow fetches with a fine-grained read-only token stored as an Actions secret. | Needs one build-time secret. Private repo size guidance same 1 GB (Sourced for source repos). | Bulk file not public; only the site's own requests expose data. | **Recommended default**, pending owner choice. |
| C. Git LFS | Shards tracked by LFS in the code repo. | `git-lfs` not installed (Measured, P0). Free storage/bandwidth quotas believed small (about 1 GB each; Unverified) and LFS downloads in Actions consume that quota (Unverified). | Data becomes part of public repo history. | **Not recommended.** |
| D. Orphan deploy branch (upstream pattern) | Upstream `cinematic-universe` keeps code on `main` and force-replaces a parentless `deploy` branch with code + data each release, plus `deploy-previous` for rollback (Sourced, upstream `README.md` "Deployment"). For Pages this would be "deploy from branch". | Replaced commits become unreachable, but whether GitHub's stored size shrinks is Unverified. Data sits in a public git branch. | Same bulk exposure as A, plus clone-able. | **Not recommended** (same reason as A). ADR 0005 (Proposed) adopts the branch model; section 3b limits it: no real-data `deploy` branch on a public repo before the licensing assessment is approved. |
| E. Self-hosted runner on the owner's Mac | Workflow reads `data/site/` directly. | GitHub advises against self-hosted runners on public repos (Unverified, from memory): fork PRs could run code on the owner's machine. | Mac holds the private TMDB snapshot. | **Rejected** (security). |

Default: B. The owner confirms B, or names another option that publishes no bulk dataset. Workflow shape:

1. Trigger: `workflow_dispatch` only, with input `data_tag`. No deploy on push, so nothing goes public by accident.
2. Job `build` (`ubuntu-latest`, permissions `contents: read`): checkout code; fetch the data tarball for `data_tag`;
   verify SHA-256 against `web/data-release.json` (a small committed pointer: build id, tarball name, hash, size);
   assemble `_site/`; run the checks in section 5; upload with `actions/upload-pages-artifact`.
3. Job `deploy` (environment `github-pages`, permissions `pages: write`, `id-token: write`): `actions/deploy-pages`.
   Action names and permissions are the standard Pages Actions flow as I recall it: Unverified, check current docs
   before writing the workflow. Pin actions by commit SHA, not tag.
4. Concurrency group `pages`, `cancel-in-progress: false`.

The 10-minute deploy timeout (Sourced) applies to the deploy step. Time to upload a ~1 GB artifact is Unverified;
keep the site well under the cap (section 6) and measure on the first test deploy.

### 3b. Repository visibility (owner decision 1, 2026-12-22)

Recorded from the owner's decision (`docs/agents/reports/P2A-00-chief-orchestrator.md`, decision 1). It narrows the
options above and ADR 0005.

| Rule | Consequence |
|---|---|
| `main` of the public repo `story-forensics` holds source, scripts, tests and docs only | No data under git anywhere in this repo (`/data/` is gitignored; `check_site.py` and `publish_branch.sh` refuse data dumps) |
| No TMDB-derived bulk data in the public repo | A `deploy` branch with real data must **not** be pushed to this repo. On a public repo every pushed object is clone-able, so a `deploy` branch is a bulk copy of the published records, beyond what the site serves |
| Source TMDB data stays local and read-only | Unchanged (`AGENTS.md`) |
| A private working-data repo is allowed | Only as storage. Its visibility is **not** permission to redistribute TMDB data |
| Pages output is public even from a private repo | Sourced, GitHub docs (section 12.1). Any Pages deploy of real data is a public deploy in licence terms |
| No public full-data deployment until the TMDB licensing and redistribution assessment is done and approved | `licensing.md` section 8. Until then: real data is built and served locally only (`infra/pages/serve.py`) |
| The public deploy-time test runs in a **new public test repo** the owner creates, with synthetic data only | `infra/pages/synth_site.py` (section 12.10). Nothing derived from TMDB goes there |

What may go where, until the assessment is approved:

| Content | Local | This public repo | Private data repo | Public test repo / any Pages site |
|---|---|---|---|---|
| Source TMDB snapshot | read-only, `../cinematic-universe` | No | No | No |
| Real export `data/site/<build_id>/` | Yes (gitignored) | No | Allowed (storage only) | No |
| `deploy` branch with real data | Yes (local refs, built by `publish_branch.sh`) | **No** | Allowed (storage only; if Pages is on, it is public) | No |
| Synthetic site (`synth_site.py` output) | Yes | Not needed | Not needed | Yes, after the owner confirms the push |
| Code, scripts, docs | Yes | Yes (`main`) | - | Not needed |

## 4. Versioned data manifest

Written by the factory (07 owns the schema; this is the deploy contract 10 needs). `data/manifest.json`:

```json
{
  "schema_version": 1,
  "build_id": "2026-12-15-<short hash>",
  "snapshot_date": "2026-12-15",
  "code_commit": "<git sha>",
  "created_utc": "...",
  "models": {"embedder": {"id": "...", "revision": "<hf commit>"}, "llm": {"id": "qwen2.5:7b", "digest": "845dbda0ea48"}},
  "licence_review": {"doc": "docs/architecture/licensing.md", "accepted_by_owner": "<date or null>"},
  "fields_published": ["tmdb_id", "title", "..."],
  "files": [{"path": "<build_id>/neighbours/000.bin", "bytes": 0, "sha256": "..."}],
  "totals": {"files": 0, "bytes": 0}
}
```

Rules: shard paths include `build_id`, so a shard URL never changes content. The page fetches `manifest.json` with
`cache: "no-cache"`. `fields_published` must match the licensing table; the build fails on any field not marked
publishable there. `licence_review.accepted_by_owner` must be non-null for a public deploy.

## 5. Build checks (fail the build)

- Total `_site/` bytes ≤ budget ceiling (section 6) and ≤ 1 GB hard.
- No single file over 25 MB (our own ceiling; Pages per-file limit Unverified).
- Every file in the manifest exists with matching size and SHA-256; no unlisted files under `data/`.
- Denylist: no `*.sqlite`, `*.parquet`, `*.npy`, `.env*`, `*.pem`; no field named like `imdb_*`; no image files
  under `data/`; no raw source dumps.
- `fields_published` ⊆ fields marked publishable in `licensing.md` (copied into `config/site.toml`).
- `credits.html` present with TMDB attribution text and, if any Wikipedia-derived data ships, CC BY-SA notices.

## 6. Asset-size and bandwidth budget (template)

Sizes to be filled from measurements by 02 (corpus/shards) and 03 (indexes, model). Blank = not yet measured. Do not
fill with estimates without labelling them.

| Asset | Owner | Size (MB) | Label | Loaded on first visit? |
|---|---|---|---|---|
| HTML/CSS/JS bundle | 08 | | | yes |
| Title/search index (lexical) | 03 | | | yes / lazy |
| Film metadata shards (fields per licensing.md) | 02/07 | | | lazy per film |
| Precomputed neighbour lists | 03 | | | lazy per film |
| Story DNA shards | 04/07 | | | lazy per comparison |
| Evidence / comparison shards | 06/07 | | | lazy |
| Browser embedding model (if any) | 03/08 | | | opt-in only |
| Credits, licences (incl. OFL texts for self-hosted fonts) | 10 | | | no |
| Self-hosted OFL fonts | 08 | | | yes (keep small; subset) |
| Poster images | TMDB CDN | 0 on Pages | By design: hot-linked from `image.tmdb.org`. The `wsrv.nl` fallback is disabled (owner 2026-12-23; section 9a) | lazy, per visible card |
| Full-catalogue explore (all 1,287,230 films, lazy-loaded; **films only, no TV**; owner decisions 2026-12-22) | 07 (P2) | to be sized by 07 (P2) | | lazy |
| **Total published** | | | | |

**Posters and the budget.** Poster bytes come from TMDB's CDN, not from Pages, so they count against neither the
1 GB site limit nor the 100 GB/month Pages bandwidth. Only the `p` strings ship: real values are 29-32 bytes each
(Measured, P1S-10 addendum), about 40 bytes per record with the JSON key, so roughly 0.2 MB raw for 5,000 films and
about 40 MB raw for the 993,147 films that have a poster (Estimate, before compression). The visitor still downloads
the images: a page of 20 thumbnails at `w185` is perhaps 0.2-0.4 MB (Estimate, not measured). That counts toward the
visitor's data use, not ours, but 08 should load posters lazily (`loading="lazy"`) and use small sizes.

**"Explore all films" changes this budget.** The owner decided on 2026-12-22 that the final product lets visitors
explore every film in the snapshot, lazy-loaded, not only the 279,624-film pool. It is **films only**: the 239,025
TV shows are not published (owner, 2026-12-22), so no TV row belongs in this budget. The 700 MB ceiling and the per-film
shard plan above were sized for the pool. Metadata, cards and title search for ~1.29 M films may not fit beside the
pool's neighbour lists and Story DNA. 07 sizes it in P2 (placeholder row above); 10 then re-checks the ceilings. If
it does not fit, options are fewer fields for non-pool films, or a second Pages site, decided by the owner.

Ceilings (Estimate, chosen by 10 to leave headroom; owner may change):

| Budget | Ceiling | Basis |
|---|---|---|
| Total published site | ≤ 700 MB | 70 % of the 1 GB limit (Sourced); headroom for growth and the manifest/credits files. Each deploy replaces the whole site, so old builds do not accumulate |
| First-visit transfer | ≤ 5 MB | 100 GB / 5 MB ≈ 20,000 first visits / month |
| Typical session (search + 3 comparisons) | ≤ 15 MB | ≈ 6,600 sessions / month |
| Opt-in model download | not on Pages | see section 1 |

Monthly bandwidth check: `visits × MB per visit ≤ 100,000 MB`. With the default `max-age` believed to be 10 minutes
(Unverified), repeat visits refetch unless a service worker caches immutable `build_id` shards. 08 should ship a
service worker for `data/<build_id>/` (upstream `cinematic-universe/site/sw.js` is a reference, Sourced as existing).

## 7. Cache strategy on Pages

Headers cannot be set (Unverified, see section 1), so caching is done in URLs and the client:

- Content-hashed asset names (`assets/app.<hash>.js`); `build_id` in every data path.
- `manifest.json` and `index.html` are the only unversioned entry points; fetch the manifest with `no-cache`.
- Service worker: cache-first for `data/<build_id>/*` and hashed assets; network-first for the manifest; delete caches
  of other build ids on activate.
- Binary shards precompressed by the factory and decoded in the browser (`DecompressionStream`), because Pages will
  not set `Content-Encoding` for `.gz` files (Unverified; measure). Text JSON relies on Pages' own compression
  (Unverified; measure).

## 8. Rollback

### 8.1 Two-branch model (ADR 0005 + proposed amendment; scripts tested locally, nothing pushed by 10)

Scripts (owner 10): `infra/pages/publish_branch.sh`, `infra/pages/rollback_branch.sh`, `infra/pages/squash_branch.sh`,
`infra/pages/stones.py` (upload stones), `infra/pages/touch_shards.py` (test/measurement helper); tests
`infra/pages/test_publish_branch.sh` (89 checks, including a bare-remote push round trip). The scripts only move
local refs and print the exact push commands ("push:" lines, in order); the owner or 00 runs them. Which remote may
receive real data is decided by section 3b: today only a synthetic site may be pushed anywhere.

**Why releases are incremental (P2A finding, Measured).** `git push` (pack-objects with `--revs --thin`, sparse
walk on by default) leaves out only blobs that a *parent* of the pushed commit holds *at the same path*. A
parentless release commit therefore re-sends the whole site even when nothing changed, and uploads through this
network's proxy die at ~58 s. Measured locally (`git pack-objects --revs --thin --stdout | wc -c` for new ^old; sites
from section 12.10; 5 % = `touch_shards.py --fraction 0.05 --seed 7`, which re-encodes shards with the same content
so they get new bytes and names):

| Site | (i) first publish | (ii) unchanged re-publish, parentless / incremental | (iii) 5 % of shards changed, parentless / incremental |
|---|---|---|---|
| (a) 50K mirror, 343 files, 15.9 MB | 15,659,452 B | 15,659,453 B / **223 B** | 15,765,656 B / **826,973 B** (14 of 289 shards; 25 files changed) |
| (b) E1 projection, 7,297 files, 375.9 MB | 374,714,791 B | 374,714,791 B / **223 B** | 377,366,473 B / **20,405,455 B** (362 of 7,243 shards; 494 files changed) |

A change costs its changed shards plus the kind indexes and the audit file (1.0 MB at E1 scale, rewritten every
release). Local publish of (b): 18 s.

**Release commits.** `publish_branch.sh` (default) commits the site tree with parent = the current `deploy` tip.
All gates are unchanged: private snapshot, `check_site.py`, blobs written with `--no-filters`, tree verified by path
and blob id, one ref transaction with old-value checks for `deploy` and `deploy-previous`. `--parentless` keeps the
old behaviour (measurement only). A normal release is a fast-forward of both refs, so no force push is needed (a
plain `git push` of an incremental release is accepted; tested). The printed commands keep `--force-with-lease`
as a compare-and-swap: if the remote moved, the push is rejected.

**Upload stones (big releases).** If a release adds more than `--chunk-mb` (default 60, i.e. 60 x 10^6 bytes of new
blobs), `stones.py` puts stone commits between the old tip and the release: each stone is its parent's tree with
the next chunk of new files written over it at their real paths. Stones are pushed one by one to the temporary
branch `<branch>-upload` (not a Pages source), then the release (carrying the last chunk), then the temporary
branch is deleted. Each push adds <= one chunk. Measured for (b) on top of 736676e: 7 pushes of 56.9, 58.5, 60.0,
59.9, 60.0, 60.1 and 19.0 MB (pack bytes). At the 28-36 s per 80 MB seen through the proxy (P2A-00), a 60 MB push
should take ~21-27 s (Estimate); use `--chunk-mb 30` if pushes still die. Stones are ordinary commits on the remote
(a mix of two site trees); they hold only data that the release itself publishes.

| Step | Command (local) | Push commands it prints (in order) |
|---|---|---|
| First release | `bash infra/pages/publish_branch.sh _site config/site.toml test` | [stones to `deploy-upload`], `git push --atomic --force-with-lease=refs/heads/deploy: origin refs/heads/deploy`, [delete `deploy-upload`] |
| Later release | same | [stones], `git push --atomic --force-with-lease=refs/heads/deploy:<old deploy> --force-with-lease=refs/heads/deploy-previous:<old deploy-previous or empty> origin refs/heads/deploy refs/heads/deploy-previous`, [delete] |
| Rollback | `bash infra/pages/rollback_branch.sh` | `git push --atomic --force-with-lease=refs/heads/deploy:<withdrawn tip> --force-with-lease=refs/heads/deploy-previous:<restored release> origin refs/heads/deploy refs/heads/deploy-previous` |
| Squash | `bash infra/pages/squash_branch.sh [--no-previous]` | stones and P' to `deploy-upload`, then the same two-ref leased push (a checked force push), then delete `deploy-upload` |

Stone push lines look like `git push --force-with-lease=refs/heads/deploy-upload:<previous stone or empty> origin
<stone>:refs/heads/deploy-upload`; the delete is `git push --force-with-lease=refs/heads/deploy-upload:<last> origin
:refs/heads/deploy-upload`. If a stone push fails, re-run the same line; if it reports a stale lease, the earlier
attempt landed: check `git ls-remote origin refs/heads/deploy-upload` and continue with the next line.

**Rollback (changed in P2A).** `rollback_branch.sh` no longer swaps refs. It makes a commit R with the tree of
`deploy-previous` and parents (current tip, `deploy-previous`), then moves `deploy` <- R and `deploy-previous` <- the
withdrawn tip in one transaction with old-value checks. Both refs move forward (no force); both parents are edges,
so the push carries one commit and no blob (< 4 KB, tested). Running it again restores the withdrawn tree the same
way. It refuses with no `deploy-previous`, when both hold the same tree, when the target lacks `index.html` or
`data/manifest.json`, or when the target is an upload stone. After a rollback, return to the withdrawn release with
`rollback_branch.sh` again (tiny push), not by re-publishing it: a re-publish has only R as parent and would re-send
the blobs that differ from the restored tree.

**Squash (keeps the repo near one or two sites).** Incremental history keeps every old shard. Check the reachable
blob bytes with
`git rev-list --objects deploy | cut -d' ' -f1 | git cat-file --batch-check='%(objecttype) %(objectsize)' | awk '$1=="blob"{s+=$2} END{print s}'`
and run `squash_branch.sh` when it passes about 1.5 times the current site's bytes, or 700 MB, whichever comes
first (GitHub's repo-size guidance is 1 GB, ADR 0005). It rewrites the branch to [stones] -> P' (tree of
`deploy-previous`) -> [stones] -> D' (tree of `deploy`), checks both tree ids, and moves both refs in one
transaction; rollback still works. `--no-previous` keeps only D' (one site; nothing to roll back to until the next
release): use it after a full rebuild, when the two trees share little. **Push cost: a full upload** of every blob
of the kept trees (≈ 376 MB for one E1-scale site, more with P'), in <= 60 MB stone pushes, then a tiny leased
force push. Old objects stay in GitHub's storage until GitHub garbage-collects them (Unverified when). Run it rarely:
after a full data rebuild, or when the size check above trips.

- An empty lease value (`deploy:`) means "the ref must not exist on the remote" (git-push documentation, cited from
  memory, so Unverified as a citation; the behaviour is Measured by the test against a local bare remote).
- `--atomic` makes both refs move together or not at all. Tested against a local bare repo; GitHub's support for
  atomic pushes is Unverified here (no push was made by 10).
- Pages "deploy from a branch" builds only the configured branch, so pushes to `<branch>-upload` should start no
  Pages build (Unverified; check the Actions tab during the first stone push).
- Only two releases are referenced by name. Older releases stay reachable through history until a squash; after a
  squash, a release older than `deploy-previous` can be restored only by re-publishing its build from the local
  `data/site/<build_id>/`, so keep the last three local builds.

### 8.2 Workflow model (option B, private data repo)

- Each deploy is a full artifact; rollback = rerun the workflow with the previous commit and previous `data_tag`.
- Keep the last two data tarballs (release assets or data-repo tags). Never delete the live one.
- `web/data-release.json` in git records which data build each code commit expects, so a code revert brings its
  matching data pointer.
- Emergency takedown (e.g. a licence complaint): unpublish the Pages site in repo settings (Unverified UI path), then
  investigate. Document the date and reason in `PROJECT_STATUS.md`.

## 9. Security on static hosting

- No runtime secrets. Build-time: `GITHUB_TOKEN` with least privilege per job; option B adds one fine-grained,
  read-only token scoped to the data repo, stored as an Actions secret, rotated yearly. Never echo it.
- No third-party scripts, analytics, fonts or trackers without an owner decision. Fonts are self-hosted (SIL OFL,
  owner decision 2026-12-22; licence texts shipped, licensing.md section 3a). Posters are hot-linked from
  `image.tmdb.org` (owner decision 2026-12-22); never rehosted on our site. We run no proxy of our own. The
  `wsrv.nl` image-cache fallback is **disabled** (owner decision 2026-12-23): no request goes to `wsrv.nl`; see
  section 9a for the activation path.
- CSP via `<meta http-equiv="Content-Security-Policy">` because headers cannot be set (Unverified): `default-src
  'self'`; `connect-src 'self'` (plus a model CDN only if the owner approves opt-in dense search); `img-src 'self'
  https://image.tmdb.org` (posters 2026-12-22; `data:` tolerated by the checker, not used by the site).
  `https://image.tmdb.org` is the only third-party origin allowed in any directive, and only in `img-src`; no `*`,
  `https:`, `http:` or wildcard hosts, no subdomains or look-alikes. `check_site.py` enforces this on every root
  `.html` page (`config/site.toml [csp]`). With `[features] poster_proxy = false` (default) it also fails if any CSP
  directive names a known image-proxy host (`wsrv.nl`, `weserv.nl` and others in `[poster_proxy].proxy_hosts`, any
  subdomain, any port), and if any shipped `.js`/`.html`/`.json` outside `data/` assigns `POSTER_PROXY_ENABLED`
  anything but the literal `false` (`=`, `||=`, `:`, quoted keys; whole-line comments ignored; fails closed). The
  flag lives in `web/js/poster-proxy.js` (08).
- User-entered synopses stay in the browser; nothing is sent anywhere. State this on the site.
- Repo: branch protection on `main`; workflows pinned by SHA; Dependabot for actions (Planned); fork PRs cannot reach
  deploy (dispatch-only trigger).
- `robots.txt`: owner decision whether to allow indexing of per-film pages.

### 9a. Privacy: poster hot-linking

Every poster request goes from the visitor's browser to TMDB's image CDN. That request carries the visitor's IP
address, User-Agent and, unless suppressed, a `Referer` naming our page (and with it the film being viewed). TMDB and
its CDN provider can log these. We cannot stop the IP being sent; that is how hot-linking works.

- Send no referrer: `<meta name="referrer" content="no-referrer">` in every page (08's `web/index.html` has it,
  Measured 2026-12-22) and `referrerpolicy="no-referrer"` on each poster `<img>` as a second layer.
  `check_site.py` warns if the meta tag is missing.
- One-line notice on the site (footer or credits), suggested text: "Poster images load directly from TMDB's servers,
  which receive your IP address. Text you type stays in your browser." 08 places it. GitHub (the host) also sees
  every visitor's IP, as for any website; the opt-in dense search from HF Hub, if shipped, needs its own line.
- Load posters lazily and only for visible cards, so a visit sends as few requests as needed.
- Optional, 08 decides: a "hide posters" toggle stored in `localStorage`, which then makes no TMDB requests at all.

**Fallback image cache: disabled (owner decision 2026-12-23).** An earlier decision the same day added `wsrv.nl` as
a fallback after a failed TMDB load. The owner has since disabled it: the code is isolated in `web/js/poster-proxy.js`
behind `POSTER_PROXY_ENABLED = false`, and `wsrv.nl` is not in the CSP, so the browser would block a request even if
the code tried. Disabling is not a licensing verdict; the question stays open (licensing.md section 8.3 item 9).

With the fallback off, the only third party that receives anything when a poster loads is TMDB's image CDN:

| Recipient | When | What it receives |
|---|---|---|
| TMDB's image CDN | every poster load | the visitor's IP address, User-Agent and the poster URLs requested |

No referrer, typed text, search queries, cookies of ours or identifiers are sent. The poster URL is not "only an image
URL" in privacy terms: with the IP it shows which films a visitor looked at. On networks that block `image.tmdb.org`
(for example Zscaler here) posters do not load and the title card is shown.

Activation path (all five, in this order; none is implied by another):
1. Licensing answer: licensing.md section 8.3 item 9 resolved (TMDB terms on third-party caching/proxying of images).
2. Explicit written owner approval after that answer, recorded in an ADR amendment with its date.
3. Config flag: `config/site.toml [features] poster_proxy = true` and `poster_proxy_owner_approved = "<date>"`
   (`check_site.py --mode public` fails without the date).
4. CSP: add `https://wsrv.nl` to `img-src` in `web/index.html` (the checker then allows exactly that origin, only in
   `img-src`; look-alikes still fail).
5. Source: 08 sets `POSTER_PROXY_ENABLED = true` in `web/js/poster-proxy.js` and restores the privacy notice naming
   `wsrv.nl` as a second recipient (IP, User-Agent, poster URLs as a query parameter); 06 reviews the text.
## 10. Downloads behind Zscaler (offline factory)

- Zscaler intercepts TLS on the owner's network (Measured P0). Use `REQUESTS_CA_BUNDLE` and `SSL_CERT_FILE` =
  `~/.config/certs/ca-with-zscaler.pem`; for git, `http.sslCAInfo` with the same file. Never disable verification.
- Hugging Face: approved downloads only (Qwen3-Embedding-0.6B, Qwen3-Reranker-0.6B, ADR 0002). Pin by revision;
  record revision in the manifest; then `HF_HUB_OFFLINE=1`.
- Zscaler category blocks are real (the TMDB terms page is blocked as "Entertainment", per 00). Whether huggingface.co,
  its CDN, `github.io` or release-asset hosts are blocked is Unverified; test each once before relying on it.
- The CI runner is outside Zscaler; only uploads from the Mac pass through it.

## 11. Open items

1. Owner: confirm data transport (section 3b: no real `deploy` branch in this public repo; A ruled out by
   licensing.md); answer `licensing.md` section 8; approve the synthetic deploy-timing test (section 12.10).
2. 02/03: fill section 6 with measured sizes.
3. 10: after the first test deploy, measure headers, compression and deploy time, and replace Unverified rows.
4. 07: confirm manifest schema; 08: confirm service worker and CSP.

## 12. Proof-slice test deploy (prepared, not run)

Status: **Prepared** 2026-12-22. Nothing was deployed, pushed or created. Every step below needs the owner's explicit
approval. Files: `infra/pages/proof-slice.yml.draft` (workflow, inactive), `infra/pages/assemble.sh`,
`infra/pages/check_site.py` + `test_check_site.py`, `infra/pages/measure.sh`, `config/site.toml`.

### 12.1 Facts that shape the plan

Fetched by 10 on 2026-12-22 from docs.github.com through the Zscaler CA (`curl --cacert`).

| Fact | Label |
|---|---|
| Pages works on public repos with GitHub Free; on private repos only with Pro, Team, Enterprise Cloud or Enterprise Server | Sourced, "What is GitHub Pages?" (docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages) |
| "GitHub Pages sites are publicly available on the internet, even if the repository for the site is private" | Sourced, "Creating a GitHub Pages site" (warning box) |
| Private publishing (access-controlled site) needs an organisation on Enterprise Cloud | Sourced, "Changing the visibility of your GitHub Pages site" (enterprise-cloud docs) |
| Custom workflow = `configure-pages`, `upload-pages-artifact`, `deploy-pages`; deploy job needs `pages: write` and `id-token: write`; default environment `github-pages` | Sourced, "Using custom workflows with GitHub Pages" |
| Unpublish removes the current deployment; it does not delete the site; admin or maintainer only | Sourced, "Unpublishing a GitHub Pages site" |
| A site is deleted by deleting the repo or by changing the source | Sourced, "Deleting a GitHub Pages site" |
| 1 GB site, 10-minute deploy timeout, 100 GB/month soft bandwidth, 10 builds/hour soft, HTTP 429 on rate limit | Sourced, "GitHub Pages limits" (re-fetched) |
| Latest action tags: checkout v7.0.1, configure-pages v6.0.0, upload-pages-artifact v5.0.1, deploy-pages v5.0.1, upload-artifact v7.0.2 (SHAs pinned in the draft). The docs examples show older majors, so inputs may differ | Measured: `git ls-remote https://github.com/actions/<name>.git refs/tags/<tag>` |
| Crawlers read `robots.txt` only at the host root. A project site lives at `<user>.github.io/<repo>/`, so our `robots.txt` is not read; the `<meta name="robots" content="noindex">` tag is the real control | Unverified (from memory of RFC 9309) |
| `gh` is preinstalled on GitHub-hosted Ubuntu runners | Unverified (from memory); the draft depends on it |
| `workflow_dispatch` appears in the Actions UI only when the workflow is on the default branch | Unverified (from memory) |
| The owner's GitHub plan (Free or Pro) | Unverified; owner question 1 |
| Pages `Content-Encoding`, `Cache-Control`, MIME type for `.gz`/`.bin.gz`, time to deploy ~5,000 files | Unverified; this deploy measures them |

**Consequence.** A "private test deploy" means a private repo and an unlisted, noindex URL. The site itself is
public: anyone with the URL can fetch every published shard. In licence terms it is a public deploy of the
proof-slice data, so the gate at the top of this file applies to whatever data it carries (12.2).

### 12.2 What the deploy carries (owner picks one)

| Payload | What it measures | Licence exposure |
|---|---|---|
| **P-a** real proof-slice export (~5,000 films: title, year, language, genres, overview ≤ 600 chars, k=50 neighbours, BM25 shards) | Everything, including real compressed bytes | TMDB-derived per-film data, as cinematic-universe already publishes (`DATA_NOTICE.md`). Needs the owner to accept `licensing.md` for these fields (at least Q1) |
| **P-b** as P-a without overview text `x` | Everything except real `films` shard sizes | Lower. BM25 shards still hold overview terms (a bag of words) |
| **P-c** synthetic export of the same shape (fake ids and titles) | Headers, MIME types, compression behaviour, deploy time, file count. Not real compression ratios | None |

Recommendation (10): P-a if the owner accepts the precedent for these fields; otherwise P-c. Tear down within 7 days.

### 12.3 Repository

| Option | Setup | Notes |
|---|---|---|
| **R1 (default)** one new private repo, e.g. `story-forensics-pages-test` | Needs GitHub Pro (personal account) or Team (Sourced, 12.1). Data tarball as a release asset on the same private repo; the job token reads it | Release assets of a private repo are not public (Unverified that this holds for every asset URL). Before the repo is ever made public, delete every data release and tag, or the tarball becomes a public bulk download (`licensing.md` §2.5). For production keep option B (separate data repo, section 3) |
| R2 GitHub Free | Code repo must be public; data tarball in a separate private repo; fine-grained read-only token as secret `DATA_REPO_TOKEN` (contents: read on that repo only) | Publishes the code, docs and reports. Owner must decide that separately |

### 12.4 Steps (owner runs them, after approval)

Preconditions: 07's build passed S9 validation into `data/site/<build_id>/`; 08's `web/` page has the noindex meta
tag; 09's local acceptance tests pass.

1. Local gate (no network):
   `bash infra/pages/assemble.sh web data/site/<build_id> _site --noindex`
   `python3 infra/pages/check_site.py _site --config config/site.toml --mode test` (must print `"ok": true`).
2. Tarball (from `data/site/`, no macOS metadata):
   `COPYFILE_DISABLE=1 tar --no-mac-metadata --no-xattrs -czf ../site-data-<build_id>.tar.gz <build_id>`, then
   `shasum -a 256 ../site-data-<build_id>.tar.gz`. Record the hash.
3. Create the repo in the web UI (`gh` is not installed locally): private, empty. Settings -> Pages -> Source:
   "GitHub Actions". Settings -> Actions -> General: workflow permissions read-only. Settings -> Environments ->
   `github-pages`: allow only the default branch.
4. Activate the workflow on a local branch: `mkdir -p .github/workflows && cp infra/pages/proof-slice.yml.draft
   .github/workflows/proof-slice.yml`, commit.
5. Push: `git remote add pages-test https://github.com/<owner>/<repo>.git` and
   `git push pages-test p1-proof-slice:main` (git uses `http.sslCAInfo` = the Zscaler bundle, section 10).
6. Release: web UI -> Releases -> new release, tag `data-<build_id>`, attach the tarball, mark as pre-release.
7. Run: Actions -> proof-slice -> Run workflow with `build_id`, `data_tag`, `data_sha256` (blank `data_repo` for
   R1). Jobs: `build` (fetch, verify sha256, assemble, check, upload) -> `deploy` -> `measure`.
8. Record the run URL, job durations and the `measure-<build_id>` artifact. 10 updates section 1 and the budget.

### 12.4a Local preview (before any deploy)

Do not use `python3 -m http.server` for the page. It listens with a backlog of 5 and speaks HTTP/1.0, and 09 saw
`ERR_CONNECTION_RESET` on parallel term-shard fetches (P1S-09, bug B1). Use the stdlib preview server instead, on an
assembled tree, never on `web/` directly:

```
bash infra/pages/assemble.sh web data/site/<build_id> /tmp/sf_site --noindex
python3 infra/pages/check_site.py /tmp/sf_site --config config/site.toml --mode test
python3 infra/pages/serve.py /tmp/sf_site          # http://127.0.0.1:8000/  (--port N, --quiet)
```

`serve.py`: `ThreadingHTTPServer`, listen backlog 1,024, HTTP/1.1 keep-alive, loopback only (refuses other bind
addresses, because the tree holds TMDB-derived data), no directory listings. It serves files byte-for-byte: `.gz` as
`application/gzip` and `.bin` as `application/octet-stream`, both **without** `Content-Encoding`, so the page's own
`DecompressionStream` does the inflating. This is what we assume Pages does for `.gz` files (Unverified; 12.6 measures
it). It sends `Cache-Control: no-cache` (Pages: max-age 600, Unverified) and does not compress, so its byte counts and
caching are not Pages' and must not be reported as Pages measurements.

Burst test (Measured, loopback on the dev Mac, Python 3.14.3; N parallel fresh connections each fetching one 2 KB
`.json.gz`, repeated, after TIME_WAIT drained; one-off script, method and table in the P1S-10 addendum 2; the kept
regression test is `infra/pages/test_serve.py` `test_parallel_burst_has_no_failures`, 640 requests at 64 parallel). In short: the stock
server (backlog 5) failed most requests at 24 and 64 parallel; `serve.py` failed none. Real browsers open about 6
connections per host over HTTP/1.1, so this is a stress test, not a browser measurement. 08 adds client retries
separately; whether Pages over HTTP/2 shows resets at all is Unverified.

### 12.5 Pre-deploy checks (`infra/pages/check_site.py`, run in step 1 and again in CI)

| Check | Rule |
|---|---|
| Audit file | `sha256(audit file)` equals `manifest.audit.sha256`; every file under `data/` (except `manifest.json` and the audit file) is listed with equal bytes and sha256; nothing listed is missing; totals match; hashed names equal the first 16 hex of the content hash |
| Allow-list | Keys at every depth of `films` and `cards` shards are in `config/site.toml [fields]`; `manifest.fields_published` covers the keys written and holds nothing outside the allow-list |
| No IMDb / restricted fields | No key matching `imdb*`, `rating`, `votes`, `vote_*`, `popularity`, `tagline`, `*_path`, `overview`, `poster*`; no `tt` + 7-8 digit string anywhere. The poster path ships only under the short key `p` |
| Overview | `x` ≤ 600 characters |
| Licence flag | Test mode: `public` must be `false`. Public mode: `public: true` and `licence_review.accepted_by_owner` set, and no `-s<N>` sample build |
| Sizes | Every file ≤ 25 MB; total ≤ 50 MB for the proof slice (`max_total_bytes_test`, Estimate) and ≤ 700 MB / 1 GB otherwise; file count reported, guard 10,000 |
| Denied files | No `*.sqlite`, `*.parquet`, `*.npy`, `*.jsonl`, `*.csv`, tarballs, model weights, `.env*`, keys, `.DS_Store`, `._*`, symlinks; no images under `data/` |
| Non-site files (since 2026-12-22, P1S-09 N-1) | No path under a `test/`, `tests/`, `__tests__/`, `node_modules/` or `coverage/` directory; no `*.test.*`, `*.spec.*`, `*.mjs`, `README*`, `*.md`, `CHANGELOG*`, `package*.json`, `*.map`; no dotfile or dot-directory at any depth (`config/site.toml [deny]`). `assemble.sh` copies `web/` by an include list of browser file types minus the same excludes, and prints every skipped file |
| Dev-only UI preview (since 2026-12-22, 06 M7) | No path under a `ui-preview/` or `tools/` directory at any depth; no `*.py`; no file name containing `sidecar` anywhere (data/ included); no `.json`/`.json.gz` outside `data/` whose top-level `kind` is in `[deny] json_kinds` (`ui-preview-sidecar`, whatever the file is named). The preview sidecar holds pilot Story DNA that failed QC and quotes from the full overview, so it would break the 600-character cap. `assemble.sh` skips the same directories and names |
| Noindex (test) | `index.html` has `<meta name="robots" content="noindex">` (08 to add); `robots.txt` is `Disallow: /` (written by `assemble.sh`; see 12.1 on why it is not enough) |

| Poster path | Optional film key `p`; if present and not null, must fully match `^/[A-Za-z0-9_-]{1,64}\.(jpg|png)$` (`config/site.toml [validate]`) and be in `fields_published` |
| CSP (since 2026-12-22) | `index.html` must have exactly one CSP meta tag with an explicit `img-src` that contains `'self'` and only `'self'`, `https://image.tmdb.org` (or a path under it) and `data:`; no `*`, `http:`/`https:`/`ws:` schemes or other hosts in any source-list directive; `image.tmdb.org` only in `img-src`. Poster proxy (2026-12-23): with `[features] poster_proxy = false` any CSP naming an image-proxy host fails, and any shipped source assigning `POSTER_PROXY_ENABLED` a value other than literal `false` fails; with `true`, `https://wsrv.nl` is also allowed in `img-src` only, and `--mode public` needs `poster_proxy_owner_approved`. Other root `.html` pages: same rules if they carry a CSP, warning if not. Missing `<meta name="referrer" content="no-referrer">`: warning |

Not checked by the script: schema `format_version` per kind against `web/` (needs 08's `SUPPORTED_SCHEMA`), the
credits page, `referrerpolicy` on `<img>` elements created in JS, service-worker caching of posters. 09 covers those in
acceptance tests.

### 12.6 What to measure after the deploy

`measure` job runs `infra/pages/measure.sh <page_url> _site` twice from the runner (outside Zscaler). Columns: status,
Content-Type, Content-Encoding, Cache-Control, ETag, Age, bytes on the wire (`curl -H 'Accept-Encoding: br, gzip'`
without decoding, `%{size_download}`), local bytes, time.

| Question | How |
|---|---|
| Real bytes over the wire for HTML, JS, `manifest.json`, audit JSON, one `.json.gz`, one `.bin.gz` | `wire_bytes` vs `local_bytes` in `measure.tsv` |
| Does Pages add `Content-Encoding` to `.json`? to `.json.gz` / `.bin.gz`? | `content_encoding` column. **If a `.gz` file comes back with `Content-Encoding: gzip`, the browser inflates it and 08's `DecompressionStream` would then fail.** 08's reader should check for the gzip magic bytes `1f 8b` before inflating |
| MIME type of `.gz` and `.bin.gz` | `content_type` column |
| Cache headers | `cache_control`, `etag`, `age` columns; second run shows edge caching |
| Deploy time | Actions UI: duration of the `deploy` job and of its "Deploy to GitHub Pages" step; whole-run time |
| File count and total bytes | `build` job log line from the check step; `# site files` line in `measure.tsv` |
| First-visit transfer in a browser | 09: DevTools Network "transferred" on the reference laptop and phone, on a network without Zscaler |

Measurements from the owner's Mac go through Zscaler, which may rewrite headers and compression. Label them as such.

### 12.7 Rollback and teardown

- Rollback: rerun the workflow with the previous `build_id` / `data_tag`. Keep the last two data releases.
- Unpublish (keeps the repo): Settings -> Pages -> Unpublish site (Sourced, 12.1).
- Teardown (default within 7 days of the measurements): unpublish; delete the data releases and tags; delete the
  repo (Settings -> Danger zone); revoke `DATA_REPO_TOKEN` if R2; `git remote remove pages-test` locally. 00 records
  the date in `PROJECT_STATUS.md`.
- Copies made while the site was up (crawlers that ignore noindex, archives, visitors) cannot be recalled
  (Unverified how many, if any).

### 12.8 Owner questions that block the test deploy

1. Which GitHub account or org, and does it have Pro/Team (needed for Pages from a private repo)? If not, R2
   (public code repo) or no deploy.
2. Accept that the "private" test site is publicly reachable (unlisted, noindex, not access-controlled)?
3. Payload P-a, P-b or P-c? P-a and P-b need `licensing.md` accepted for those fields (at least Q1).
4. Approve: repo creation, push of `p1-proof-slice`, upload of the data tarball, activating and running the workflow.
5. Teardown deadline (10 proposes 7 days after measurement) and who runs it.

### 12.9 Dependencies

- 07: backend.md §1.3 says `-s<N>` sample builds are never deployed. The proof slice is a sample, so it needs a
  test-only exception (the checker allows `-s<N>` in test mode only). 07 also confirms `config/site.toml [fields]`
  matches the exporter.
- 08: noindex meta tag in `web/index.html` for test builds; no `web/data/` directory (assembly refuses it); gzip
  magic-byte check in the shard reader; `web/` must be servable as-is (the draft has no build step).
- 09: browser first-visit measurements after the deploy.

### 12.10 Synthetic deploy-timing site (P2A; prepared, not pushed)

Owner decision 3 (P2A): GitHub Pages deploy duration is measured in a **new public test repo** the owner creates,
with **synthetic data only**. Status: generator, tests and a local branch `pages-test` are ready; nothing pushed, no
repo created, Pages not enabled anywhere.

`infra/pages/synth_site.py <real_build_dir> <out_site> [--kind NAME=FILES:BYTES ...] [--single KIND/STEM=BYTES ...]
[--web web] [--seed N] --check config/site.toml`

- Reads only the *shape* of a real build: for each audit-listed file, its kind directory, shard stem, suffix and
  stored byte size, plus the manifest's schema version and `v<N>/` prefix. Shard contents are never read.
- Writes generated content: film ids >= 1,000,000,000, invented-syllable titles (all start with "Synth ") and
  overviews (<= 600 chars), columnar `{id, t, ot, y}` title leaves (schema 2), "Genre n" lookups, random bytes for
  `.bin`/`.bin.gz`, new content hashes and names, a new manifest (`synthetic: true`, `public: false`, no `p` field,
  no TMDB attribution) and audit file.
- Shell: without `--web`, a one-page noindex shell, `robots.txt` and an empty `.nojekyll`. With `--web web`, the
  data is assembled with 08's `web/` through `assemble.sh --noindex` (robots `Disallow: /`; `publish_branch.sh` adds
  `.nojekyll`). The UI may not render synthetic data correctly; the test is about upload and deploy time.
- `--kind` rescales a family's shard count and bytes; `--single` sets one non-shard file (e.g. `bm25/docs`,
  `cards/cards`), whose size does not scale with the shard count.
- `--faithful` (P2A wave 3, finding F6 of `P2A-09`): data in the reader's formats, so the film page, title search
  and synopsis search work. Ids `base + i + k*N` with base a multiple of the films and neighbours moduli (each id
  in its `id mod N` shard); ~26 % pool films (`tr` "dense") with 50-neighbour binary lists; BM25 docs and term
  shards built from the synthetic overviews (tokenizer v1); titles as key-range-v1 leaves; `format_version` on
  every kind. Uses 07's writers in `src/storyforensics/export` read-only. Only the films family is sized to the
  target; the others follow the generated content (50K: neighbours +15 %, bm25 +12 %, titles -29 % vs real).
  Check with 08's engine over HTTP: `python3 infra/pages/serve.py <site> --port 8741 &` then
  `node infra/pages/check_synth_reader.mjs http://127.0.0.1:8741/` (8 checks; 8/8 on the 50K faithful site, 1/8
  on the old site (a), Measured).
  E1 shape (Measured, 8 min 42 s, 5.0 GB peak RSS): `synth_site.py data/site/2026-12-15-d19561ee-s50000-dirty
  data/synth/c-e1-faithful --faithful --web web --check config/site.toml --seed 3 --kind films=2048:207600000 --kind
  neighbours=512:65200000 --kind bm25=4096:60300000` -> 7,117 files, 387,535,163 B, check ok, reader check 8/8.
  Families: films 2,049 / 207.7 MB; neighbours 513 / 87.9 MB (338,388 pool films vs 279,624 real: the 26 % pool
  share overshoots E1's 23 %); bm25 4,098 / 60.0 MB; titles 408 / 26.6 MB; cards 3.9 MB; 1,300,129 films.
- Passes `check_site.py --mode test`. A synthetic manifest gets the 700 MB ceiling (`max_total_bytes_synthetic`)
  only if every `id` is >= 1e9 and no record has `p`; the 10,000-file guard still applies.
- Tests: `python3 -m unittest infra/pages/test_synth_site.py` (13 tests; includes per-kind file counts equal and
  bytes within 3 % of the real 5K and 50K builds, no real shard name reused, none of the real films/cards/titles
  strings present, no `p` key, v2 prefix, `--single`, `--web`).

Measured on the M4 Pro (2026-12-22, local only; `B50=data/site/2026-12-15-d19561ee-s50000-dirty`):

| Shape | Command | Files | Bytes | Generate | Local publish |
|---|---|---|---|---|---|
| Proof slice 5K (P2A wave 1, shell page) | `synth_site.py data/site/2026-12-15-8150f71e-s5000 out --check config/site.toml` | 5,124 | 4,319,840 | 3.8 s | 7.8 s |
| (a) 50K mirror + `web/` | `synth_site.py $B50 data/synth/a-s50000 --web web --check config/site.toml --seed 1` | 343 | 15,852,200 | 15.1 s | 1.9 s |
| (b) E1 projection + `web/` (P2A-07 family Estimates) | `synth_site.py $B50 data/synth/b-e1-projection --web web --check config/site.toml --seed 2 --kind films=2048:207600000 --kind neighbours=512:65200000 --kind bm25=4096:60300000 --kind titles=587:37300000 --single bm25/docs=3600000 --single cards/cards=4200000` | 7,297 | 375,927,569 | 5 min 16 s | not run |

Site (a) per family (synthetic vs real 50K, stored bytes): films 85 / 8,514,763 vs 85 / 8,509,733; neighbours 22 /
2,677,320 vs 2,677,535; bm25 162 / 2,475,992 vs 2,476,938; titles 25 / 1,512,697 vs 1,529,381; cards 172,466 vs
173,643. Real 50K build assembled with today's `web/` (scratch, deleted after): 343 files, 15,870,316 B; `check_site.py
--mode test` reports only `build_id missing or dirty` with the schema-2 config. Site (b) per
family (files / stored bytes): films 2,049 / 207,814,431; neighbours 513 / 65,209,104; bm25 4,098 / 60,374,029 (incl.
docs 3.6 MB); titles 588 / 36,925,055; cards 1 / 4,134,051; audit 1,010,152; `web/` 45 files incl. robots. 07's
target: ≈ 376 MB, ≈ 7,300 files. Row (b) sizes are Estimates from `P2A-07`, not measurements of a real build; local
publish of (b) was not run (it would write ~376 MB of blobs into this repo's `.git`).

`data/synth/` is under the gitignored `/data/` (`git check-ignore -v data/synth/a-s50000/index.html` ->
`.gitignore:6:/data/`).

#### Local branch `pages-test` (built, not pushed)

```sh
bash infra/pages/publish_branch.sh data/synth/a-s50000 config/site.toml test pages-test
# published 2026-12-15-synth0001-s49328 -> pages-test 736676e (previous: 0000000)
```

One parentless commit, 344 files (343 + `.nojekyll`); `main`, the index and `deploy` untouched. It holds only site
(a). **Push it only to the new test repo, never to `origin`** (`origin` is `story-forensics`; decision 1 keeps
deploy branches out of it). Pushing a parentless branch sends only the objects it reaches, so no source history goes
to the test repo.

#### Owner steps: enable Pages from `pages-test` and time a deploy

Each step needs the owner's confirmation. Names: `OWNER/REPO` = the new test repo; `URL` =
`https://github.com/OWNER/REPO.git`; `SITE` = `https://OWNER.github.io/REPO`.

1. Create an empty **public** repo `OWNER/REPO` (no README, no licence file; Pages from a branch on the Free plan
   needs a public repo, Sourced: GitHub docs "GitHub Pages" availability).
2. Push the branch from this repo (first release: the empty lease means "must not exist on the remote"):
   `date -u +%FT%TZ; time git push --atomic --force-with-lease=refs/heads/pages-test: URL refs/heads/pages-test; date -u +%FT%TZ`
   Record the push start/end times and duration.
3. Settings -> Pages -> Build and deployment -> Source: **Deploy from a branch**; Branch: **`pages-test`**, folder
   **`/ (root)`** -> Save. Record the time of Save. This starts the first "pages build and deployment" run.
4. Timing of a run (first run: from Save; later runs: from the push end in step 2 or 6):
   - Actions tab -> workflow "pages build and deployment" -> the run for the pushed commit: record the run's
     created time, the `build` job start/end and the `deploy` job start/end (shown on the run page), and the total.
     CLI alternative (`gh` logged in): `gh run list -R OWNER/REPO --limit 3 --json databaseId,headSha,createdAt,updatedAt,status,conclusion`
     and `gh api repos/OWNER/REPO/pages/builds/latest` (status, created_at, updated_at, duration).
   - First 200 for a known shard URL (content-hashed, so it does not exist before the deploy). For site (a):
     `SITE/data/v2/films/00.7fbb43a1e00dff3b.json.gz`. Run right after the push/Save:
     `u=SITE/data/v2/films/00.7fbb43a1e00dff3b.json.gz; until [ "$(curl -s -o /dev/null -w '%{http_code}' "$u?n=$(date +%s)")" = 200 ]; do sleep 2; done; date -u +%FT%TZ`
     The changing query string avoids a cached 404 at the CDN (Unverified that Pages' CDN keys on the query; if the
     loop lags the Actions "deploy" end by minutes, note it).
   - Headers once it is 200: `curl -sI "$u"`, `curl -sI SITE/index.html`, and one `.bin.gz` shard (e.g.
     `SITE/data/v2/bm25/000.236f38dbcb1d2863.bin.gz`): record Content-Type, Content-Encoding, Cache-Control.
   - Report: push duration; push end -> run created; build job; deploy job; push end -> first 200; under the
     10-minute deploy limit or not.
5. For the full-size shape (b): `bash infra/pages/publish_branch.sh data/synth/b-e1-projection config/site.toml
   test pages-test` (rotates the old tip to `pages-test-previous`), then run the push command it prints (it names
   both branches with leases; replace `origin` with `URL`). Repeat step 4 with a shard URL of site (b)
   (`git ls-tree -r --name-only pages-test | grep 'v2/films/0000\.'`).
6. Rollback timing: `bash infra/pages/rollback_branch.sh pages-test` (swaps `pages-test` and
   `pages-test-previous`), run the printed push command with `origin` replaced by `URL`, repeat step 4 with a
   site (a) shard URL.
Zscaler on this network may slow or alter the push and the header checks; label results accordingly.

#### Cleanup

1. Settings -> Pages -> Unpublish site (or Source: None), then delete the remote branches:
   `git push URL --delete pages-test pages-test-previous` (only the ones that exist).
2. Delete the test repo (Settings -> Danger zone) when timing is recorded; 00 records the date in
   `PROJECT_STATUS.md`.
3. Local: `git branch -D pages-test pages-test-previous` (whichever exist) and `rm -rf data/synth/`. Optional, to
   drop the blobs `publish_branch.sh` wrote into `.git`: `git reflog expire --expire-unreachable=now --all && git gc
   --prune=now` (this also prunes any other unreachable objects in the local repo).


### 12.11 Incremental push test on `pages-test` (P2A; prepared by 10, run by 00)

State before (2026-12-23): remote `origin/pages-test` = 736676e (site (a), 50K shape); local `pages-test` = 736676e;
local `pages-test-previous` = e2d0928 (site (b), never reached the remote). The remote has every blob of (a) and
none of (b). So the first incremental push of (b) still uploads ~375 MB once; stones cut it into 7 pushes of
<= 60 MB (Measured locally in a scratch clone, section 8.1). Later releases send only changed shards.

Run from the repo root on `main` (all commands are local except the `push:` lines):

```sh
git ls-remote origin 'refs/heads/pages-test*'      # expect only refs/heads/pages-test 736676eee5f7...
# 1. Match the local refs to the remote: pages-test-previous never reached it (its objects stay in .git).
git update-ref -d refs/heads/pages-test-previous e2d0928c2f536292555471350a5c097006de5acd
# 2. Publish (b) on top of 736676e. Expect "new blobs: 375509997 bytes in 7 push(es)" and 8 push lines.
bash infra/pages/publish_branch.sh data/synth/b-e1-projection config/site.toml test pages-test | tee /tmp/sf-pub.out
# 3. Run the push lines one at a time, timing each; stop at the first failure.
sed -n 's/^push: //p' /tmp/sf-pub.out > /tmp/sf-push.txt
n=0; while IFS= read -r c; do n=$((n+1)); echo "[$n] $(date -u +%T)"; /usr/bin/time -p bash -c "$c" || { echo "push $n failed"; break; }; done < /tmp/sf-push.txt
```
- Lines 1-6 push stones to `pages-test-upload` (no Pages build expected); line 7 pushes `pages-test` (+
  `pages-test-previous` = 736676e, leased as "must not exist") and starts the Pages build; line 8 deletes
  `pages-test-upload`. Time line 7 -> first 200 of a (b) shard as in 12.10 step 4.
- A failed line: run it again. "stale info" on a stone line means the earlier attempt landed: run
  `git ls-remote origin refs/heads/pages-test-upload` and continue from the next line (`tail -n +$((n+1))`).
- If 60 MB pushes keep dying: reset and re-publish with smaller chunks:
  `git update-ref refs/heads/pages-test 736676eee5f77abc88d98a58d2cdb92d6644b1d3 $(git rev-parse pages-test)`,
  `git update-ref -d refs/heads/pages-test-previous`, delete `pages-test-upload` on the remote if it exists
  (`git push origin :refs/heads/pages-test-upload`), then step 2 with `--chunk-mb 30`.

Then, each with the same loop over the printed push lines (expected pack bytes Measured locally, section 8.1):

| Test | Command | Expected push |
|---|---|---|
| Unchanged re-publish (Pages rebuild time for a no-op release) | `bash infra/pages/publish_branch.sh data/synth/b-e1-projection config/site.toml test pages-test` | 1 push, ~223 B |
| 5 % of shards changed | `python3 infra/pages/touch_shards.py data/synth/b-e1-projection data/synth/b-touched --fraction 0.05 --seed 7`, then publish `data/synth/b-touched` | 1 push, ~20.4 MB |
| Rollback | `bash infra/pages/rollback_branch.sh pages-test` | 1 push, < 4 KB, fast-forward |
| Roll forward | `bash infra/pages/rollback_branch.sh pages-test` again | 1 push, < 4 KB |
| Squash (optional; full upload) | `bash infra/pages/squash_branch.sh pages-test` | ~7-8 stone pushes of <= 60 MB, then a leased force push |

For 09's end-to-end re-run (finding F6), publish the reader-format site instead of (b) (section 12.10,
`--faithful`): it shares no blob with (b), so it is another full upload in stones. Cleanup as in 12.10, plus
`git push origin :refs/heads/pages-test-upload` if a run stopped half-way.
