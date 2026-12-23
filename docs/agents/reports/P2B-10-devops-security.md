# P2B-10 devops-security: checker, config and synthetic site for the P2B data formats

Date 2026-12-23. Phase P2B. Owner of the changed files: 10. No commit, no push, no download, no change to
`pages-test*` branches or GitHub. The running `serve.py --port 8742` (other session) was not touched.

## Objective

Make the deploy gate and the synthetic-site generator support 07's schema-2 P2B formats (backend.md §2.9;
P2B-07 "What 10 must change" and the addendum "10, additions for this kind"): `labels`, `poollabels`, bm25 format 2
(no docs file), no `cards`. Keep schema 1 and P2A schema-2 builds checkable. Keep the poster-proxy rules unchanged.
Fix synth count fidelity (PROJECT_STATUS: 50K mirror showed 14,746 pool / 49,328 films).

## Files inspected

`.agents/roles/10-devops-security.md`, `AGENTS.md`, `PROJECT_STATUS.md`, `docs/agents/SESSION_SPLIT.md`,
`docs/architecture/backend.md` §2.9, `docs/agents/reports/P2B-07-backend-architect.md` (10 section + addendum),
`src/storyforensics/export/build.py` and `binfmt.py` (read only: labels/poollabels writer, bm25 v2 writer),
`web/js/engine/store.js` (read only, grep: `kindIndex`, `shardPath`), manifests and kind indexes of the real builds.

## Files modified (all owned by 10)

| File | Change |
|---|---|
| `config/site.toml` | `[fields] labels = ["id","t","y","l","p","tr"]`, `poollabels = ["id","t","y","l"]` (+ comment). `cards` kept for schema 1. `[features]`, `[poster_proxy]`, `[csp]` unchanged. |
| `infra/pages/check_site.py` | New `columnar_errors` (labels/poollabels shards), `index_paths` + `kind_errors` (manifest kinds vs files, bm25 format, cards absence), synthetic `p` rule accepts a null-only column, `fields_published` allow-list includes the new kinds. |
| `infra/pages/test_check_site.py` | New `make_p2b_build` fixture and class `P2BKindsTest` (19 tests). |
| `infra/pages/synth_site.py` | `--faithful` follows the real build's kinds/formats (P2B: labels, poollabels, bm25 format 2, no cards; P2A: cards, bm25 format 1 + docs); exact film/pool counts (`faithful_counts`, `--films`, `--pool`); build id uses the real snapshot date. Shape mirror (`build`) writes columnar labels/poollabels, puts index hashes at their shard number, copies `format_version`. |
| `infra/pages/test_synth_site.py` | New class `SynthP2BTest` (5 tests); P2A faithful test now asserts exact real counts and that cards/bm25 format 1 are kept. |
| `infra/pages/check_synth_reader.mjs` | 5 extra checks when the manifest has `labels`/`poollabels` (uses only `store.kindIndex`/`shardPath`, not 08's new label helpers). |

## New checker rules (check_site.py)

For kind `labels` / `poollabels` data shards (not index or audit files):
- keys exactly `[fields].<kind>`: extra keys fail through the allow-list (so `p` or `tr` in poollabels fails),
  missing keys fail with their own message;
- the shard is a JSON object, every value an array, all arrays the same length;
- `id` ints, strictly ascending; `t`, `l` strings; `y` int or null (bool and float rejected);
- labels only: every non-null `p` fullmatches `[validate] film_p_pattern`.

Per build (`kind_errors`):
- every `manifest.kinds.*.{index,file,genres}` file exists;
- every non-null hash in a kind index with a `pattern` (and the titles `leaves`) names an existing file
  (backend.md E7 "every hash referenced by an index exists"); index `format_version` = manifest `format_version`;
- bm25 format 1 needs its docs file; format 2 must have no `docs` key and no `v<N>/bm25/docs.*` file, and
  `doc_key = "tmdb_id"`; any other format fails;
- a build with `labels` has no `kinds.cards` and no `v<N>/cards/` files; `poollabels` needs `labels`;
  labels/poollabels files without a manifest kind fail.
Synthetic manifests: a `p` key whose values are all null passes (labels column); any non-null `p` still fails.
Unchanged: schema 1 (`cards`, `v1/`), P2A schema 2 (cards + bm25 format 1), CSP and poster-proxy rules.

## Tests (Measured, 2026-12-23, this checkout, Python 3.14.3)

| Suite | Command | Result (before → now) |
|---|---|---|
| check_site | `python3 -m unittest infra/pages/test_check_site.py` | 57 → **76 OK** |
| serve | `python3 -m unittest infra/pages/test_serve.py` | 6 → **6 OK** |
| synth | `python3 -m unittest infra/pages/test_synth_site.py` | 14 → **19 OK** (91 s) |
| publish | `bash infra/pages/test_publish_branch.sh web data/site/2026-12-15-8150f71e-s5000 config/site.toml` | 89 → **passed 89, failed 0** |
| publish on P2B synthetic data | same script with `<scratch>/run3/f50k-new/data` | **passed 89, failed 0** |

New check_site tests, positive and negative: config lists; valid P2B build passes; labels extra key; labels missing
key; poollabels `p` and `tr` fail; poollabels missing key; unaligned arrays (both kinds); `y` string/float/bool fail,
null passes; 6 bad poster values (`https://…`, `/../a.jpg`, `/a/b.jpg`, `.gif`, int, empty); ids order/type, `t`
type; non-object shard and non-array column; bm25 format 2 with docs file or wrong `doc_key`; bm25 format 1
without docs, valid format 1, unknown format 3; cards with labels; poollabels without labels; index hash with no
file; `index_paths` unit test; synthetic null `p` passes and real `p` fails; real P2B builds fail only on the dirty id
(skipped when the builds are absent).

## check_site.py on real builds (Measured)

Assembled with `infra/pages/assemble.sh web data/site/<build> <scratch>/final/site-<build> --noindex`, then
`python3 infra/pages/check_site.py <site> --config config/site.toml --mode test` (script `check_real.sh` in my
scratchpad). Web dir = current `web/` (08 is editing it, so shell bytes move slightly between runs).

| Build | Format | Result | Files | Bytes |
|---|---|---|---|---|
| `2026-12-22-1ab339b2-s50000-dirty` | P2B (labels, poollabels, bm25 2) | only error: `build_id missing or dirty` | 369 | 19,347,802 |
| `2026-12-15-8f9d318f-s50000-dirty` | P2B | only error: dirty build id | 369 | 19,353,013 |
| `2026-12-15-d19561ee-s50000-dirty` | P2A (cards, bm25 1) | only error: dirty build id | 344 | 15,897,866 |
| `2026-12-15-8150f71e-s5000` | schema 1 | **ok, 0 errors** | 5,167 | 4,807,873 |
| `2026-12-15-39136e2a-s5000-dirty` | schema 1 | only error: dirty build id | 5,167 | 4,807,929 |

The index-reference check resolves every referenced file on the 2026-12-22 build (films 84/84, neighbours 21/21,
bm25 80/80, titles 24/24, labels 84/84, poollabels 21/21) and on the s5000 build (films 512, neighbours 512, bm25
4,089), so it is not silently skipped.

## Synthetic sites (Measured)

`python3 infra/pages/synth_site.py data/site/<real> <scratch>/run3/<name> [--faithful] --check config/site.toml`

| Name | Real shape | Films / pool | bm25 fmt | Data files | Data bytes | check_site |
|---|---|---|---|---|---|---|
| f50k-new | 1ab339b2 (P2B) `--faithful` | **50,000 / 11,472** (real: 50,000 / 11,472) | 2 | 314 | 16,815,448 | ok, 0 errors |
| f50k-old | d19561ee (P2A) `--faithful` | **50,000 / 11,485** (was 49,328 / 14,746) | 1 | 289 | 15,039,029 | ok, 0 errors |
| m50k-new | 1ab339b2 shape mirror | 49,277 in films shards | - | 322 | 18,809,203 | ok, 0 errors |
| m50k-8f9 | 8f9d318f shape mirror | 49,297 | - | 322 | 18,831,813 | ok, 0 errors |

Reader check with 08's current engine (`serve.py <site> --port 8763/8764`, then
`node infra/pages/check_synth_reader.mjs http://127.0.0.1:8763/`): f50k-new **13/13 pass** (8 old flows incl.
BM25 format 2 search + 5 new labels/poollabels checks); f50k-old **8/8 pass**. Both servers were stopped.

Per-kind bytes, f50k-new vs real 1ab339b2: films 0.999, bm25 0.953, neighbours 0.944, poollabels 0.838, titles 0.662
(17 vs 25 leaves; leaves follow content), **labels 0.404** (778,334 vs 1,924,481 B): the synthetic `p` column is
always null, the real one carries 38,597 poster paths. Total 16.8 MB vs 18.9 MB real.

**Full E1 shape, P2B format (Measured, scratch only, not pushed):**
`python3 infra/pages/synth_site.py data/site/2026-12-22-1ab339b2-s50000-dirty <scratch>/run3/e1-faithful --faithful
--kind films=2048:207424611 --kind neighbours=512:0 --kind bm25=2048:0 --kind labels=2048:0 --kind poollabels=512:0
--films 1222899 --pool 280123 --check config/site.toml` (films bytes = real 50K films bytes × 2048 / 84; counts = the
2026-12-22 E1 and pool from PROJECT_STATUS). Result: 1,222,899 films / 280,123 pool, **7,562 files, 410,538,459 B,
check_site ok (0 errors)**; 446 s wall, 3.7 GB max RSS (`/usr/bin/time -l`). Per kind (files / bytes): films 2,049 /
207.6 MB, labels **2,049** / 20.0 MB, poollabels **513** / 4.4 MB, neighbours 513 / 72.6 MB, bm25 2,049 / 79.9 MB
(format 2, no docs file), titles 383 / 25.0 MB, lookup 1, audit 1.0 MB. Against 07's Estimate (≈ 443 MB, ≈ 7,807
files): labels are ≈ 27 MB lower (null `p`, see issue 1); file count is lower mainly through titles leaves.
Both are under the 700 MB / 10,000-file limits.

## Outstanding issues

1. Labels bytes in synthetic sites are ≈ 40 % of real (null `p`; synthetic data must not carry poster paths). For
   deploy-timing tests at full E1 shape this under-states the site by ≈ 28 MB (Estimate: (1,924,481 − 778,334) B ×
   2,048 / 84). Padding titles would fix the bytes but not the shape; left as is, stated here.
2. Synthetic titles leaves are fewer than real (17 vs 25 at 50K) because synthetic titles are shorter.
3. `check_synth_reader.mjs` checks labels/poollabels at data level only; the UI rows that read them are 08's and
   are covered by 08's tests, not here.
4. Real builds still fail only on the `-dirty` build id: a passing gate needs a committed, clean rebuild (owner).
5. The shape mirror (`build`, not `--faithful`) still sizes films by bytes, so its film count is approximate
   (49,277); use `--faithful` when counts matter.

## Completed / Pending / Blocked

- **Completed:** site.toml labels/poollabels allow-lists; check_site rules for labels, poollabels, bm25 format 2,
  cards absence, index references, synthetic null `p`; synth `--faithful` P2B formats with exact counts (P2A
  count-fidelity fixed) and the shape mirror for P2B; reader check extended; tests 76 / 6 / 19 / 89 pass; real
  P2B builds fail only on the dirty id; 50K faithful synthetic site passes check_site and the reader check;
  full E1-shape P2B synthetic site (7,562 files, 410.5 MB) passes check_site.
- **Pending:** 00 re-run of the suites; 09 may use `--faithful` P2B synthetic sites for the next timing run; a real
  push test of the P2B synthetic shape needs owner approval (not done).
- **Blocked:** a passing check on a real build needs a clean (committed) build id (owner approval to commit).

## Dependencies

07 (format contract backend.md §2.9; writers in `src/storyforensics/export/` used read-only by `--faithful`);
08 (`web/js/engine/store.js` `kindIndex`/`shardPath` used by the reader check). No other agent's files were edited.
