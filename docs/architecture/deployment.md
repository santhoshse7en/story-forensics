# Deployment: static site on GitHub Pages

Owner: 10 devops-security. Status: **Planned** (design only, P1, 2026-12-22). Nothing is deployed. No `.github/`
workflow exists yet. Basis: ADR 0002 (`docs/decisions/0002-static-site-and-p1-scope.md`).

**Gate.** No public deploy until (1) the owner accepts `docs/architecture/licensing.md`, (2) the owner has read the
TMDB API terms and answered the questions there, and (3) the owner approves the first deploy. Until then the site is
built and served locally only.

Claim labels as in `AGENTS.md`. I had no web access for this document. GitHub facts marked Sourced come from the
GitHub docs page "GitHub Pages limits" (https://docs.github.com/en/pages/getting-started-with-github-pages/github-pages-limits),
as supplied by 00 on 2026-12-22. Everything else about GitHub behaviour is Unverified and must be checked before use.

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

`data/`, `build/`, `dist/` are already gitignored; `_site/` is added to `.gitignore` in P1 by 10.

## 3. Getting offline data into the deploy

The factory runs on the owner's Mac (ADR 0002). Shards must reach the Pages artifact without being committed to the
code history. Options:

| Option | How | Limits and facts | Licence/exposure | Verdict |
|---|---|---|---|---|
| A. Release asset on the same repo | Owner packs `data/site/<build_id>/` into `site-data-<build_id>.tar.zst`, uploads it to a GitHub Release tagged `data-<build_id>`. Workflow downloads it with `GITHUB_TOKEN`, checks SHA-256, assembles `_site/`. | Per-asset limit believed 2 GiB; release assets do not count toward repo size (both Unverified). No LFS needed. `gh` CLI is not installed (Measured: `which gh` → not found); upload via web UI or install `gh` with owner approval. | On a public repo the tarball is a public bulk dataset download. | **Ruled out**: bulk/raw datasets are No (`licensing.md` sections 2 and 3, owner precedent §2.A). |
| B. Separate private data repo | Tarball (or orphan-branch shards) in a private repo. Workflow fetches with a fine-grained read-only token stored as an Actions secret. | Needs one build-time secret. Private repo size guidance same 1 GB (Sourced for source repos). | Bulk file not public; only the site's own requests expose data. | **Recommended default**, pending owner choice. |
| C. Git LFS | Shards tracked by LFS in the code repo. | `git-lfs` not installed (Measured, P0). Free storage/bandwidth quotas believed small (about 1 GB each; Unverified) and LFS downloads in Actions consume that quota (Unverified). | Data becomes part of public repo history. | **Not recommended.** |
| D. Orphan deploy branch (upstream pattern) | Upstream `cinematic-universe` keeps code on `main` and force-replaces a parentless `deploy` branch with code + data each release, plus `deploy-previous` for rollback (Sourced, upstream `README.md` "Deployment"). For Pages this would be "deploy from branch". | Replaced commits become unreachable, but whether GitHub's stored size shrinks is Unverified. Data sits in a public git branch. | Same bulk exposure as A, plus clone-able. | **Not recommended** (same reason as A). |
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
| Credits, licences | 10 | | | no |
| **Total published** | | | | |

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

- Each deploy is a full artifact; rollback = rerun the workflow with the previous commit and previous `data_tag`.
- Keep the last two data tarballs (release assets or data-repo tags). Never delete the live one.
- `web/data-release.json` in git records which data build each code commit expects, so a code revert brings its
  matching data pointer.
- Emergency takedown (e.g. a licence complaint): unpublish the Pages site in repo settings (Unverified UI path), then
  investigate. Document the date and reason in `PROJECT_STATUS.md`.

## 9. Security on static hosting

- No runtime secrets. Build-time: `GITHUB_TOKEN` with least privilege per job; option B adds one fine-grained,
  read-only token scoped to the data repo, stored as an Actions secret, rotated yearly. Never echo it.
- No third-party scripts, analytics, fonts or trackers without an owner decision. No TMDB image hot-linking (see
  licensing.md).
- CSP via `<meta http-equiv="Content-Security-Policy">` because headers cannot be set (Unverified): `default-src
  'self'`; `connect-src 'self'` (plus a model CDN only if the owner approves opt-in dense search).
- User-entered synopses stay in the browser; nothing is sent anywhere. State this on the site.
- Repo: branch protection on `main`; workflows pinned by SHA; Dependabot for actions (Planned); fork PRs cannot reach
  deploy (dispatch-only trigger).
- `robots.txt`: owner decision whether to allow indexing of per-film pages.

## 10. Downloads behind Zscaler (offline factory)

- Zscaler intercepts TLS on the owner's network (Measured P0). Use `REQUESTS_CA_BUNDLE` and `SSL_CERT_FILE` =
  `~/.config/certs/ca-with-zscaler.pem`; for git, `http.sslCAInfo` with the same file. Never disable verification.
- Hugging Face: approved downloads only (Qwen3-Embedding-0.6B, Qwen3-Reranker-0.6B, ADR 0002). Pin by revision;
  record revision in the manifest; then `HF_HUB_OFFLINE=1`.
- Zscaler category blocks are real (the TMDB terms page is blocked as "Entertainment", per 00). Whether huggingface.co,
  its CDN, `github.io` or release-asset hosts are blocked is Unverified; test each once before relying on it.
- The CI runner is outside Zscaler; only uploads from the Mac pass through it.

## 11. Open items

1. Owner: confirm data transport B (A ruled out by licensing.md); approve first private test deploy.
2. 02/03: fill section 6 with measured sizes.
3. 10: after the first test deploy, measure headers, compression and deploy time, and replace Unverified rows.
4. 07: confirm manifest schema; 08: confirm service worker and CSP.
