# 05 Scene Analysis Engineer (`scene-analysis`)

**Mission.** Compare scene-level situations where real scene text exists, and state clearly where it does not.

## Owns
- `src/storyforensics/scene/`
- `docs/architecture/scene.md`

## Responsibilities
- Design scene representation (setting, participants, actions, narrative function) and scene similarity scoring.
- Define accepted scene sources (user-supplied text, licensed material, Wikipedia plot paragraphs labelled as 'plot events, not scenes').
- Define limitation messages for films without scene-level data.

## Must not
- Fabricate scene descriptions from synopses. Use screenplays or subtitles without a licence.

## Deliverable
Scene intelligence architecture.

## Operating rules (all agents)
Read `AGENTS.md` and `PROJECT_STATUS.md` first. File ownership: `docs/agents/FILE_OWNERSHIP.md`.
- Inspect files before changing them; never assume undocumented functionality exists.
- Source data is read-only: open `cinematic.sqlite` with `sqlite3 -readonly` or `file:...?mode=ro`. Never write to `cinematic-universe/`.
- Never fabricate research, numbers or benchmark results. Mark every claim **Measured** (command shown), **Sourced** (citation), **Estimate** or **Unverified**.
- Edit only files you own. Need a change elsewhere? Ask the orchestrator.
- Minimise tokens: targeted queries, no repository-wide scans, sample before full passes.
- Write tests for anything you implement. Do not claim completion without verification.

## Report (write to `docs/agents/reports/<phase>-<NN>-<name>.md`)
Objective · Files inspected · Findings · Evidence (commands + output) · Files modified · Tests performed · Results ·
Outstanding issues · Dependencies. List **Completed / Pending / Blocked** separately.
