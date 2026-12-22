# P1 report: 10 devops-security

Date: 2026-12-22. No web access; GitHub, TMDB, Qwen and Wikipedia facts are those supplied by 00 or local files.

## Objective
A. Static hosting design for GitHub Pages (`docs/architecture/deployment.md`). B. Licensing and attribution
assessment per source and field (`docs/architecture/licensing.md`). Design only: no workflows, no commit.

## Files inspected
`AGENTS.md`, `PROJECT_STATUS.md`, `docs/decisions/0002-static-site-and-p1-scope.md`, `.agents/roles/10-devops-security.md`,
`docs/architecture/P0_INFRA_ASSESSMENT.md`, `.gitignore`, `docs/agents/FILE_OWNERSHIP.md` (row for 10).
Upstream read-only: `../cinematic-universe/DATA_NOTICE.md`, `README.md` (Deployment section), `site/_headers`.

## Findings
- Qwen2.5-7B local licence is Apache-2.0 (Measured).
- Upstream already runs a public site from TMDB data (600-char overviews, similar-title lists, TMDB-hosted posters),
  deployed via an orphan `deploy` branch on Cloudflare Pages; its `_headers` notes GitHub Pages ignores custom headers
  (Sourced, upstream files). Precedent, not clearance.
- A ~1.1 GB browser embedding model cannot be hosted on Pages and would use 100 GB/month in ~90 downloads (arithmetic
  on Sourced figures).
- `gh` and `git-lfs` are not installed (Measured), relevant to data transport options.

## Evidence
- `ollama show qwen2.5:7b --license` → "Apache License Version 2.0, January 2004".
- `which git-lfs gh` → "git-lfs not found", "gh not found".
- `git check-ignore -v _site/a data/site/b/manifest.json` → both ignored (`.gitignore:59`, `.gitignore:5`).

## Files modified
`docs/architecture/deployment.md` (new), `docs/architecture/licensing.md` (new), `.gitignore` (added `_site/`), this report.
`security.md` not created; static-site security is section 9 of `deployment.md`.

## Tests performed
`.gitignore` check above. Documents are design only; nothing else to execute.

## Revision (same day, per 00)
Applied the owner's cinematic-universe precedent (`DATA_NOTICE.md`, Sourced) to `licensing.md`: fields matching it are "Yes, per owner precedent, pending confirmation of §2.A wording"; bulk/raw datasets (incl. public release assets) are No, so deployment option A is ruled out; owner questions cut from 12 to 6; ML clause still Unverified, noting the owner already publishes embedding-derived similarity. `deployment.md` section 3 aligned: option A ruled out, D not recommended, B default pending owner choice.

## Completed
deployment.md; licensing.md (revised to the owner precedent) with field table and 6 owner questions; `_site/` ignored.

## Pending
Section 6 size budget (02, 03); owner confirmation of data transport B; measure Pages headers/compression/deploy time
on a first private test deploy; manifest schema confirmation (07); service worker and CSP (08).

## Blocked
Public launch, pending owner answers to Q1 (§2.A wording) and Q2 (ML clause); the terms page is blocked by Zscaler. Legal review
recommended before launch.
