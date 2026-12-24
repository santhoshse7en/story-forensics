# Story Forensics

**Find films that tell a similar story, and see the evidence.**

Story Forensics is a cinema research tool. It looks for narrative similarity, plot parallels and possible creative
influence across the TMDB film catalogue. For every match it shows, with quoted synopsis text, why two films are
similar and where they differ.

It reports evidence. It never declares plagiarism, copying or proven inspiration.

> **Status: in development.** Phase P2A (a 50,000-film engineering proof) is done and waiting for owner review.
> Nothing is publicly launched. Current state: [`PROJECT_STATUS.md`](PROJECT_STATUS.md). Phases:
> [`PROJECT_ROADMAP.md`](PROJECT_ROADMAP.md).

## What it does

- **Films like this film.** Pick a film by title and get a ranked list of up to 50 films with similar stories,
  precomputed offline from a hybrid of BM25 and Qwen3-Embedding-0.6B.
- **Synopsis search.** Type a story in your own words. BM25 keyword search runs in your browser and shows which words
  matched.
- **Honest labels.** Results use fixed evidence labels: strong narrative similarity, possible creative influence,
  structural similarity, shared cinematic trope, scene resemblance, superficial resemblance, insufficient evidence.
- **Stated limits.** The catalogue has no scene text, so scene comparison only works on text the visitor pastes.
  Semantic similarity is never presented as proof of influence.

Planned (not on the site yet): Story DNA comparison reports (premise, characters, conflicts, turning points) and
opt-in dense search with a browser-side model.

## How it works

Two systems that never talk to each other at runtime:

```
OFFLINE FACTORY (local machine)                    PUBLIC SITE (GitHub Pages, static, no backend)
──────────────────────────────                     ──────────────────────────────────────────────
TMDB snapshot (read-only SQLite)                   web/  plain ES modules, no framework, no build step
  -> corpus: films only, exclusion reasons kept    data/manifest.json + hashed, gzipped shards
  -> Qwen3 vectors -> k=50 neighbour lists         Web Worker in the visitor's browser:
  -> BM25 index (term shards)                        - films like film X (precomputed lists)
  -> export + validate (allow-list, hashes)          - synopsis search (BM25 shards)
  -> site build under data/site/<build_id>/          - posters hot-linked from image.tmdb.org
```

- The site runs entirely from static files. It calls no server we run.
- All heavy work (embeddings, indexes, extraction) runs offline on local models. The catalogue is never sent to a
  paid API.
- Deploys use two branches: `main` holds source only; a deploy branch holds only the built site
  ([ADR 0005](docs/decisions/0005-two-branch-deploy.md)).

Full design: [`docs/architecture/OVERVIEW.md`](docs/architecture/OVERVIEW.md).

## Data and licensing

- Source: a private TMDB snapshot (2026-12-15) with 1,287,230 films and 239,025 TV shows. Only films are used.
- The comparison pool is narrative films with a usable synopsis (about 280,000 films). The explorable set is all
  non-adult, non-video, titled films: 1,219,849.
- **No catalogue data is in this repository.** `data/` and `models/` are git-ignored. The repository holds only
  small test fixtures and evaluation results (TMDB ids, some film titles and years, and short synopsis excerpts
  quoted in docs and tests). TMDB data is not for redistribution, and IMDb ratings are non-commercial only.
- No full-catalogue public deploy will happen before the TMDB licensing assessment is approved
  ([`docs/architecture/licensing.md`](docs/architecture/licensing.md)).

This product uses the TMDB API but is not endorsed or certified by TMDB.

## Licence

The code and documentation in this repository are under the [MIT License](LICENSE). It does not cover:

- the fonts in `web/fonts/`, which are under the SIL Open Font License (the `OFL-*.txt` files next to them);
- TMDB data, posters or anything derived from them, which stay under TMDB's terms;
- model weights, which keep their own licences.

## Repository layout

| Path | Contents |
|---|---|
| `web/` | Static site: UI (`web/ui/`), search engine and Worker (`web/js/`), styles, self-hosted OFL fonts |
| `src/storyforensics/export/` | Export pipeline: build, validate, promote, measure static shards |
| `pipelines/corpus/` | Corpus and sample selection scripts per phase |
| `experiments/retrieval/` | Retrieval experiments: embeddings, BM25, neighbour lists, pair checks |
| `prompts/narrative/` | Story DNA extraction prompts |
| `infra/pages/` | Site assembly, pre-deploy checker, local server, publish / rollback / squash scripts |
| `config/site.toml` | Allow-list of what may ship in a site build |
| `tests/` | Unit (export), integration (published-tree scan) and end-to-end browser tests |
| `docs/architecture/` | System design: backend, frontend, deployment, licensing, narrative, scene |
| `docs/decisions/` | Architecture decision records (ADRs) |
| `docs/research/`, `docs/data/`, `docs/qa/` | Research specs, data audits, acceptance results |
| `docs/agents/` | Agent reports and file ownership |

## Getting started

### Requirements

- Python 3.14. The infra scripts use only the standard library. The export pipeline and its tests also need `pandas`
  and `pyarrow` (the project uses the venv at `../cinematic-universe/.venv-embed/`).
- Node.js (web tests)
- A local copy of the source data at `../cinematic-universe/data/` (not distributed; see above)

### Build a site from a corpus sample

```bash
PYTHONPATH=src ../cinematic-universe/.venv-embed/bin/python -m storyforensics.export all --slice proof-s5000 --allow-test
```

This exports, validates and promotes a build into `data/site/<build_id>/`. Use `--slice proof-s50000` for the
50,000-film proof.

### Assemble and serve it locally

```bash
infra/pages/assemble.sh web data/site/<build_id> data/_site_local --noindex
```

```bash
python3 infra/pages/serve.py data/_site_local --port 8731
```

Then open <http://localhost:8731>. `.claude/launch.json` has the same configurations for the desktop preview.

### Run the tests

```bash
node web/test/run.mjs
```

```bash
node --test web/ui/test/ui.test.mjs
```

```bash
node --test web/ui/test/robust.test.mjs
```

```bash
node --test web/ui/test/early.test.mjs
```

```bash
python3 -m unittest infra/pages/test_check_site.py infra/pages/test_serve.py infra/pages/test_synth_site.py
```

```bash
PYTHONPATH=src ../cinematic-universe/.venv-embed/bin/python -m unittest tests/unit/export/test_export.py
```

Check a site tree before any deploy:

```bash
python3 infra/pages/check_site.py data/_site_local
```

## How the project is run

Work is split between one orchestrator and ten specialist agents (research, data, retrieval, narrative, scene,
evidence, backend, frontend, QA, devops). Roles, rules and file ownership are in [`AGENTS.md`](AGENTS.md) and
[`docs/agents/FILE_OWNERSHIP.md`](docs/agents/FILE_OWNERSHIP.md).

Every claim in the docs carries a label: **Measured** (command shown), **Sourced** (citation), **Estimate** or
**Unverified**. A result counts as done only after an independent re-check.

## Product principles

- Every comparison says why two films are similar **and** where they differ, with quoted source text.
- Shared tropes are kept apart from distinctive overlap.
- Semantic similarity is not evidence of influence. "Not in source" is not a difference.
- No scene descriptions are invented from synopses.
- Offline preprocessing, local models, cached embeddings, incremental indexing.
