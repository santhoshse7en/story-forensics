# CineTrace: Phase 0 audit (repository and dataset)

Date: 2026-12-22. Status: **Phase 0 only.** Nothing is built and no source data was changed. Every number below was
measured with read-only SQL against `cinematic-universe/data/tmdb/cinematic.sqlite` (snapshot 2026-12-15) unless it is
marked **estimate** or **unverified**.

## 1. What exists

| Item | Finding |
|---|---|
| `cinetrace` repo | Empty (only `.git`). |
| Source DB | `cinematic-universe/data/tmdb/cinematic.sqlite`, SQLite, 4.16 GB, snapshot 2026-12-15, from TMDB API (`scripts/fetch/tmdb_fetch.py`). Licence note in `_meta`: private, not for redistribution; IMDb ratings are non-commercial. |
| Older copy | `cinematic.previous.sqlite` (2026-12-01). |
| Derived catalogue | `cinematic-universe/data/catalog.parquet` (549 MB, 1,423,929 film + TV rows). |
| Existing story embeddings | `cinematic-universe/data/story_embed/`: all-MiniLM-L6-v2, 384-D, float16, 1,423,929 rows, cached by text MD5 (incremental). Input = `Genres + first 20 keywords + overview`. English-only model. Built by `scripts/model/build_story_embeddings.py` in `.venv-embed` (PyTorch, MPS). |
| Search | No FTS table and no vector index in the DB. 38 B-tree indexes on `tmdb_id` / `person_id`. Nearest neighbours exist only as precomputed top-200 lists (`story_idx.npy`). |
| Hardware | Apple M4 Pro, 14 cores, 24 GB RAM, 146 GB free disk. |
| Python (main `.venv`) | numpy 2.5.5, scikit-learn 1.9.1, pyarrow 26.0.1, umap 0.6.0. Missing: torch, transformers, faiss, hnswlib, duckdb, rank_bm25, onnxruntime (torch is in `.venv-embed`). |

## 2. Dataset coverage

### Records

| Table | Rows |
|---|---|
| movies | 1,287,230 (all unique `tmdb_id`) |
| tv_shows | 239,025 |
| cast / crew | 8,055,146 / 4,732,227 |
| people | 3,450,455 |
| movie_keywords | 1,368,372 links (82,691 keywords) |
| related (TMDB recommendations + similar) | 32,208,341 |

So "1.4M" = 1.29M films + 0.24M TV shows. The project brief says films; whether TV is in scope is an open question.

### Fields that describe the story

The only story text is `overview` (TMDB's short synopsis) and `tagline`. There is **no** long plot, no scene text, no
script, no subtitles, no reviews, no alternative titles and no translations in the DB.

Overview length, films (n = 1,287,230):

| Length (chars) | Films | % |
|---|---|---|
| none | 198,494 | 15.4 |
| 1-39 | 51,778 | 4.0 |
| 40-149 | 319,247 | 24.8 |
| 150-299 | 358,397 | 27.8 |
| 300-599 | 271,812 | 21.1 |
| 600-999 | 87,369 | 6.8 |
| 1000+ | 133 | 0.0 |

Average 266 chars (about 2-4 sentences). Taglines: 199,073 films (15%). TV: 134,206 / 239,025 have an overview (56%).

**Overview language:** the fetch uses TMDB's default locale, so overviews are English. Check: of overviews ≥ 40 chars,
Latin-script text in ta 5,536/5,537, te 3,617/3,617, ml 4,483/4,483, hi 10,021/10,023, ja 45,459/45,492, zh
18,454/18,459. Original-language synopses are not stored.

### The comparable pool (narrative features)

Films with runtime > 40 min, not Documentary, not adult: **431,845**. Of these: overview ≥ 150 chars 305,122; ≥ 300
chars 158,814; ≥ 600 chars 38,251. With ≥ 10 TMDB votes: 91,115; with ≥ 10 votes **and** ≥ 300 chars: 34,094.

### Indian languages (films)

| Lang | Films | Overview ≥ 40 | Overview ≥ 300 | Avg len | ≥ 10 votes |
|---|---|---|---|---|---|
| hi | 10,969 | 91.4% | 30.0% | 277 | 1,848 |
| ta | 6,654 | 83.2% | 16.1% | 231 | 741 |
| ml | 5,293 | 84.7% | 16.6% | 224 | 712 |
| bn | 4,780 | 86.0% | 22.4% | 231 | 125 |
| te | 4,202 | 86.1% | 19.3% | 237 | 528 |
| kn | 2,664 | 91.1% | 16.0% | 218 | 50 |
| mr | 1,657 | 89.4% | 22.0% | 221 | 30 |
| or | 1,154 | 28.4% | 6.2% | 234 | 0 |
| pa | 1,109 | 88.5% | 20.9% | 229 | 15 |
| ur | 1,071 | 72.8% | 15.1% | 185 | 29 |
| gu / as / ne / si / sa | 422 / 274 / 867 / 466 / 17 | 91-100% | 18-47% | 212-326 | ≤ 6 |

South Indian overviews are shorter than English ones (only 16-19% reach 300 chars vs 30.4% for `en`). TMDB vote counts
for Kannada and Marathi are very low, so popularity can't be used to rank them.

Top original languages: en 618,065; fr 82,999; es 81,792; ja 61,830; de 57,132; pt 44,433; zh 34,704; ru 30,227;
it 29,724; ko 16,536. 187 languages in total.

### Other metadata (films with at least one row)

| Field | Films | % of 1,287,230 |
|---|---|---|
| release date | 1,148,004 | 89.2 |
| director | 1,081,410 | 84.0 |
| poster | 993,147 | 77.2 |
| genres | 949,815 | 73.8 |
| cast | 881,818 | 68.5 |
| IMDb id | 704,267 | 54.7 |
| writer (Writing dept) | 655,413 | 50.9 |
| keywords | 367,952 | 28.6 |
| Wikidata id | 284,737 | 22.1 |

Wikidata ids for the voted (≥ 10) feature pool are close to complete for Indian languages: hi 1,821/1,828, ta
737/739, ml 707/711, te 522/524, kn 50/50; en 45,169/52,852.

Release years: every decade from the 1890s has ≥ 70% overview (≥ 40 chars) coverage; 2000s-2020s are 82-84%. 2,227
films are dated in the 1890s (early shorts). 10 films have dates in the 2030s or 2090s (bad dates or announced
titles).

### Quality issues

- Duplicates: no duplicate `tmdb_id`, no IMDb id shared by two films. 26,233 groups share the same title + year
  (remakes, same-name films or real duplicates; **unverified** which).
- Boilerplate overviews: 4,074 identical texts (≥ 40 chars) cover 11,573 films (fitness series, "Experimental work by
  Isao Yamada (Color, 8mm).", newsreels). These must not count as story matches.
- 67,380 films have TMDB `video=1` (home video or extras), and 1 is `adult=1`.
- Overviews are written as promotional blurbs. Endings and twists are usually missing (**unverified**: not measured;
  a sample check is a Phase 1 task).

## 3. Answers to the ten questions

**1. What data is available?** Film-level metadata for 1.29M films and 0.24M TV shows: title, original title, original
language, dates, genres, keywords, cast, crew (director and writers), companies, countries, TMDB recommendations, IMDb
and Wikidata ids, plus a short English synopsis. There is no long-form plot, scene, script or dialogue data.

**2. How much synopsis is usable?** 1,036,958 films (80.6%) have ≥ 40 chars. In the narrative-feature pool, 305,122
have ≥ 150 chars (enough for a premise) and 158,814 have ≥ 300 chars (premise plus a few events).

**3. Can it support synopsis-level intelligence?** Yes, at premise level for about 300k feature films: setup,
protagonist type, core conflict, setting, genre. It can't reliably compare turning points, twists or endings, because
the overviews mostly don't contain them. "No twist found" must be reported as "not in source", never as a difference.

**4. Data needed for story-level intelligence.** Full plot summaries. The best legal source is **Wikipedia plot
sections** (CC BY-SA, from dumps rather than scraping). They can be joined via the 284,737 Wikidata ids, with English
plus ta/te/ml/hi/kn/bn/mr Wikipedias for Indian films. Share-alike and attribution obligations apply. How many linked
articles actually have a Plot section is **unverified**; measuring that is the first Phase 1 task. Useful additions
from the same API: TMDB `translations` and `alternative_titles` (original-language synopses and titles; estimate ~9 h
for 1.29M ids at 40 req/s on the fetch PC, both in one `append_to_response`). Wikidata relations such as
"based on" (P144) give known adaptation links for benchmarking. Not usable: IMDb plot text (not in IMDb's public
datasets; scraping breaks its terms).

**5. Data needed for scene-level intelligence.** Scene text exists only in screenplays and subtitles. Both are
copyrighted, and no legal bulk source is known. A realistic plan: (a) "event-level" matching against Wikipedia plot
paragraphs for films that have them, clearly labelled as plot-summary events, not scenes; (b) true scene comparison
only against material the user supplies or that is licensed. For everything else the UI must say "scene-level
verification cannot be performed".

**6. Models and techniques.** All local and free:
- Lexical: SQLite **FTS5** BM25. Built into SQLite, so no new dependency.
- Dense: a multilingual embedding model so Tamil, Hindi etc. input can match English overviews. Candidates to
  benchmark: BGE-M3, multilingual-e5-base/large, paraphrase-multilingual-MiniLM. The current MiniLM-L6 is English-only.
- Vector search: at 300-430k × 1024-D float16 (~0.6-0.9 GB), brute-force matmul on MPS or a FAISS flat/HNSW index is
  enough. No vector database is needed.
- Rerank: a cross-encoder (e.g. bge-reranker) on the top ~100-200 candidates.
- Narrative extraction: one LLM call per submitted query, local (7-8B quantised via MLX or llama.cpp). Offline
  extraction only for a capped tier of the catalogue (e.g. the 34,094 films with ≥ 10 votes and ≥ 300 chars).
- Distinctiveness: corpus-level IDF of extracted plot elements and keywords, to separate tropes from rare overlaps.

**7. Cost.** All **estimates**, to be measured in Phase 1. €0 API cost on this Mac.
- Dense embedding of ~430k overviews with a ~0.5B multilingual model: 1-3 h on M4 Pro MPS. MiniLM did 943k in ~10 min
  (per its script docstring).
- FTS5 index: minutes, a few hundred MB.
- Offline LLM extraction at ~2-5 s per film: 34k films ≈ 20-50 h of overnight runs. All 159k ≥ 300-char films ≈
  90-220 h, so not for the MVP.
- Query time: retrieval < 1 s; local LLM extraction and rerank ~10-30 s per investigation.

**8. Biggest risks.**
1. The source is too thin. 2-4 sentence blurbs make many unrelated films look alike and can't show copied structure.
2. False "inspiration" signals carry reputational and defamation risk. Labels must stay evidential, with no copying
   claims.
3. Tropes vs distinctive elements. Without corpus statistics, generic premises ("revenge", "amnesia") will dominate.
4. Calibration. No real labelled set exists yet. Scores can't be shown as probabilities until one is built.
5. Indian-cinema skew: shorter overviews, very low vote counts, no original-language text.
6. Licences. TMDB data is private and not for redistribution (`_meta`). Wikipedia is CC BY-SA. IMDb ratings are
   non-commercial. A public product needs a licence review.
7. Boilerplate and duplicate records (Section 2) produce fake perfect matches unless filtered.

**9. MVP.** Module A (synopsis investigation) only:
- Corpus: about 305k narrative feature films with ≥ 150-char overviews (optionally ≥ 40). Boilerplate removed. TV
  out of scope unless you decide otherwise.
- Input in English or an Indian language. Hybrid retrieval: BM25 + multilingual dense + metadata filters, fused, then
  a cross-encoder rerank.
- Query-side element extraction (premise, roles, conflict, setting), compared against each candidate's overview.
- Five labels: strong premise similarity / structural similarity / shared trope / superficial / insufficient
  evidence. "Possible inspiration" stays hidden until the benchmark supports it.
- Every result shows the source sentences side by side, with TMDB id, source and snapshot date.
- A manually reviewed benchmark (~150-300 pairs) built from known remakes and adaptations across industries (from
  Wikidata, reviewed by you), plus unrelated and same-trope negatives. Metrics: P@K, R@K, MRR, nDCG, false positives.

Not in the MVP: scene module, story structure beyond the overview, full-catalogue LLM extraction.

**10. Recommended architecture.**

```
cinematic.sqlite (read-only source; never written)
  └─ build step (Python, reproducible, versioned) → cinetrace/data/
       corpus.parquet (normalised films + text + provenance)
       fts.sqlite (FTS5 BM25)
       dense/ emb.npy + ids (multilingual model, cached by text hash like story_embed)
       elements/ (offline LLM extraction for a capped tier, with model + prompt version)
       [later] wiki_plots/ (Wikipedia plot sections, CC BY-SA, with revision ids)
Query: submission → language detection → LLM element extraction (local)
  → Stage 1: BM25 ∪ dense ∪ keyword/metadata candidates (~500)
  → Stage 2: element comparison + IDF distinctiveness
  → Stage 3: cross-encoder rerank + calibrated label
  → Stage 4: explanation with quoted source text, facts kept apart from model inference
Serve: small local API (e.g. FastAPI) + static web UI; results cached by input hash.
```

CineTrace reads the cinematic-universe DB through a configured path and never modifies it. The `story_embed` code
pattern (incremental cache by text MD5) can be reused.

## 4. Status

- Completed: Phase 0 audit (this file).
- Pending (needs owner decisions): TV in scope? Wikipedia plots as a second source (CC BY-SA)? TMDB translations
  fetch? Local LLM choice. Public vs private use (licences).
- Blocked: scene-level intelligence. No legal bulk scene source is known.
- Not checked: Wikipedia Plot-section coverage; overview spoiler/twist rate; quality of the current MiniLM neighbours
  for story matching; whether the 26,233 same-title-year groups are true duplicates.
