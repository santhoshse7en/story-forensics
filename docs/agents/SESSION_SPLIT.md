# Session split (coordination, 2026-12-23)

Two Claude sessions work in this repo at once. This file says who owns what. Proposed by the coordination session;
items marked **Owner** need the owner's answer. Neither session edits this file; send changes to the coordination
session.

## Sessions

| Session | Scope | Git position |
|---|---|---|
| **P2B** | P2B engineering: payload fixes, reader, wording, flag, checker, blocked neighbour builder, embedding plan, QA | Holds all uncommitted edits in the main checkout (`story-forensics/`, `main`) |
| **SNAP** | Snapshot 2026-12-22 refresh and deploy infrastructure | Committed and pushed 45069fc, 61842f1 (owner's), b002627, a531795, e991cfb |

## Facts checked (coordination session, read-only, 2026-12-23)

- One checkout, no other worktrees, `main` = `origin/main` = e991cfb; 45 uncommitted paths; no stashes.
- `origin/main` turns wsrv.nl on (b002627: CSP `img-src ... https://wsrv.nl`, `web/js/util.js`). The live
  `pages-test` site has no `wsrv` string in any HTML or JS (`git grep wsrv pages-test`), so nothing live uses it.
  P2B's uncommitted flag change turns it off. Nobody reverts b002627.
- The vector-loader fix (match `tmdb_id` + `text_md5`) is **uncommitted** in
  `experiments/retrieval/p1s/s5_neighbours.py` (P2B working tree). Not in `main`.
- `infra/pages/serve.py ... --port 8742` (PIDs 61094/61095) runs. Leave it alone. `p2b/scale_test.py` has exited.

## Who owns which work (no duplicates)

| Work item | Owner | Note |
|---|---|---|
| Payload fixes A/B/C + B2 (07) | P2B | done, uncommitted |
| `src/storyforensics/export/`, `tests/unit/export/`, all new `data/site/` builds | P2B | single writer of export code |
| **50K re-export on snapshot 2026-12-22** (build id + manifest carry the date; validation, shard checks, byte-identical repeat) | P2B (07) | moved from SNAP: one session edits export code. SNAP's 07 restart is cancelled. |
| Reader for the new formats, golden file check against 03's new golden, N1 wording, phone fixes (08) | P2B | `web/` |
| 06 wording review and re-review | P2B | done |
| Blocked top-k builder (`s5_blocked.py`, `p2b/`), full-pool embedding plan (03) | P2B | plan only, no full-pool run |
| Vector-loader fix (`s5_neighbours.py`) | P2B | committed 69a63b7 |
| Embed cache code (`p1s_lib.py` cache_*, `s3_embed.py`) and writes to `data/cache/embed/` | P2B (03) | sole writer until committed |
| `infra/pages/check_site.py`, `test_check_site.py`, `synth_site.py`, `config/site.toml` (10) | P2B | new file types, proxy flag |
| 09 desktop + mobile re-measure | P2B (09) | one run on the 2026-12-22 build with A/B/C/B2; serves both sessions |
| 02 snapshot data, 03 retrieval regression | SNAP | done, committed |
| Consolidated old-vs-new snapshot report | SNAP | starts after P2B's 2026-12-22 build and 09 numbers; reads them, edits none |
| ADR 0005 Amendment 1, `publish_branch.sh`, `rollback_branch.sh`, `squash_branch.sh` | SNAP | |
| `pages-test` / `pages-test-previous` branches, GitHub Pages, `data/synth/` | SNAP | delete only with **Owner** approval |
| `PROJECT_STATUS.md` | P2B edits until its commit lands | SNAP writes results in its own reports; P2B copies the summary lines |

## Git rules until P2B's commit lands

1. P2B owns the index and working tree of the main checkout.
2. SNAP runs no `add`, `commit`, `stash`, `checkout`, `reset`, `clean` or `pull` there. If it must commit, it
   uses its own worktree: `git worktree add ../story-forensics-snap -b snap-work origin/main`.
3. Each session commits only its own files, by name. No pushes without the owner.
4. SNAP pushes nothing to `main` until P2B has committed, so P2B does not have to rebase over a moving `main`.

## Order

1. **Approved by the owner 2026-12-23**: P2B commits the vector-loader fix now, alone, before the timer check.
   Only `experiments/retrieval/p1s/s5_neighbours.py` (+10/−6, `load_vecs` keyed on `tmdb_id` + `text_md5`).
   Not `selftest.py` (its change is `SF_NB_FILE` for the blocked builder) and not `results/s3_runs.jsonl`.
   Index was empty when checked. Use `git commit -- experiments/retrieval/p1s/s5_neighbours.py`. No push without
   the owner. After it lands, SNAP may rebuild 2026-12-15 slices.
   **Done: 69a63b7** (parent e991cfb, local, not pushed). Coordination session checked: only `s5_neighbours.py`,
   +10/−6, working copy equals the commit, index empty after, trailer present.
   `p1s_lib.py` (cache lock/repair/append) and `s3_embed.py` (changed 13:49, uncommitted): **P2B's 03, confirmed
   by the owner 2026-12-23.** Because they are uncommitted in the shared checkout, any `s3_embed.py` run uses P2B's
   in-progress code. So: P2B is the only writer to `data/cache/embed/` until it commits them. SNAP has no embedding
   left (its 03 work is committed); if it needs vectors, it asks P2B.
2. P2B: 08 reader + 10 checker/synth for the new file types; 07 re-export on 2026-12-22; 09 re-measure.
3. **Owner**: Chrome timer check of the flag-off version (needs Claude in Chrome connected in the owner's Chrome).
4. P2B commits its own files by name (turns wsrv.nl off on GitHub). Push only with owner approval.
5. SNAP writes the consolidated old-vs-new report.

## Owner decisions open (one list for both sessions)

- Licensing questions, `licensing.md` §8.3 (9 items: E1 vs pool, fully downloadable site, wsrv.nl under TMDB terms, ...).
- Where the real `deploy` branch lives (Decision 1 rules out this public repo for real data).
- Accept ADR 0005 Amendment 1.
- Full-pool embedding run (~96 min), after 03's plan.
- Reference laptop and phone.
- Cleanup of `pages-test`, GitHub Pages and `data/synth/` (~775 MB).
