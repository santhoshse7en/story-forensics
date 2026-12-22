# P1S-07 backend-architect: proof-slice export (S8 export, S9 validate, S10 promote)

Owner: 07. Date: 2026-12-22. Branch: `p1-proof-slice` (worktree, nothing committed).
Labels: **Measured** (command below), **Sourced** (citation), **Estimate**, **Unverified**.

## Objective

Turn 02's 5,000-film corpus and 03's BM25 index and neighbour lists into the static data tree of `backend.md` §2.
Validate it (§3), promote it to `data/site/<build_id>/`, and prove the binary layout with a Python reader.

## Files inspected

`.agents/roles/07-backend-architect.md`, `AGENTS.md`, `PROJECT_STATUS.md`, `docs/decisions/0003-static-data-contract.md`,
`docs/architecture/backend.md` §0-§5, `docs/agents/FILE_OWNERSHIP.md` (07 row), reports `P1S-02`, `P1S-03`, `P1S-10`,
`config/site.toml` (read only), `infra/pages/check_site.py` and `assemble.sh` (read only, run),
`pipelines/corpus/p1s/select_sample.py` (build id lines only), `experiments/retrieval/p1s/selftest.py` and
`p1s_lib.py` (avgdl lines only), the golden files in `experiments/retrieval/p1s/golden/`, and the inputs:
`data/corpus/proof-s5000/{corpus.parquet, genres.json, manifest.json}`, `data/index/proof-s5000/{neighbours.parquet,
neighbours.json, bm25/*}`, `data/cache/embed/10eadc5018d5/meta.json`.

## Files written

| Path | What |
|---|---|
| `src/storyforensics/export/binfmt.py` | SFD1 header, LEB128, writers and reference readers for kinds 1-3 |
| `src/storyforensics/export/jsonfmt.py` | canonical JSON, deterministic gzip, hashes, shard keys, overview cut |
| `src/storyforensics/export/build.py` | S8: build id, inputs, all kinds, kind indexes, audit, manifest |
| `src/storyforensics/export/validate.py` | S9: 36 checks (below), E9 re-export |
| `src/storyforensics/export/promote.py` | S10: refuses failed/changed/test builds unless `--allow-test` |
| `src/storyforensics/export/reader.py` | reference reader over the published tree (film, neighbours, BM25 search) |
| `src/storyforensics/export/measure.py` | byte accounting |
| `src/storyforensics/export/__main__.py`, `__init__.py` | CLI |
| `tests/unit/export/test_export.py` | 13 unit tests |
| `docs/architecture/backend.md` | status line; new §2.7 "As implemented" (11 points). No other line changed |
| `data/site/2026-12-15-972370d8-s5000-dirty/` | promoted tree (gitignored) |
| `data/runs/2026-12-15-972370d8-s5000-dirty/{s0.json, validate.json}` | run records (gitignored) |

`src/storyforensics/` has no `__init__.py` (namespace package); I did not create files outside `export/`.
Nothing under `cinematic-universe/` was written. No install, download, commit or push.

## Commands

From the worktree root. `PY=cinematic-universe/.venv-embed/bin/python` (Python 3.14.3, pandas 3.1.1, pyarrow 26.0.1).

```sh
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src
time $PY -m storyforensics.export all --slice proof-s5000 --allow-test   # S8 -> S9 (+E9) -> S10; 8.4 s wall
$PY -m storyforensics.export measure                                     # byte table below
$PY -m unittest tests/unit/export/test_export.py -v                     # Ran 13 tests ... OK
bash infra/pages/assemble.sh <stub web> data/site/<build_id> <scratch>/_site --noindex
$PY infra/pages/check_site.py <scratch>/_site --config config/site.toml --mode test
```

## Results

**Build id** `2026-12-15-972370d8-s5000-dirty`. **Site path**
`data/site/2026-12-15-972370d8-s5000-dirty/` (maps to `_site/data/`). `h8` = sha256 over canonical JSON of
`source_fp` (02's snapshot, built_utc, size, mtime), code commit `b30306c`, `embed_fp`, `nb_fp`, `dna_fp` null,
`ev_fp` null, `export_fp` (schema, format versions, `config/site.toml` sha256), and the sample seed and n (§1.3).

### Per kind (Measured, `measure`)

| Kind | Files | Stored bytes | Raw bytes | Notes |
|---|---|---|---|---|
| films | 513 | 1,305,920 | 2,465,845 | 512 shards (none empty) + index 9,897 B |
| neighbours | 513 | 1,287,733 | 1,563,289 | 512 shards (none empty) + index 10,097 B; src byte present, header flag bit 0 set |
| bm25 | 4,091 | 813,651 | 810,424 | 4,089 term shards + docs 19,647 B + index 78,735 B; 7 empty shards (no file, `null` hash) |
| cards | 1 | 78,385 | 190,233 | columnar, gzip |
| lookup | 1 | 308 | 308 | genres, plain |
| builds (audit) | 1 | 700,109 | 700,109 | largest file; never fetched by the browser |
| manifest | 1 | 1,890 | 1,890 | plain |
| **Total** | **5,121** | **4,187,996** | **5,732,098** | |

- Largest file: the audit file, 700,109 B. Largest shard well below the 25 MB ceiling.
- BM25 stored > raw: term shards are tiny at N = 5,000 (median 156 B stored), so the gzip header outweighs the
  saving. At full pool shards are bigger (median 3.2 KB, SA §2); the effect should vanish (**Estimate**).
- Disk use is 21,480 KiB (`assemble.sh` output) because of 4 KiB blocks; the Pages limit counts bytes (Unverified).

### Request costs (Measured, `measure`)

| Case | Files | Stored bytes | What |
|---|---|---|---|
| Cold first film page (Jaws, 578) | 7 | 105,336 | manifest, films index, neighbours index, cards, genres, one films shard, one neighbours shard |
| films + neighbours shard pair, over all 512 shards | 2 | median 4,921, max 10,013 | |
| 3-term BM25 query "shark beach town" | 5 | 99,338 | bm25 index 78,735 + docs 19,647 + 3 term shards 956 |
| BM25 term shard | 1 | median 156, max 946 | |

The BM25 kind index (4,096 hashes + stopwords) is 79 % of a first query. §2.3 estimated ~78 KB; that holds.
Cards (78 KB here) is also needed to show result titles; it is shared with the film page and cached.

### Overview cut (Measured)

586 of 5,000 overviews are over 600 code points and were cut, all at a space (0 hard cuts). Cut length
min / median / max 586 / 597 / 600; at most 402 characters dropped. No Story DNA in this slice, so no spans dropped.

### S9 validation (Measured: `all` output, `data/runs/<build_id>/validate.json`)

36 / 36 checks pass: E6 denied types; E10 per-file, total (4.19 MB vs 50 MB test ceiling), file-count guard;
E7 audit sha256, audit = files on disk, bytes + sha256, name hash = content hash, totals, every referenced file
exists, no unreferenced file; E1 films/cards keys on 10's allow-list, `fields_published` = keys written; E2/E3 no
denied key, no `tt` id string, no `vote_count`/`imdb` bytes in any decompressed file; E4 `x` ≤ 600 and a prefix of
the overview, cut count recorded; E8 full round trip (all films, cards, all 5,000 neighbour lists, docs, all 26,465
terms / 160,142 postings) equal to 02's and 03's parquet; I5 every published film has exactly 50 neighbours, no self,
all ids published; I4 N and postings totals; empty BM25 shards; avgdl; G1 03's 10 golden queries; E11 public false;
E12 embedder revision pinned (40 hex), dirty waived only because `test_only`; counts (dna 0, pairs 0).
The validator reads the allow-list and deny lists from `config/site.toml` itself (E1).

A tamper test (unit test) adds `vote_count` to one films record in a copy: E7, E1 and E2/E3 fail as expected.

### Determinism, E9 (Measured)

- In S9: a full second export from the same inputs, all 5,121 files compared by sha256: 0 differences.
- Across processes: a fresh `build` run, then `diff` of `shasum -a 256` lists for the staging and site trees:
  identical.

### Reader round trip (Measured, unit tests)

- Neighbours: `Site.neighbours()` (directory binary search) for 578, 13, 77 equals 03's parquet
  `(neighbour_id, score_u8, src)` in rank order; a whole shard decodes to exactly the films with `id mod 512` = shard.
- BM25: postings for `shark`, `memory`, `wife`, `village` equal `postings.parquet` and `df` equals `terms.parquet`;
  an unknown term returns nothing.
- Golden: all 10 queries in `bm25_proof_s5000.json` re-scored **from the exported shards only**: same top 5,
  scores within 1e-6, same `n_scored`, same 6th score; the two empty queries return nothing. The reader's
  tokenizer passes all 18 cases of `tokenizer_v1.json`.

### check_site.py (10's gate, Measured)

Run on `_site` assembled from a stub `index.html` (noindex meta; written in my scratch dir only for this check,
08's `web/` does not exist yet) plus the promoted tree, `--mode test`: **exit 1, one error**:
`build_id missing or dirty: '2026-12-15-972370d8-s5000-dirty'`. All other checks pass (5,123 files,
4,188,150 bytes). The error is correct: the tree is dirty because nothing is committed.

## Deviations and precisions 08 must know (now `backend.md` §2.7)

1. Optional film keys are **omitted**, not null: `ot` (also when equal to `t`), `y`, `g`, `rt`, `d`. Always present:
   `id, t, l, x, m, tr`. `cards.y` holds `null` for unknown years. `m` hashes the full overview, not `x`.
2. `x` is cut with nothing appended. There is no "was cut" key (not on the allow-list). If 08 wants an ellipsis it
   needs a new allow-listed key (10 + licensing) or a heuristic.
3. Neighbours directory offsets are absolute from the start of the uncompressed file.
4. BM25 postings: first gap = doc id; next gaps = difference.
5. Empty shard: no file, `null` in `hashes`. Do not fetch; treat the term as absent. Kind indexes carry `pattern`.
6. BM25 index carries `docs` (path relative to `data/`), `total_dl`, unrounded `avgdl`, `stopwords`, `terms`,
   `postings`. Neighbours index carries `k`, `src_present`, `fusion`, `nb_fp`, `src_bits`.
7. `lookup` is a manifest kind with key `genres` (not `file`).
8. `dna` and `pairs` are **left out** of `manifest.kinds` (counts 0). A missing kind means "not in this build".
9. Manifest extras: `dirty`, `test_only`, `test_only_reasons`, `inputs`, `pipelines.nb_fp`, `pipelines.embed_fp`,
   `counts.overview_cut`; unused models `null`.
10. The audit file does not list itself (it cannot contain its own hash). `manifest.totals` = all files except
    `manifest.json`.

## Problems 00 must know

1. **Sample/dirty conflict (as 10 noted).** §1.3 says sample builds are never deployed and S10 refuses dirty builds.
   I added `--allow-test`: S10 promotes only if validation passed, the staging manifest is unchanged since
   validation, and the manifest has `test_only: true` and `public: false`. No ADR changed. 10's `check_site.py`
   still rejects any `-dirty` id, even in test mode. To deploy the proof slice: commit the p1s and export code
   (owner approval), rebuild (02, 03, 07), and the id loses `-dirty`. Or 10 relaxes the rule in test mode.
2. **Two build ids.** 02's corpus id `2026-12-15-52a43b31-s5000-dirty` uses its own recipe (source, git, script,
   seed, n). The export id follows §1.3, so it differs. The manifest records 02's id in `inputs.corpus_build_id`.
3. **Dirty ids do not track code edits.** `h8` uses HEAD; two dirty exports from different uncommitted code share an
   id. Acceptable for local preview only; one more reason to deploy clean builds only.
4. **gzip bytes depend on the zlib build.** Determinism is shown on one machine and one Python. Another zlib may
   change stored bytes and hashes (Unverified). Fine for content hashing; matters if two machines build.
5. File count 5,121 at 5,000 films; 4,089 of them are BM25 shards of median 156 B. Full pool: ~6,170 (§2.4
   Estimate). Deploy time with that many files is still Unverified.
6. `config/site.toml` has everything the exporter needs. It has no keys for kind indexes or `lookup`; those get the
   deny checks only, which is enough for this slice.

## What I did not check

- Any JS reader, `DecompressionStream`, or how Pages serves `.json.gz` (08, 10, 09).
- Grapheme clusters at the cut: all 586 cuts were at spaces here; a hard cut could split a combining sequence.
- E8 for films compares against my own record builder; independent spot checks against the raw corpus cover 3
  films plus the longest overview only.
- I1-I3, I6, I7, E5 (not applicable or owned by 02/03; no DNA, pairs or Wikipedia text).
- `check_site.py --mode public` (the build is test-only by design).
- Full-pool sizes and timings: the numbers above are for 5,000 films only.

## Completed / Pending / Blocked

- **Completed:** S8 export, S9 validation (36/36), S10 promote with test-only guard, reference reader, unit tests
  (13/13), measurements, `backend.md` §2.7.
- **Pending:** 08 reading the real tree; 00 decision on the dirty/sample deploy rule; a clean rebuild after a commit;
  00 to update `FILE_OWNERSHIP.md` / roles (`export/` replaces `api/`, ADR 0003) if not done; 09 to adopt the golden
  check and the tamper test.
- **Blocked:** a passing `check_site.py` run needs a clean (committed) build: owner approval to commit.

## Dependencies

02 corpus and genres; 03 BM25 parquet, neighbours, `neighbours.json`, embed `meta.json`, golden files; 10
`config/site.toml` and `check_site.py`. Any input change: rerun `python -m storyforensics.export all --allow-test`.

## Addendum: posters and "explore all films" sizing (2026-12-22)

Owner decisions relayed by 00: posters hot-linked from `image.tmdb.org`, never rehosted; visitors explore all films,
lazy-loaded.

### Task 1: poster key `p` in a new build

- 10 added `p` to `config/site.toml` `[fields] films` and `[validate] film_p_pattern = '^/[A-Za-z0-9_-]{1,64}\.(jpg|png)$'`
  before I started (read, not edited). The exporter and S9 read that pattern from the file. 02's own pattern is
  looser (`jpeg|webp|svg`); 10's stricter one governs. A path that fails it would be dropped and counted; none did.
- `p` = the TMDB file name only, omitted when null. 08 builds `https://image.tmdb.org/t/p/{size}{p}`.
- **Films `format_version` 1 -> 2.** backend.md 2.6 says a new optional JSON key bumps the kind's format version.
  Readers reject a higher version than they know, so 08 must accept films format 2. schema_version stays 1.
- New S9 checks: P1 (every `p` matches the pattern, no `//` or `:`), P2 (`p` equals the corpus path, every valid
  path published, counts agree). The raw-byte check now looks for `"vote_count"` and `"imdb` with quotes, because
  random base62 poster names can contain `imdb`. The first run failed E2/E3 on my own count key `posters` (denied
  pattern `^poster`); renamed to `films_with_p`. The validator caught it.
- Input: 02's regenerated corpus (`corpus_build_id` 2026-12-15-a271380c-s5000-dirty).
- **New build `2026-12-15-fbdc9429-s5000-dirty`**, at `data/site/2026-12-15-fbdc9429-s5000-dirty/`.
  The old `data/site/2026-12-15-972370d8-s5000-dirty/` was not touched: re-hashed after the run, 5,121 files,
  0 mismatches against its audit (**Measured**).

Per-kind delta, old -> new (**Measured**, `python -m storyforensics.export measure`):

| Kind | Stored bytes | Raw bytes | Files |
|---|---|---|---|
| films | 1,305,920 -> 1,439,441 (+133,521) | 2,465,845 -> 2,644,784 (+178,939) | 513 (same) |
| builds (audit) | 700,109 -> 700,112 (+3) | same | 1 |
| manifest | 1,890 -> 1,914 (+24) | same | 1 |
| neighbours, bm25, cards, lookup | unchanged (byte-identical sizes) | | |
| **Total** | 4,187,996 -> 4,321,544 (+133,548) | 5,732,098 -> 5,911,064 | 5,121 |

4,589 films carry `p` (+29.1 B gzip per poster at ~10-film shards). Cold first film page (578): 105,709 B
(+373). Films + neighbours shard pair: median 5,169.5, max 10,525 B. BM25 query unchanged (99,338 B).

Checks (**Measured**): S9 38 / 38 pass (36 before + P1, P2), including E9 (full re-export, all 5,121 files
identical). Unit tests 13 / 13 pass (the slice tests now pick the site of the current build id, check `p` against
the corpus, check that null posters have no `p`, check films format 2). `check_site.py --mode test` on the new
tree (stub `index.html` with noindex, no-referrer and an `img-src 'self' https://image.tmdb.org` CSP, in my scratch
dir): exit 1, one error, `build_id missing or dirty`, 0 warnings. Same and expected as before.

### Task 2: sizing for "explore all films" (design only, `backend.md` section 6)

Proposal: two tiers. Every explorable film gets a films record (with `p`, `x` cut at 600 where an overview exists),
a title-search entry and browse entries. Only pool films get neighbours, BM25, DNA and pairs. Films move to
`tmdb_id mod 2048` (needs schema 2 + ADR). Title search = hashed 3-char-prefix buckets (2,048) carrying `id,t,y,l`.
Browse = precomputed ordered pages of 1,000 (`id,t,y,l,p` columnar). Per-film bytes are measured on this export;
catalogue counts are a read-only aggregate on `movies` + 02's `fr` (`?mode=ro`, 2.2 s); totals are **Estimate**.

| Kind (E1: 1,219,849 films) | Bytes | Files |
|---|---|---|
| films (pool 66.4 MB + non-pool 145.8 MB) | 212.2 MB | 2,049 |
| neighbours (pool) | 72.0 MB | 513 |
| bm25 S = 4,096 (pool) | 19.1 MB | 4,098 |
| pool cards | 4.4 MB | 1 |
| title search | 57.8 MB | ~2,250 |
| browse B-min (year order) | 45.7 MB | ~1,221 |
| browse B-full (+ genre, + language) | 144.1 MB | ~4,050 |
| audit, indexes, lookup | ~2 MB | ~10 |
| **Total B-min / B-full** | **≈ 413 / 511 MB** | **≈ 10,140 / 12,970** |
| + DNA, pairs, vectors later | + ≈ 154 MB | + ~1,030 |

- Bytes fit 700 MB and 1 GB in every variant; B-full with every later kind is ≈ 666 MB (thin headroom).
- File counts exceed the 10,000 guard. B-min with BM25 S = 1,024 is ≈ 7,070 files.
- First visit (landing) ≈ 62 KB of our data; first title keystroke ≈ 50-90 KB; non-pool film page ≈ 125-150 KB;
  cold pool film page ≈ 4.7 MB, of which 4.4 MB is the pool cards file (C12 still open). Poster bytes come from
  TMDB and are not counted (Unverified size).
- New finding: neighbours cost 257.5 B/film as exported (with `src`), not 154.7 B (SA §1). Full-pool neighbours are
  ≈ 72 MB, not the 43 MB in backend.md 2.4.
- Ordering: ordering by popularity or votes publishes their rank order (not the values). Selecting a "popular"
  subset leaks membership above a threshold. Default proposal: order by published fields only. 10 decides whether a
  rank order is allowed.

### Not checked (addendum)

- Title-search bucket sizes after the 4-char split rule: modelled from prefix counts, not built.
- Non-pool per-film bytes: base bytes measured on pool films (more directors and genres), so likely an upper bound.
  Non-pool overviews were measured as trimmed raw text, not 02's normalised text.
- Deploy limits for ~10,000+ files, Pages handling of gzip, poster image sizes.

### Addendum status

- **Completed:** `p` exported and validated in a new build; old build untouched; sizing proposal in backend.md §6.
- **Pending:** 08 accepts films format 2; 00/owner pick the explorable set and B-min/B-full; ADR for films
  `mod 2048`; 10 on rank-order leakage and overviews for non-pool films; 02 normalised text for non-pool films.
- **Blocked:** a passing `check_site.py` run still needs a clean (committed) build.

Files changed in this addendum: `src/storyforensics/export/{build,validate}.py`, `tests/unit/export/test_export.py`,
`docs/architecture/backend.md` (§2.7 point 12, §5 point 8, new §6), this report.
