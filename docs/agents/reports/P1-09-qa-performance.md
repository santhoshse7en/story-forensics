# P1-09 qa-performance report

Date: 2026-12-22. Status: **Planned** (spec written; nothing built, frozen or run).

## Objective
Write the P1 benchmark specification, measurable acceptance criteria for P1 deliverables and the P2-P6 gates, and a
test plan outline (`docs/qa/P1_ACCEPTANCE_CRITERIA.md`).

## Files inspected (read only)
`AGENTS.md`, `PROJECT_STATUS.md`, `PROJECT_ROADMAP.md` (phase rows), `.agents/roles/09-qa-performance.md`,
`docs/decisions/0002-static-site-and-p1-scope.md`, `docs/research/cinema/P1_EVAL_PAIRS.md`,
`docs/research/retrieval/P1_MODEL_EVALUATION.md`, `experiments/retrieval/p1/results/{bm25_fullpool.json,
query_latency.json, static_sizing_stdout.txt, cosine_stats.csv}`, `docs/architecture/narrative.md` (§1.2, §2, §4-7),
`docs/data/P1_DATA_ARCHITECTURE.md` (intro, §2 open items to §5), `docs/architecture/deployment.md`,
`docs/architecture/licensing.md` (headings), `docs/agents/FILE_OWNERSHIP.md` (09 row).

## Findings
- 03's pilot (n = 27, 20,059 films) cannot rank methods: at n = 30 a Wilson 95% interval is about ±0.16.
- Supply limits the Indian strata: 132 QID-consistent Indian remake pairs in pool, 71 Indian cross-language (01).
  WP-only pairs are needed to reach 100.
- Indian influence cases are almost absent from Wikidata (1 P941 link), so influence stays descriptive.
- All overviews are English, so "cross-language" remake pairs test English text only. Real cross-language input
  needs native-checked queries.
- 03's pilot films and 01's pilot items have been seen and tuned on. They go to dev only.

## Evidence
Wilson intervals: `python3 -I -c` with the Wilson formula for n in {30, 50, 71, 100, 150, 200, 300, 400}, run
2026-12-22. Output is in spec §1.4 (e.g. n = 300, p = 0.70: 0.646-0.749).

## Files modified
- `docs/qa/P1_ACCEPTANCE_CRITERIA.md` (new)
- `docs/agents/reports/P1-09-qa-performance.md` (new)

## Tests performed
None. There is no code yet.

## Outstanding issues / dependencies
- 00/owner: accept the targets; name the reference laptop and phone; find native speakers (hi, ta, te, ml).
- 01: validate expansion samples in hash order; 06: blind 20% re-check and the 50-film Story DNA review.
- 06, 07 and 08 documents are pending. Their §2.1 rows are placeholders.
- 10: provide the allow-list in machine-readable form.

## Completed / Pending / Blocked
- Completed: the spec and this report.
- Pending: sampling script, `sfb-v1` freeze, `docs/qa/BENCHMARKS.md` hash record, integration and e2e harnesses.
- Blocked: none. Benchmark freezing waits for 01/06 validation.
