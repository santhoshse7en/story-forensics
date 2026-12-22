# P1 report: 04 narrative-intelligence

Date: 2026-12-22. Status: spec **Planned**, sample run done, nothing committed.

## Objective
Write the Story DNA specification: schema, offline extraction with `qwen2.5:7b`, comparison design, static export,
throughput. Test the extraction prompt on at most 10 pilot films.

## Files inspected
`AGENTS.md`, `PROJECT_STATUS.md`, `.agents/roles/04-narrative-intelligence.md`,
`docs/decisions/0002-static-site-and-p1-scope.md`, `docs/research/cinema/P0_RESEARCH_SPEC.md`,
`docs/research/evidence/P0_EVIDENCE_FRAMEWORK.md`, `docs/data/P0_DATASET_AUDIT.md` (§2, §5, §7 via grep),
`docs/architecture/P0_INFRA_ASSESSMENT.md` (§4 via grep), `docs/agents/FILE_OWNERSHIP.md`,
`experiments/retrieval/p0/pilot_pairs.py`, `.gitignore`.

## Files modified (all new)
- `docs/architecture/narrative.md`: the spec.
- `prompts/narrative/story_dna_v1.md`: system prompt, user template, JSON schema, changelog.
- `data/p1/story_dna_sample/` (gitignored): `run_sample.py`, `raw/*.json` (10 Ollama responses), `dna/*.json`
  (stored form with spans), `runs.jsonl` (timings), `review.json` (per-element verdicts).
- This report.

## Findings (details in `narrative.md` §2.2)
All findings below are **Measured** on n = 10 films / 78 elements, with one non-blind reader:
- Valid JSON 10/10. Warm latency mean 12.4 s, median 12.4 s (n = 9). Cold first call 10.8 s. Output 556 tokens
  mean, at ~48 tok/s.
- 9/78 elements had an unsupported main claim. The span check rejected 5 of them; 4 passed it. A further 15 of the
  70 kept elements carry an unsupported detail (role, `norm` label, weak span).
- 0/10 invented resolutions.
- Recall is poor: premise 0/10, central conflict 1/10, inciting incident 1/10.
- Verdict: v1 is not ready for batch runs. The v2 plan and an acceptance gate are in §2.3.

## Evidence (commands)
- Pool eligibility and overview lengths of the pilot films: `sqlite3 -readonly .../cinematic.sqlite "SELECT ... WHERE tmdb_id IN (...) AND runtime>40 AND coalesce(adult,0)=0 AND NOT EXISTS(... genre_id=99)"`.
- Model check: `curl -s http://127.0.0.1:11434/api/tags` returned `qwen2.5:7b 845dbda0ea48 Q4_K_M`;
  `/api/version` returned 0.32.3; `/api/ps` was empty before the run (cold start).
- Extraction: `python3 -I data/p1/story_dna_sample/run_sample.py` took 2:02.89 wall in total. Per-film rows are in `runs.jsonl`.
- Stats: a Python one-liner over `review.json` and `runs.jsonl` returned
  `verdicts {'S': 51, 'U': 4, 'P': 15, 'R(U)': 5, 'R(S)': 3} n 78`; warm mean 12.43, median 12.45, min 9.193,
  max 15.865; tok/s 47.4-48.6; matches `exact 68, casefold 2, missing 8`.
- Phrase df (pool ≥ 150 chars, n = 305,122): the query is in `narrative.md` §3.5. It returned
  `305122|4|450|296|1184|392|6|6901|676|58|4490`.
- Export sizes: a Python script over `dna/*.json` measured stored 2,308 B/film (398 gzip), compact with concept ids
  236 B/film (80 gzip), and quotes 556 B vs overview 299 B per film (ratio 1.86).

## Tests performed
- `run_sample.py --validate` re-derives spans from saved raw outputs and gives counts identical to the live run.
- Span locator and attach checks (exact, ambiguous, casefold, missing, empty, `null` quote, normalisation, dangling
  id, unsupported resolution rejected): all pass. These are ad hoc asserts, not a committed test file.

## Outstanding issues
- The runner lives in a gitignored directory. It should move to `src/storyforensics/narrative/` with unit tests.
- The runner flags dangling ids but does not drop them yet.
- The review was done by one reader, not blind.
- GPU contention with 03 during the run was not measured.

## Dependencies
02 (corpus flags, `overview_norm`), 03 (neighbour k, concept-clustering embedder), 06 (blind re-check, `tropes.yaml`,
browser-mode label rule), 07/08 (shards), 09 (benchmark, baselines), 10 (licence decision on publishing overviews and
paraphrases; asset budget), owner (approval of any batch beyond samples).

## Completed / Pending / Blocked
See the final hand-off message (same content).
