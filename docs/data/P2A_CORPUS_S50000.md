# P2A corpus `proof-s50000`: format changes from `proof-s5000`

Owner: 02. Date: 2026-12-22. Builder: `pipelines/corpus/p2a/select_e1_sample.py` (reuses
`pipelines/corpus/p1s/select_sample.py`). Output: `data/corpus/proof-s50000/` (gitignored, local only).

## What is the same
Files: `corpus.parquet`, `pairs.csv`, `genres.json`, `manifest.json`. Every `proof-s5000` column keeps its name, type
and meaning (normalisation, `text_md5`, poster rule, director rule, provenance columns). `genres.json` is
byte-identical. `pairs.csv` has the same rows and columns; only `a_in_sample`, `b_in_sample`, `both_in_sample` are
recomputed for the 50K set.

## What changed
| Column | proof-s5000 | proof-s50000 |
|---|---|---|
| `in_pool` | always true | true for 11,485 films, false for 38,515 |
| `overview` | always >= 150 chars | any length, including empty (`""`, `text_md5` = MD5 of the empty string) |
| `tier` | `dense_dna` / `dense` | also `lexical` (not in pool, `primary_reason = 6_overview_lt_150`, overview 40-149) and `none` (DA §3) |
| `sample_reason` | `pilot` / `eval_pair` / `indian_pair` / `fill` | proof-s5000 reasons kept, its `fill` renamed `s5000_fill`; new `pair_nonpool` (eval-pair members outside the pool, all in E1) and `fill` (E1 fill) |
| `stratum` | `<lang>/<genre|no_genre>` | `<pool|nonpool>/<poster|no_poster>/<ov_band>/<decade>/<lang_group>` |
| new `primary_reason` | - | pool-flag primary reason from `pool_flags.sql` (`in_pool`, `5_runtime_le_40`, ...) |
| new `in_s5000` | - | true for the 5,000 proof-slice films |
| new `ov_band` | - | `none` / `lt40` / `40_149` / `150_299` / `300p` (normalised length) |
| new `decade` | - | `lt1900`, `1900s` ... `2010s`, `2020s+` (includes 8 future-dated films), `none` |
| new `lang_group` | - | one of the top 10 `original_language` values in E1 (en es fr ja de pt zh ru it ko) or `other` |

Consumers that assumed every row is a pool film (03 dense/neighbour code, 07 exporter tier handling) must filter on
`in_pool` or `tier`. `vote_count` stays internal-only (never export).

E1 rule: `coalesce(adult,0)=0 and coalesce(video,0)=0 and trim(coalesce(title,''))<>''` = 1,219,849 films.

## `proof-s50000-2026-12-22` (snapshot 2026-12-22)
Builder: same script, seed `p2a-e1-50000`, base `proof-s5000`:
`select_e1_sample.py --out data/corpus/proof-s50000-2026-12-22` (default `--db` = current `cinematic.sqlite`).
Build id `2026-12-22-1ec7b2b5-s50000-dirty`. Same columns and types as `proof-s50000`. Differences in method, all
needed because the base is from an older snapshot (none change the 2026-12-15 output, which re-builds identically):
- Base films that left E1 are dropped and listed in `manifest.base.dropped_not_in_e1` (3 films removed from TMDB).
  Base films whose text changed are listed in `manifest.base.text_md5_changed` (9).
- Forced pair members = every eval-pair member in E1 not already in the base (`pair_nonpool`; `pair_member` if it is
  now in the pool; none are).
- `pairs.csv`: relation, tags, source_ref, remake_group kept from the base; titles, language, year, `*_in_pool`,
  `same_overview`, `overview_copy`, `overview_ratio` recomputed from the current source.
- Manifest adds `source_path`, `work_db`, `base.snapshot`. `in_s5000` still means "in the 2026-12-15 proof-s5000".
Overlap with `proof-s50000`: 49,706 films (294 differ each way). Snapshot diff: `docs/data/SNAPSHOT_2026-12-22.md`.
