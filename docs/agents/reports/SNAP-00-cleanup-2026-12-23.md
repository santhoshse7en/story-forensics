# SNAP: ADR 0005 Amendment 1 accepted; pages-test, Pages and data/synth removed (2026-12-23)

Session: SNAP (see `docs/agents/SESSION_SPLIT.md`). For P2B to copy into `PROJECT_STATUS.md`.

## ADR 0005 Amendment 1
- Owner accepted it on 2026-12-23. `docs/decisions/0005-two-branch-deploy.md`: heading marked Accepted, the stale
  "first real push pending" line replaced, and a closing note that the Owner conditions still apply (no `deploy`
  branch, no real data published before the licensing assessment is approved). Uncommitted; SNAP commits it from its
  own worktree after P2B's commit, with owner approval.

## Cleanup (owner-approved, all five steps)
| Step | Result (Measured) |
|---|---|
| 1. GitHub Pages | Unpublished, then source branch set to None, via Claude in Chrome on the repo's Settings → Pages. After a reload the page reads "GitHub Pages is currently disabled." |
| 2. Remote branches | `git push origin --delete pages-test pages-test-previous`: both deleted (were 703327f, c684764). `git ls-remote --heads origin` lists only `main` (e991cfb). |
| 3. Local branches | `git branch -D pages-test pages-test-previous`: deleted. Index and working tree untouched. |
| 4. `data/synth/` | Removed: 1.1 GB (`a-s50000` 16 MB, `b-e1-projection` 372 MB, `b-touched` 375 MB, `c-e1-faithful` 382 MB; SESSION_SPLIT said ~775 MB). Synthetic only; no repo file referenced the path. |
| 5. Check | `https://santhoshse7en.github.io/story-forensics/` and `/manifest.json` return HTTP 404. |

## Not done / limits
- GitHub frees the ~376 MB of synthetic objects only when it runs its own garbage collection; not checked.
- The `github-pages` environment and its past deployment records are left in place.
- Timing evidence from the push tests is kept in `PROJECT_STATUS.md` (P2A section) and the P2A reports.
  The synthetic sites can be regenerated with `infra/pages/synth_site.py`.
- Any new Pages test needs Pages re-enabled by the owner.
