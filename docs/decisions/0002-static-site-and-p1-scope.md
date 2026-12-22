# ADR 0002: Static GitHub Pages site, offline intelligence factory, P1 scope

Status: **Accepted** (2026-12-22, owner decision recorded by 00). Supersedes the "local-first backend" assumption in
ADR 0001 and role 07. The repository layout in ADR 0001 stays proposed until P1 closes.

## Context
P0 closed with eight open owner decisions (`docs/agents/reports/P0-00-chief-orchestrator.md`). The owner answered
them on 2026-12-22 and set the hosting model.

## Decision

### Owner decisions
| # | Question | Decision |
|---|---|---|
| 1 | TV in scope? | No. Movies only for V1. |
| 2 | `video = 1` films, extras, non-narrative entries | Excluded from the comparison pool. Records and exclusion reasons kept for audit. |
| 3 | English Wikipedia as second text source | Conditional. Licensing (CC BY-SA attribution, share-alike) assessed and documented first. No dump download until then. |
| 4 | Model downloads | Approved for benchmarking: Qwen3-Embedding-0.6B and Qwen3-Reranker-0.6B. Not adopted until they win on measured results. |
| 5 | Local LLM | Qwen2.5-7B-Instruct (`qwen2.5:7b`, Ollama, installed) for offline Story DNA extraction. |
| 6 | Private or public | Public website, static hosting on GitHub Pages. |
| 7 | Name | **Story Forensics**, final. "CineTrace" appears only in historical references. |
| 8 | Pilot pairs | Validate each pair (evidence source, relation, expected and actual retrieval, limits) before any benchmark use. A remake found is not proof of detecting influence. |

Also in scope: Indian and international cinema. No mandatory paid APIs or subscriptions.

### Architecture: two separate systems
1. **Offline intelligence factory** (owner's machine). Python, Ollama, local models. Reads the TMDB snapshot
   read-only, builds the corpus, embeddings, indexes and Story DNA, validates them, and exports static assets to
   `data/` (gitignored). It may be slow; it never runs in the visitor's browser or on a server.
2. **Public site** (GitHub Pages). Static HTML, CSS, JS and data shards only. No application server, no Python, no
   Ollama, no server-side inference, no mandatory external API. Anything the site does runs in the visitor's browser.

A capability that cannot work reliably on static hosting is documented as a limitation. No backend is added without
a new ADR approved by the owner.

### Constraints the design must respect
- **Hosting limits (Sourced, GitHub docs "GitHub Pages limits", checked 2026-12-22):** published site ≤ 1 GB; soft
  bandwidth limit 100 GB/month; deploys time out after 10 minutes; Pages is not meant for commercial sites. P1 must
  give a measured asset-size budget under these limits.
- **Not the whole catalogue.** The site publishes only what the experience needs. Every published field needs a
  licence basis (see below). Never published: IMDb ratings, raw source dumps.
- **Query-side model cost.** Dense search on free text needs the *same* embedding model in the browser as was used
  offline. Qwen3-Embedding-0.6B ONNX is large (int8 export ~1.1 GB per the Qdrant repo card, **Sourced**; other
  quantisations unmeasured). Searching from a catalogue film needs no model (precomputed neighbours). P1 must measure
  browser download size, load time and latency, and decide whether dense free-text search is opt-in, uses a smaller
  model, or is lexical-only.
- **Licensing gate.** Nothing derived from TMDB or Wikipedia is published until 10's licensing assessment is accepted
  by the owner. TMDB API terms: non-commercial use with attribution (**Sourced**, TMDB FAQ via search snippet);
  clauses on caching, redistribution and ML use are **Unverified** because the terms page is blocked on the owner's
  network (Zscaler). The owner must read them directly.

## Consequences
- Role 07 changes from API server to offline build pipeline and static data contract (shards, manifest, versioning).
- Role 08 owns the browser-side investigation engine (search, comparison, caching) as well as the UI.
- Role 10 owns the GitHub Pages deployment, asset budget and the licensing assessment.
- P1 must prove the architecture on a small sample before any full 1.29M-row processing.
