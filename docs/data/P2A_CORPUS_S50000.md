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
