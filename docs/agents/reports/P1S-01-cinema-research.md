# P1S-01 cinema-research: copied-overview pairs (X31)

Date: 2026-12-22. Owner: 01. Status: **Implemented** in docs (not committed; not independently re-checked).

## Objective
Decide how X31 (Chhello Divas 369865 → Days of Tafree 496635) is handled, after 02 found identical overviews
(`P1S-02-dataset-intelligence.md`, problem 1), and add a general rule to the evaluation protocol.

## Files inspected
`.agents/roles/01-cinema-research.md`, `docs/research/cinema/P1_EVAL_PAIRS.md`,
`docs/agents/reports/P1S-02-dataset-intelligence.md`, `pipelines/corpus/p1s/select_sample.py` (`norm()`,
`same_overview`), `data/corpus/proof-s5000/pairs.csv` (179 pairs), source DB (read-only).

## Decision
- X31 stays a remake candidate (the WD P144 link is unchanged). Tag `identical_overview`. Excluded from recall.
- New §1 rule 6: a pair is **identical_overview** if `md5(n(a)) == md5(n(b))` (same `text_md5`, 02's `norm()`), or
  **near_identical_overview** if `difflib.SequenceMatcher(None, l(a), l(b), autojunk=False).ratio() >= 0.90`, where
  `l` = `n` + NFKC + casefold + punctuation to space + collapse whitespace. Either tag: keep the relation (still a
  positive for chains and rule 2), drop the pair from Recall@k / MRR / false-positive rate, report it in a separate
  "copied overview" stratum. A copied-overview hard negative is invalid and must be replaced.

## Findings
| Item | Value | Label |
|---|---|---|
| X31 overviews | identical, 224 chars each, both begin "The movie revolves around the lives of eight friends…" | Measured |
| Pairs with identical overview (normalised md5), of 179 in `pairs.csv` | 1 (X31); matches 02's `same_overview` | Measured |
| Pairs with near-identical overview (ratio ≥ 0.90, not identical) | 1: *Shall We Dance?* 11239 (ja 1996) → 4380 (en 2004), ratio 0.973; only "accountant" vs "estate lawyer" differ | Measured |
| Next-highest ratios | 0.715 (Devdas same-source 848451/320262), 0.592, 0.590, 0.580 | Measured |
| Copied overviews in the wider WD expansion (1,455 remake-type links) | 5 identical (from P1, not re-run) | Measured (P1) |

The 0.90 threshold sits in a clear gap in this set; it is not tuned on a larger set (**Unverified**).
11239 → 4380 is an 03 pilot positive, so pilot recall numbers so far include one easy copied pair (**Estimate** of
effect: one of 27 pairs).

## Evidence
```bash
sqlite3 -readonly "file:.../cinematic.sqlite?mode=ro" \
  "select tmdb_id,title,length(overview),substr(overview,1,60) from movies where tmdb_id in (369865,496635);"
# 369865|Chhello Divas|224|The movie revolves around the lives of eight friends and the
# 496635|Days of Tafree|224|The movie revolves around the lives of eight friends and the
python3 -I scratchpad/dup.py data/corpus/proof-s5000/pairs.csv   # read-only; n(), l(), ratio as in §1 rule 6
# 179 pairs; exact: X31 only; near: 11239->4380 (0.973); top ratios 1.0, 0.973, 0.715, 0.592, 0.59, 0.58
```
The script lives in the session scratchpad only (not committed).

## Files modified
`docs/research/cinema/P1_EVAL_PAIRS.md`: §0 summary bullet, §1 rule 6 with criterion, §5 new row (11239 → 4380),
§6b X31 note, §6a caveat 3 points to rule 6, §7 command note.

## Tests performed
Criterion run on all 179 pairs; exact result cross-checked against 02's `same_overview` column (agree: 1 pair).

## Completed / Pending / Blocked
- **Completed:** X31 decision; rule 6 written; counts on all 179 encoded pairs.
- **Pending:** 02 to add the tags to `eval_pairs.py` / a `near_identical_overview` column in `pairs.csv` (02 owns
  it); 03 to drop 11239 → 4380 from pilot recall or report it separately; 09 to apply rule 6 and re-check the
  threshold when freezing `sfb-v1`; independent re-check by 00/09.
- **Blocked:** nothing.

## Dependencies
02 (`pipelines/corpus/p1s/eval_pairs.py`, `pairs.csv`), 03 (pilot recall), 09 (`sfb-v1` scoring).
