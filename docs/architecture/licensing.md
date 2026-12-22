# Licensing and attribution assessment

Owner: 10 devops-security. Status: **Planned / awaiting owner review** (P1, 2026-12-22; revised the same day to apply
the owner's `cinematic-universe` precedent, at 00's request).

**I am not a lawyer. This is an engineering risk assessment, not legal advice.** Get a legal review before the public
launch, in particular on the TMDB terms, CC BY-SA share-alike scope, and the wording of similarity labels.

Gate (ADR 0002): nothing derived from TMDB or Wikipedia is published until the owner accepts this document. The deploy
build enforces the table in section 3 (`docs/architecture/deployment.md` section 5).

## 1. Sources and what was checked

**TMDB data source.** Per the owner, Story Forensics uses the TMDB data already collected in `../cinematic-universe`
(read-only).

| Item | Status |
|---|---|
| The dataset is the owner's own collection via the TMDB API. It is "kept private and used only to build this site. It is not redistributed, in line with TMDB's API terms (§2.A)" | **Sourced**, `../cinematic-universe/DATA_NOTICE.md` |
| The owner's public site publishes derived static files from it: overviews truncated to 600 characters; subsets of cast, crew, keywords, companies and countries; 626-dimensional feature vectors; PCA/UMAP coordinates; clusters and cluster descriptions; similar-title rankings; search indexes | **Sourced**, `DATA_NOTICE.md` ("Changes made") |
| That site carries the notice "This product uses the TMDB API but is not endorsed or certified by TMDB"; metadata and images "remain © TMDB and their respective rights holders"; use is non-commercial (TMDB free developer plan) | **Sourced**, `DATA_NOTICE.md` |
| Posters are "loaded on demand from TMDB's image servers" (hot-linked, not rehosted); no TMDB API calls at runtime | **Sourced**, `DATA_NOTICE.md` |
| TMDB API is free for non-commercial use with attribution; commercial use needs a written agreement; attribution in an About/Credits section with an approved TMDB logo | **Sourced** (TMDB developer FAQ + API terms, search snippets supplied by 00) |
| TMDB API terms full text (caching, redistribution, derived data, ML/AI, images) | **Unverified** by me: the page is blocked on the owner's network by Zscaler. |
| ML/AI-use clause | **Unverified.** Forum posts suggest ML use may be restricted (unverified risk). Note: the owner already publishes embedding-derived similarity (feature vectors, similar-title rankings) on cinematic-universe |
| Qwen3-Embedding / Qwen3-Reranker licence: Apache-2.0 | **Sourced** (Qwen blog; arXiv 2506.05176), supplied by 00 |
| `qwen2.5:7b` local model licence: Apache License 2.0 | **Measured**: `ollama show qwen2.5:7b --license` |
| Wikipedia text: CC BY-SA. Exact version (believed 4.0) | Sourced (00); version **Unverified** (no dump downloaded) |
| IMDb ratings: non-commercial, never published | **Sourced**, `AGENTS.md`, `DATA_NOTICE.md` |
| GitHub Pages: not intended for commercial sites | **Sourced**, GitHub docs "GitHub Pages limits" |

**Working interpretation (owner precedent).** Per-film display data and derived indexes may be published on a
non-commercial site with TMDB attribution. Bulk or raw redistribution of the dataset may not. This is the owner's own
reading of the terms, recorded in `DATA_NOTICE.md`. Neither 10 nor 00 has verified it against the terms text. Precedent
is not legal clearance.

## 2. Principles

1. Publish the minimum the experience needs (ADR 0002).
2. Non-commercial only: no ads, paid tiers, sponsorship or affiliate links (TMDB free tier and GitHub Pages, both Sourced).
3. Credits page before launch: the TMDB notice as above plus an approved TMDB logo; Wikipedia notices if used; model
   licences; snapshot date.
4. Every displayed text names its source and snapshot date (AGENTS.md).
5. **No bulk dataset.** Shards are split per film or per index, as the precedent does. No downloadable corpus,
   tarball, SQLite, parquet or "export all" feature. A public release asset of the corpus is **No**. This rules out
   data transport option A (public release asset) in `deployment.md` section 3. Use option B (private data repo).
6. No rehosting of images.

## 3. Field table

Values: **Yes (precedent)** = Yes, per owner precedent (`DATA_NOTICE.md`), pending owner confirmation of §2.A wording ·
**Yes** · **No** · **Owner decision**.

### TMDB-sourced fields

| Field | Licence basis | Publishable? |
|---|---|---|
| `tmdb_id`, link to `themoviedb.org/movie/<id>` | Identifier + attribution | Yes (precedent) |
| Title, original title, release year | Precedent publishes per-film metadata | Yes (precedent) |
| Genres, original language, countries, runtime | As above | Yes (precedent) |
| Overview, truncated to ≤ 600 characters | Precedent truncates overviews to 600 chars | Yes (precedent), ≤ 600 chars only |
| Overview, full text over 600 characters | Not covered by the precedent | No |
| Short overview excerpts quoted as evidence | Within the 600-char precedent | Yes (precedent) |
| Keywords (subset), cast and crew (subset), companies | Precedent keeps subsets | Yes (precedent), if 04/06 need them |
| Tagline | Not named in the precedent | Owner decision |
| Vote count / TMDB popularity | Not named in the precedent | Owner decision; prefer not to publish (used only for filtering) |
| Posters, backdrops, profiles: hot-link from TMDB image servers | Precedent hot-links posters | Yes (precedent) for posters. Recommend deferring for V1: images are third-party works, and hot-linking sends visitor IPs to TMDB (CSP and privacy). Backdrops and profiles: Owner decision |
| Any TMDB image, rehosted on our site | Not covered; third-party copyright | **No** |

### Derived data

| Field | Licence basis | Publishable? |
|---|---|---|
| Precomputed neighbour lists (ids + scores) | Precedent publishes similar-title rankings | Yes (precedent) |
| Lexical search index (titles; overview tokens) | Precedent publishes search indexes | Yes (precedent) |
| Embedding vectors per film | Precedent publishes 626-D feature vectors. ML clause Unverified | Yes (precedent). Not needed if neighbour lists ship; recommend omitting them for size |
| Story DNA (LLM-extracted per-film fields) | Per-film derived data like the precedent's cluster descriptions. Model Apache-2.0 (Measured). ML clause Unverified | Yes (precedent) as per-film shards. Flag to the owner as the newest kind of derivation (Q2) |
| Comparison verdicts, labels and rationale | Our own output. The risk is defamation, not copyright (06 reviews wording) | Yes, after 06 review |
| Benchmark pair lists (ids + relation + citation) | Our own work | Yes |
| Snapshot date, build id, model ids | Ours | Yes |
| Whole corpus / bulk dataset as one download (release asset, tarball, SQLite, parquet, CSV) | §2.A "not redistributed" per precedent | **No** |

### Wikipedia (only if the owner approves it as a source; no dump downloaded)

| Field | Licence basis | Publishable? |
|---|---|---|
| Plot text, full or long | CC BY-SA | No (size and share-alike scope); not needed |
| Short quoted excerpts as evidence | CC BY-SA: attribution, licence link, note changes | Owner decision. Yes only with per-film attribution (article, link, revision id, history link, licence link) |
| Story DNA, embeddings or neighbours derived from Wikipedia | Whether these count as "adaptations" is a legal question (Unverified) | Owner decision + legal review. If published: under CC BY-SA, in separate shards from TMDB-derived data |
| Article title + link | Linking | Yes |

Share-alike: anything published that adapts Wikipedia text must be offered under CC BY-SA. CC BY-SA requires free
redistribution, and TMDB-derived data is not redistributed (§2.A per precedent). So a file mixing the two creates a
conflict. Keep them in separate files.

### Models

| Item | Licence | Publishable? |
|---|---|---|
| Qwen3-Embedding-0.6B weights (if shipped to the browser) | Apache-2.0 (Sourced) | Yes, with the licence text, NOTICE and a statement of changes in `LICENSES/`. Too large for Pages (`deployment.md` section 1) |
| Qwen3-Reranker-0.6B | Apache-2.0 (Sourced) | Offline only |
| `qwen2.5:7b` | Apache-2.0 (Measured) | Offline only. Some other Qwen2.5 sizes are believed to use a different licence (Unverified); re-check if the model changes |
| all-MiniLM-L6-v2 (P0) | believed Apache-2.0 (Unverified) | Offline only |

### Other

| Item | Basis | Publishable? |
|---|---|---|
| IMDb ratings, votes, ids | IMDb non-commercial licence | **No** (build denylist) |
| Raw source dumps | TMDB private dataset, §2.A per precedent | **No** |
| Wikidata (if used) | CC0 (Sourced, `DATA_NOTICE.md`) | Yes |

## 4. Recommended minimum for V1

`tmdb_id` + TMDB link, title, year, genres, overview excerpts (≤ 600 chars), neighbour lists, a title search index,
Story DNA fields, labels and rationale. No images in V1, no full overviews, no raw vectors, no bulk download, no IMDb
data. Credits page in place before launch.

## 5. Questions for the owner

Answer these against the TMDB terms text (from a network without the Zscaler block). Record each answer, with the date
and clause number, in an ADR.

1. **Confirm §2.A.** Does its wording allow per-film data and derived indexes to be served as static shards by a
   public site, as cinematic-universe does, with only bulk/raw redistribution prohibited?
2. **ML/AI clause.** Is there one? Does it cover local, non-training inference (embeddings, LLM extraction of Story
   DNA)? The precedent covers feature vectors and rankings, but not LLM extraction.
3. **Caching/storage.** Is there a maximum data age, refresh duty or deletion-on-request duty? The site serves a
   frozen 2026-12-15 snapshot.
4. **Combining with Wikipedia (CC BY-SA).** Any restriction on combining sources? Applies only if Wikipedia is approved.
5. **Attribution.** Confirm the exact wording, logo file and placement.
6. **Donations.** Is a donation link compatible with "non-commercial"? Answer only if one is wanted.

## 6. Other risks

- **Defamation / reputation:** labels about possible creative influence concern real creators. Evidential wording
  only; 06 reviews; legal review recommended.
- **User input:** synopses typed by visitors stay in the browser (`deployment.md` section 9).
- **Precedent is not clearance:** the owner's interpretation is recorded, not verified against the terms.

## 7. Recommendation

1. Proceed on the precedent for the fields marked "Yes (precedent)" once the owner answers Q1 and Q2.
2. Never publish a bulk dataset. Use data transport option B.
3. Get a legal review before the public launch.
