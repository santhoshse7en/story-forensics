# Licensing and attribution assessment

Owner: 10 devops-security. Status: **Planned / awaiting owner review** (P1, 2026-12-22; revised the same day to apply
the owner's `cinematic-universe` precedent, at 00's request; section 3a added the same day for the owner's poster,
font and all-films decisions). P2A (2026-12-22): owner decision 1 on repository visibility applied; licensing
assessment with settled, Unverified and open items in section 8.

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
   A `deploy` branch holding real data, pushed to a public repo, is also a bulk copy (anyone can clone it whole), so
   it is **No** until section 8 is approved (owner decision 1, `deployment.md` section 3b).
6. No rehosting or proxying of images. Posters are hot-linked only (section 3a).
7. **Private is not permission** (owner decision 1). A private repo limits who can clone it; it does not change what
   TMDB allows. A Pages site is public even from a private repo (Sourced, GitHub docs, `deployment.md` 12.1).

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
| Poster path (`p`, e.g. `/abc.jpg`) and the poster image, hot-linked on demand from `https://image.tmdb.org` | Precedent hot-links posters | **Yes, owner decision 2026-12-22** (section 3a). Hot-link only |
| Backdrops, profile images | Not decided | Owner decision |
| Any TMDB image, rehosted on our site | Not covered; third-party copyright | **No** |

### 3a. Posters and fonts (owner decisions 2026-12-22)

Recorded as decided by the owner (confirmed to 00, 2026-12-22): (1) posters are shown, hot-linked on demand from
`image.tmdb.org`, never rehosted or proxied; (2) self-hosted SIL OFL fonts are allowed; (3) the final product lets
visitors explore all films in the snapshot, lazy-loaded, not only the 279,624-film pool (sizing: `deployment.md`
section 6). 2026-12-23: the owner first allowed a `wsrv.nl` image-cache fallback after a failed TMDB load, then
**disabled it** the same day: off by default behind a build-time flag (`config/site.toml [features] poster_proxy =
false`, `POSTER_PROXY_ENABLED = false` in `web/js/poster-proxy.js`) and removed from the CSP. Disabling it is not a
licensing verdict, and the flag is not licensing approval: any activation needs the item 9 answer (section 8.3) and
then explicit owner approval (activation path: `deployment.md` section 9a).

**What the terms say about images.** **Unverified.** I could not read the TMDB API terms or attribution page (blocked
by Zscaler on this network). What is Sourced is the owner's precedent, `../cinematic-universe/DATA_NOTICE.md`:
"Movie metadata and images remain © TMDB and their respective rights holders, and their use is subject to TMDB's
terms" (line 13-14) and "Poster images are loaded on demand from TMDB's image servers using the poster paths contained
in the dataset" (line 43-44). Whether the terms limit image use, require specific attribution for images, or restrict
hot-linking is Unverified; add it to owner question 5.

Rules (enforced where a check is named):

| Rule | Why | Enforced by |
|---|---|---|
| Publish only the poster path string (`p`), never image bytes | Image rights belong to their owners (studios, distributors, artists); TMDB hosts them, it does not license them to us | `check_site.py`: `p` must match `^/[A-Za-z0-9_-]{1,64}\.(jpg|png)$`; no image files under `data/`; keys `poster*`, `*_path` still denied |
| Hot-link from `https://image.tmdb.org` only; no rehosting, own proxy, third-party image cache or proxy (`wsrv.nl` fallback disabled, owner 2026-12-23; open question 9 in section 8.3), caching in a service worker, or resizing on our side | Rehosting copies third-party works; serving TMDB images through a third-party cache is an open terms question | CSP `img-src 'self' https://image.tmdb.org` (`data:` tolerated) checked by `check_site.py`; with `[features] poster_proxy = false` it also fails on any image-proxy host in the CSP and on any shipped `POSTER_PROXY_ENABLED` value other than `false`; 08 must not cache poster responses in the service worker (not machine-checked) |
| The URL base (`https://image.tmdb.org/t/p/<size>`) lives in 08's code, not in data | A data value can only name a file on TMDB, never another host | Path regex above |
| Send no referrer | Privacy (`deployment.md` section 9a) | `<meta name="referrer" content="no-referrer">` (warning if absent) |
| Attribution text, on the credits page and in the footer: "This product uses the TMDB API but is not endorsed or certified by TMDB. Movie metadata and poster images © TMDB and their respective rights holders." plus an approved TMDB logo on the credits page | Precedent wording (Sourced); logo requirement Sourced from TMDB FAQ snippets (section 1); exact image wording Unverified | 09 acceptance test (credits page present) |
| Posters are shown as identification only (thumbnail next to title), never as evidence, never altered, cropped into collages, or used in comparisons | Keeps use close to the precedent; avoids implying a rights holder endorses a similarity claim | 08 design; 06 review |
| Takedown | A rights holder or TMDB asks to remove an image | Remove `p` for that `tmdb_id` in the next build (07 keeps a `poster_blocklist` of ids in the factory; Planned); if urgent, unpublish the site (`deployment.md` section 8). Contact route on the credits page (owner to choose an address; no personal email in git). Record date and reason in `PROJECT_STATUS.md` |

The hot-link means TMDB can change or remove an image at any time; the site must show a plain placeholder on error.

**Fonts.** SIL Open Font License 1.1 fonts may be self-hosted. The OFL requires that the copyright notice and the
licence text travel with the font files (from memory of OFL 1.1 condition 2: **Unverified** here; read the `OFL.txt`
shipped with each font before release). So: ship `LICENSES/fonts/<Family>-OFL.txt` (and any
`FONTLOG`/copyright file the family provides) in the published site; list each family, version and source URL on the
credits page; do not sell the fonts alone; if a font is subset or modified, check whether it uses a Reserved Font Name,
because a modified version may not keep that name (Unverified per family). No third-party font CDN (privacy, CSP
`font-src` stays `'self'`).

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
Story DNA fields, labels and rationale, poster paths hot-linked from TMDB (owner decision 2026-12-22, section 3a).
No rehosted images, no full overviews, no raw vectors, no bulk download, no IMDb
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
5. **Attribution and images.** Confirm the exact wording, logo file and placement. Also: does the image section of
   the terms allow hot-linking posters from a public non-commercial site, and does it require separate image credit?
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

## 8. Licensing and redistribution assessment (P2A, 2026-12-22)

Status: **awaiting the owner.** No public deployment of TMDB-derived data, at any size, until the owner approves this
section (owner decision 1). Engineering assessment only, not legal advice.

### 8.1 Settled (owner decisions or Sourced facts)

| Item | Basis |
|---|---|
| Source TMDB data stays local and read-only | `AGENTS.md`; owner decision 1 |
| `main` of the public repo holds source, scripts, tests, docs only; no TMDB-derived bulk data in the public repo | Owner decision 1 (`P2A-00`); enforced by `.gitignore` `/data/` and the deploy gate |
| A real-data `deploy` branch is not pushed to the public repo | Owner decision 1; `deployment.md` 3b |
| A private working-data repo is allowed as storage; private visibility is not permission to redistribute | Owner decision 1 |
| GitHub Pages sites are public even when the repo is private | Sourced, GitHub docs "Creating a GitHub Pages site" (`deployment.md` 12.1) |
| No public full-data deployment until this assessment is done and approved | Owner decision 1 |
| Deploy-time tests on a public repo use synthetic data only | Owner decision 3 follow-up; `infra/pages/synth_site.py` (no TMDB content; tested) |
| Posters: path string only, hot-linked from `image.tmdb.org`, never rehosted; `wsrv.nl` fallback disabled (flag off, not in CSP) | Owner decisions 2026-12-22 and 2026-12-23; section 3a; CSP enforced by `check_site.py`; terms question open (8.3 item 9) |
| Fonts: self-hosted SIL OFL with licence files | Owner decision 2026-12-22 |
| IMDb data never published | `AGENTS.md`; denylist in `config/site.toml` |
| Overviews ≤ 600 characters; field allow-list per shard kind | Section 3; `config/site.toml`; `check_site.py` |
| Non-commercial use only | TMDB free tier and GitHub Pages terms (section 1, Sourced) |
| The owner's precedent site publishes per-film derived data for 941,601 visible titles (943,056 placed) | Sourced, `../cinematic-universe/DATA_NOTICE.md` lines 33-34 |

### 8.2 Unverified (cannot be checked on this network)

The TMDB API terms and attribution pages are blocked by Zscaler here, so none of these has been read by 10 or 00:

1. The exact wording of §2.A and whether it separates "per-film display" from "redistribution". The current reading
   is the owner's own (`DATA_NOTICE.md`), not verified against the text.
2. Whether a site that serves **every** film of the catalogue counts as redistribution. With content-hashed shards
   listed in a manifest, anyone can mirror all 1.22 M records with a script. At that point the per-film shards are a
   bulk dataset in practice, even though no single download offers it. The precedent publishes about 0.94 M titles
   (8.1), but whether that is cleared by TMDB is equally Unverified.
3. ML/AI use: whether local embeddings, neighbour lists and LLM-extracted Story DNA are allowed derivations.
4. Caching and storage: maximum data age, refresh duty, deletion on request (the site serves a frozen 2026-12-15
   snapshot).
5. Images: whether hot-linking posters from a public site is allowed and what image credit is required.
6. Attribution: exact wording, logo file and placement.
7. Whether the precedent repo (`cinematic-universe`) publishes its data in a public `deploy` branch and whether TMDB
   has ever objected. Its README describes an orphan `deploy` branch (`deployment.md` section 3, option D); its repo
   visibility was not checked.

### 8.3 Open questions for the owner (answer from a network without Zscaler; record clause numbers in an ADR)

1. **Scope.** Does TMDB §2.A allow a public, non-commercial static site to serve per-film records (title, year,
   language, genres, runtime, overview ≤ 600 chars, poster path) for all 1,219,849 E1 films? If not, which limit
   applies: the 279,624-film comparison pool only, no overview for films outside the pool, or fewer fields?
2. **Hosting.** Where does the real `deploy` branch live once approved: (a) this public repo (data clone-able as git
   objects, beyond what the site serves), (b) a private repo with Pages on a paid plan (site public, repo not), or
   (c) the option B Actions workflow fed from a private data repo (no data branch anywhere public)? 10 recommends
   (b) or (c).
3. **Mirroring.** Is it acceptable that the whole published catalogue can be mirrored from the site? If not, what
   mitigation is wanted (smaller coverage or fields; no full-catalogue title index)? There is no technical way to
   stop a determined mirror of a static site.
4. **ML clause.** Is there one, and does it cover local, non-training inference (embeddings, LLM extraction)?
5. **Caching.** Any data-age, refresh or deletion duty?
6. **Images and attribution.** Is poster hot-linking allowed; exact credit wording and logo?
7. **Who and when.** Who reads the terms (owner, or someone on another network), and is a legal review wanted before
   the first public full-data deploy?
8. **Public test repo.** Confirm its name, that it carries only `synth_site.py` output, and that it is deleted after
   the timing test (`deployment.md` 12.10).
9. **Third-party image cache (`wsrv.nl`) vs TMDB image terms** (added 2026-12-23). **Status: fallback disabled**
   (owner decision 2026-12-23, after first allowing it): `config/site.toml [features] poster_proxy = false`, not in
   the CSP, `POSTER_PROXY_ENABLED = false` in `web/js/poster-proxy.js`; `check_site.py` fails a build that turns any
   of these on without the flag. Disabling it is not a licensing verdict; the question below stays open. The fallback
   would request `https://wsrv.nl/?url=<TMDB image URL>` after a TMDB load fails. `wsrv.nl` fetches the TMDB image, may
   cache and re-encode it, and serves it from its own servers. Whether TMDB's image terms allow images to be served
   through a third-party cache or proxy is **Unverified** (terms page blocked by Zscaler here). Precedent (Sourced):
   the owner's other project uses the same fallback, `../cinematic-universe/README.md` lines 484-486 and
   `../cinematic-universe/docs/architecture/SECURITY_CSP_ASSESSMENT.md` lines 19 and 47 (`img-src ... https://image.tmdb.org
   https://wsrv.nl`). A precedent is not a terms check. If the terms forbid it, keep the flag off (or delete
   `web/js/poster-proxy.js`); nothing in the data changes. If they allow it, activation still needs explicit owner
   approval, then the flag, the CSP and the source change (`deployment.md` section 9a); the flag is not approval.
   **Reliability.** `wsrv.nl` is a free service with no SLA and no agreement with us; it can rate-limit, change or
   stop. If both TMDB and `wsrv.nl` fail, the title card (placeholder) shows; no page depends on a poster loading.
   Privacy: today only TMDB's image CDN receives the visitor's IP, User-Agent and poster URLs; `wsrv.nl` would be a
   second recipient if enabled (`deployment.md` section 9a).

