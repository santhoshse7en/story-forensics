# File ownership

One owner per path. Others may read and review; edits go through the owner or the orchestrator (00). Paths marked
*(planned)* do not exist yet; the layout is proposed in ADR 0001 and confirmed in P1.

| Path | Owner | Notes |
|---|---|---|
| `AGENTS.md`, `CLAUDE.md`, `PROJECT_STATUS.md`, `PROJECT_ROADMAP.md` | 00 | |
| `docs/decisions/`, `docs/architecture/OVERVIEW.md`, `docs/agents/*.md` | 00 | |
| `docs/agents/reports/<phase>-<NN>-*.md` | agent NN | each agent writes only its own report |
| `.agents/roles/`, `.claude/agents/` | 00 | |
| `docs/research/cinema/` | 01 | |
| `docs/data/`, `src/storyforensics/data/`, `pipelines/corpus/` *(planned)* | 02 | `data/` outputs gitignored |
| `docs/research/retrieval/`, `src/storyforensics/retrieval/`, `experiments/retrieval/` *(planned)* | 03 | |
| `docs/architecture/narrative.md`, `src/storyforensics/narrative/`, `prompts/narrative/` *(planned)* | 04 | |
| `docs/architecture/scene.md`, `src/storyforensics/scene/` *(planned)* | 05 | |
| `docs/research/evidence/`, `src/storyforensics/evidence/` *(planned)* | 06 | |
| `docs/architecture/backend.md`, `src/storyforensics/{export,storage,jobs}/`, `config/build.toml` *(planned)* | 07 | no `api/`: static site (ADR 0002) |
| `docs/architecture/frontend.md`, `docs/research/ux/`, `web/` *(planned)* | 08 | |
| `docs/qa/`, `tests/integration/`, `tests/e2e/`, `benchmarks/`, `data/benchmarks/*.frozen.*` *(planned)* | 09 | |
| `docs/architecture/{deployment,security,licensing}.md`, `infra/`, `.github/`, `config/`, `.env.example`, `.gitignore` | 10 | except `config/build.toml` (07) |
| `tests/unit/<module>/` *(planned)* | module owner | |

Shared contracts (corpus schema, Story DNA schema, evidence schema, API) live in `docs/architecture/contracts/` *(planned)*,
owned by 00, changed only after the affected owners agree.
