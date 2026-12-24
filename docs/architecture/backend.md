# Backend: offline build pipeline and static data contract

Owner: 07 backend-architect. Date: 2026-12-23. Status: S8-S10 **In progress** (schema 1 committed with the proof slice;
schema 2 for ADR 0005 written and tested on the 50,000-film proof in `src/storyforensics/export/`, not committed); the
rest **Planned**. Details fixed by the code: section 2.7 (schema 1), section 2.8 (schema 2) and section 2.9 (schema 2
P2B revision: labels, BM25 format 2, no cards; this is what the exporter writes now for schema 2).
Basis: ADR 0002 (no server; offline factory + static GitHub Pages site).

Claim labels as in `AGENTS.md`: **Measured** (command shown), **Sourced** (citation), **Estimate**, **Unverified**.
"Proposal" marks a design choice made here that another owner must confirm.

Inputs (read only): `docs/data/P1_DATA_ARCHITECTURE.md` (02, cited as **DA**), `docs/research/retrieval/P1_SEARCH_ARCHITECTURE.md`
(03, **SA**), `docs/architecture/narrative.md` §1 and §4 (04, **NA**), `docs/architecture/deployment.md` (10, **DEP**),
`docs/architecture/licensing.md` (10, **LIC**).

What I measured myself (one query set, section 2.4): the spread of pool films over shard keys. Everything else is
taken from the input documents with its original label.

## 0. Scope and principles

- The factory runs on the owner's Mac. It reads `cinematic.sqlite` read-only and writes only under `data/`
  (gitignored, `.gitignore` line `data/`). The site gets only the export tree. There is no API, no server database
  and no runtime dependency on our machines.
- Domain logic belongs to its owner (02 corpus, 03 retrieval, 04 Story DNA, 06 evidence). 07 owns orchestration,
  caching, the export format, the manifest and the pre-export validation.
- Every stage is a pure function of its declared inputs. Same inputs, same bytes out. That makes reruns no-ops and
  lets content hashes act as cache keys and URLs.
- Prove on a sample first (ADR 0002): every stage accepts a `--sample` profile (02's hash-ordered 10k sample) with
  its own build id. Full-pool GPU runs (embeddings, Story DNA, rerank) need owner approval.

## 1. Pipeline

### 1.1 Stages

```
S0 snapshot gate -> S1 corpus -> S2 diff ----------------------------+
                        |                                            |
                        +-> S3 embeddings -+-> S5 neighbours -+      |
                        +-> S4 BM25 -------+                  +-> S7 evidence -> S8 export -> S9 validate -> S10 promote
                        +-> S6 Story DNA ---------------------+
```

The task order lists validation last. Here validation runs on a staging directory **before** the export is promoted
to `data/site/<build_id>/`, so a failed build never leaves a publishable tree. Input checks that belong to a stage
(row counts, span checks) run at the end of that stage and fail it early.

| Stage | Logic owner | Reads | Item cache key (reuse rule) | Writes (all under `data/`) | Incremental behaviour |
|---|---|---|---|---|---|
| S0 snapshot gate | 07 | `_meta.snapshot`, `_meta.built_utc`, DB size + mtime (DA §4.1) | `source_fp` = sha256 of those four values | `runs/<build_id>/s0.json` | Unchanged source + unchanged code/config: stop, nothing to do |
| S1 corpus | 02 | source DB (`mode=ro`) | none: full rebuild, cheap (~12 s flag pass in SQL, **Measured** by 02, DA §4.2) | `corpus/<build_id>/corpus.parquet` | Always full; flags 7-9 are global |
| S2 diff | 02 | previous and current corpus | per `tmdb_id`: `overview_md5`, `meta_hash`, `in_pool`, `tier` (DA §4.3) | `corpus/<build_id>/diff.parquet` | Drives S3-S7 |
| S3 embeddings | 03 | corpus `embed_input_md5` | `(tmdb_id, embed_input_md5)` within `embed_fp` | `cache/embed/<embed_fp>/` | Embed only new keys; cache row reused wherever it sits (story_embed pattern, DA §4) |
| S4 BM25 | 03 | `overview_norm` of published films | none | `index/<build_id>/bm25/` | Full rebuild: 10.7 s on the full pool (**Measured** by 03, SA §2). Doc ids shift when films are added, so shards change anyway |
| S5 neighbours | 03 | S3 vectors, S4 index | `(tmdb_id, nb_fp)`; optional rerank cache `(a, b, md5_a, md5_b, rerank_fp)` | `index/<build_id>/neighbours.parquet`, `cache/rerank/<rerank_fp>/` | Default: full kNN recompute (deterministic). Per-film recompute (DA §4.4) only if the full run is measured as too slow. Rerank is cached per pair because it is the expensive part (full pool ≈ 187 h, **Estimate**, SA §5) |
| S6 Story DNA | 04 | `overview_norm`, `text_md5`, tier | `(tmdb_id, text_md5, model_digest, prompt_version)` + `schema_version` (NA §1.1) | `cache/dna/<dna_fp>/dna.jsonl`, `raw.jsonl` | Extract only new keys; append-only, resumable |
| S7 evidence | 04 + 06 | S5 lists, S6 DNA, trope list, concept vocabulary | `(a, b, dna_key_a, dna_key_b, ev_fp)` with `a < b` | `cache/evidence/<ev_fp>/pairs.jsonl` | Recompute a pair only if either side's DNA key or `ev_fp` changed |
| S8 export | 07 | S1, S4, S5, S6, S7, `config/site.toml` | none (pure transform) | `staging/<build_id>/` | Full re-export; unchanged shards come out byte-identical, so their names and URLs do not change |
| S9 validate | 07 | staging tree, corpus, allow-list | - | `runs/<build_id>/validate.json` | Section 3 |
| S10 promote | 07 | staging tree | - | `site/<build_id>/` (DEP §2 path) | Atomic rename; then 10 packs it for transport option B |

Fingerprints are sha256 (first 12 hex in directory names) of canonical JSON:

| Fingerprint | Fields |
|---|---|
| `embed_fp` | model id, HF revision (commit), input template version, max sequence length, dtype, pooling |
| `nb_fp` | `embed_fp`, BM25 tokenizer version, fusion (RRF k, directions), k, rerank_fp or null |
| `dna_fp` | Ollama tag + digest, prompt id + version, schema version, temperature, seed, `num_ctx` |
| `ev_fp` | `dna_fp`, concept-vocabulary version, `tropes.yaml` sha256, 06 rules version |
| `export_fp` | `schema_version`, every kind's `format_version`, `config/site.toml` sha256 |

### 1.2 Job rules

1. **Resumable.** Item caches are append-only JSONL or `.npy` chunk files. A worker writes to `*.tmp`, fsyncs, and
   renames; a crash loses at most the item in flight. On restart the job reads existing keys and skips them (the
   `story_embed` text-MD5 pattern, AGENTS.md rule 6; NA §2.1 step 2).
2. **Idempotent.** A stage record `runs/<build_id>/<stage>.json` stores input fingerprints, output sha256 and counts.
   If the record exists and matches, the stage is skipped.
3. **Deterministic bytes.** Records sorted by `tmdb_id`; JSON written with fixed key order, `separators=(",",":")`,
   `ensure_ascii=False`, floats rounded to a fixed number of digits; gzip level 9 with `mtime=0` and no file name.
   Test: export twice from the same inputs and compare hashes (section 3, check E9).
4. **One GPU job at a time.** S3, S5 rerank and S6 take `data/runs/gpu.lock` (NA §2.1: the GPU is shared).
5. **Read-only source.** One connector opens `file:<path>?mode=ro` and refuses anything else. No stage writes outside
   `data/`.
6. **Removed films** stay in corpus history (`removed_in_build`, DA §4.6) and drop out of the export.

### 1.3 Build id and snapshot propagation

- `build_id = <snapshot_date>-<h8>`, where `h8` = first 8 hex of sha256 over canonical JSON of `source_fp`, the
  code commit, and the five fingerprints above. This is 10's format `2026-12-15-<short hash>` (DEP §4). Same inputs
  give the same id, so a rerun is a no-op. **Proposal.**
- A dirty git worktree builds with suffix `-dirty`. Dirty builds can be previewed locally but S10 refuses to promote
  them for deploy.
- `--sample` builds get suffix `-s<N>` and are never deployed.
- Propagation: `snapshot_date`, `build_id`, `builder_git_sha` are columns in `corpus.parquet` (DA §1); every stage
  record carries them; the manifest carries them once for the site. Shards do not repeat them (the manifest is the
  provenance record, NA §4.1). The site shows source and snapshot date next to every quoted text (AGENTS.md).
- `created_utc` is taken from the first S0 record of a build id and reused on reruns, so the manifest stays
  byte-identical.

### 1.4 Local layout (`data/`, gitignored)

```
data/
  corpus/<build_id>/corpus.parquet, diff.parquet       02
  cache/embed/<embed_fp>/{vec_*.npy, tmdb_ids.npy, text_md5.npy, meta.json}
  cache/rerank/<rerank_fp>/pairs.jsonl
  cache/dna/<dna_fp>/{dna.jsonl, raw.jsonl}
  cache/evidence/<ev_fp>/pairs.jsonl
  index/<build_id>/{bm25/, docs.bin, neighbours.parquet}
  staging/<build_id>/                                  export before validation
  site/<build_id>/                                     promoted export = what 10 ships (DEP §2-3)
  runs/<build_id>/{s0..s10}.json, validate.json, logs/
  runs/gpu.lock
```

Caches are keyed by fingerprint, not build id, so they survive across builds. A cleaner (`jobs clean`) keeps the
last two promoted builds (DEP §8) and every cache referenced by them.

## 2. Static data contract

### 2.1 Conflicts between input documents, and the answer proposed here

| # | Topic | Conflict | Proposed answer |
|---|---|---|---|
| C1 | Pool size | 02 measured 279,624 in-pool films after rules 7-9 (DA §2). 03 and 04 size everything on 287,278 (before rules 7-9). | 02's `in_pool` is canonical. 03/04 pool totals scale by 279,624 / 287,278 = 0.973. I reproduced 279,624 (section 2.4). |
| C2 | Story DNA tier | 02 `dense_dna` = 37,841 (adds 7 Indian languages). 04 uses "tier A" = 34,094. | 02's `tier` column decides; 04 timings scale to 37,841. |
| C3 | URL scheme | 10: shards under `data/<build_id>/...` (DEP §2, §4). 02 and 03: file name carries a content hash so unchanged shards keep their URL (DA §4.5, SA §4). | Content-hashed names, not build directories. Both are immutable; hashed names also let browsers keep unchanged shards across builds. 10's service-worker rule becomes "evict cached URLs not listed in the current manifest". The build id stays in the manifest and the audit file. |
| C4 | Manifest | 10: one `manifest.json` with every file's bytes and sha256. 03: manifest with N, avgdl, S and per-file hashes. About 6,000 entries would make the entry file that is fetched `no-cache` on every visit several hundred KB (**Estimate**). | Three levels: small entry `data/manifest.json`; one index per kind with its shard hashes; one audit file `data/v1/builds/<build_id>.json` with 10's full `files` list for the deploy checks. |
| C5 | Neighbour sharding | 03: "one file per block of tmdb_ids", 1,000 films per shard. | `shard = tmdb_id mod 512` for every per-film kind. Range blocks are very uneven; modulo is even and stable as new films arrive (section 2.4). |
| C6 | Compression | 10: binary pre-gzipped, JSON left to Pages compression. 03: binary pre-gzipped. | Pre-gzip every shard, JSON included. The 1 GB limit counts stored bytes, and whether Pages compresses `.json`/octet-stream is Unverified (DEP §1, SA §0). The browser inflates with `DecompressionStream('gzip')`. Only `manifest.json` and kind indexes stay plain. |
| C7 | Published film set | 02: `lexical` tier (93,124) gets BM25/title search. 03 indexed the pool only. | V1 publishes the pool only. `lexical` films are never comparison candidates (DA §3); add them later if 08 wants them in title search. |
| C8 | Overview text | 02 measured a ≤ 200-char excerpt (L2); licensing allows ≤ 600 chars (LIC §3); 04 needs the text in the browser so spans can be shown as quotes (NA §4.1). | Publish `overview_norm` cut at 600 code points at a word boundary, if the owner accepts LIC. Story DNA elements whose span ends past the cut are dropped at export and counted. If overviews are not cleared, the `films` kind ships without `x` and comparisons need precomputed quotes (NA §4.1). |
| C9 | Per-file ceiling | 03: GitHub blocks files over 100 MiB (Sourced). 10: own ceiling 25 MB. | 25 MB (the stricter). |
| C10 | Precomputed comparisons | 04 sizes pairs at k = 20 (~100 MB for 04's tier A, **Estimate**); 03 recommends k = 50 neighbour lists. | Neighbour lists k = 50 for every pool film; `pairs` precomputed for the top 20 of `dense_dna` films only. Other pairs use 04's browser mode with its lower-confidence rule (NA §4.3). Owner/04/06 confirm. |
| C11 | Neighbour record | 03: `u32 id + u8 score`. 03 also wants results marked lexical / semantic / both (SA §4). | Add one `u8 src` flag byte per neighbour (+50 B raw per film, about +20 % raw; gzip effect not measured). A header flag says whether the byte is present, so 03 can drop it without a format change. |
| C12 | First-visit budget | 10: ≤ 5 MB first visit (Estimate ceiling). Showing a neighbour list needs titles for 50 films spread over all shards; a per-shard lookup would cost ~48 shard fetches. | Ship one global `cards` file (title, year, language for every published film): 03 measured 18.2 B/film gzip, so ≈ 5.1 MB at 279,624 (**Estimate**). Load it on the first film page or first keystroke, cache it. It doubles as the title-search list. This exceeds 10's 5 MB first-visit ceiling when combined with the shell; 10 and 08 decide between raising the ceiling, prefix-sharding title search, or showing neighbour ids progressively. |

### 2.2 Published tree

What 07 exports into `data/site/<build_id>/` becomes `_site/data/` (DEP §2).

```
data/manifest.json                               entry point, plain JSON, fetched with cache: "no-cache"
data/v1/builds/<build_id>.json                   audit list: every file, bytes, sha256 (10's checks)
data/v1/cards/cards.<h16>.json.gz                title/year/lang for all published films
data/v1/films/index.<h16>.json                   shard hashes for the kind
data/v1/films/<sss>.<h16>.json.gz                per-film display data, sss = tmdb_id mod 512, 3 digits
data/v1/neighbours/index.<h16>.json
data/v1/neighbours/<sss>.<h16>.bin.gz
data/v1/bm25/index.<h16>.json                    N, avgdl, k1, b, S, tokenizer version, shard hashes
data/v1/bm25/docs.<h16>.bin.gz
data/v1/bm25/<tttt>.<h16>.bin.gz                 tttt = crc32(term) mod 4096, 4 digits
data/v1/dna/index.<h16>.json
data/v1/dna/vocab.<h16>.json.gz                  concept id -> label, df, trope flag (NA §4.1)
data/v1/dna/<sss>.<h16>.json.gz
data/v1/pairs/index.<h16>.json
data/v1/pairs/<sss>.<h16>.json.gz                sss = min(a, b) mod 512
data/v1/lookup/genres.<h16>.json                 19 genre names (DA §5)
data/v1/vectors/bin1024.<c>.<h16>.bin            opt-in dense only, if the owner approves it (SA §3)
```

- `<h16>` = first 16 hex of the sha256 of the file's stored bytes (the gzip bytes for `.gz`). The full sha256 is in
  the audit file. Same bytes, same name, across builds.
- `v1` = data schema major version (section 2.6). Shard numbers are zero-padded so names sort.
- A pair `(a, b)` is stored once, with `a < b`, in shard `a mod 512`. Opening the comparison of X and Y is one
  fetch.
- No file is a bulk dataset in the LIC §2.5 sense: data is split per shard; there is no "all films" download except
  the `cards` list of titles. Whether a single titles file counts as bulk is a question for 10 (cinematic-universe
  ships search indexes, LIC §3).

### 2.3 Formats

JSON for nested, variable records (films, Story DNA, pairs, lookups). Binary for numeric arrays (neighbours,
postings, vectors), where 03 measured binary 40 % smaller than JSON (SA §1).

**Binary header** (all `.bin`, little-endian, 16 bytes, before compression):

| Offset | Type | Field |
|---|---|---|
| 0 | 4 bytes | magic `SFD1` |
| 4 | u8 | kind code: 1 neighbours, 2 bm25 shard, 3 bm25 docs, 4 vectors |
| 5 | u8 | format_version of the kind |
| 6 | u16 | flags (kind-specific bits) |
| 8 | u32 | record count |
| 12 | u32 | shard number |

Varints are unsigned LEB128.

**neighbours** (kind 1). After the header: a directory of `count` entries `(u32 tmdb_id, u32 byte_offset)` sorted
by id (binary search), then per film `u8 n` followed by `n` records `(u32 tmdb_id, u8 score[, u8 src])`.
`score` = fused score of the list, rescaled to 0-255 by the first entry; it orders, it does not measure (03 owns the
definition). `src` bits: 0 BM25, 1 dense, 2 found only in the reverse direction, 3 reranked; present when header flag
bit 0 is set (C11). Raw per film at k = 50 without `src`: 250 B, gzip 154.7 B (**Measured** by 03 on 20,059 lists,
SA §1); directory adds 8 B per film.

**bm25 docs** (kind 3). Per document in internal doc order (sorted by tmdb_id): `u32 tmdb_id, u16 doc_length`
(SA §2). Doc id = position.

**bm25 shard** (kind 2). Per term, sorted by term bytes: `term` UTF-8 then `0x00`, `varint df`, then `df` postings
`(varint doc_gap, u8 tf)`; tf capped at 255. Shard = IEEE CRC-32 (zlib `crc32`) of the term's UTF-8 bytes mod 4096.
The tokenizer (lowercase ASCII `[a-z0-9]+`, length ≥ 3, P0 stopwords, no stemming) is versioned in the kind index;
the JS and Python tokenizers must pass the same golden tests (SA §2, 03 owns them). IDF is computed in the browser
from `df` and N.

**vectors** (kind 4, opt-in only). Binary-quantised d1024, 128 B per film, in `docs` order (SA §3.1). Stored
**uncompressed**: the bytes are near-random, so gzip saves little (**Estimate**, SA §3.1). 36.8 MB at 287,278
(SA) ≈ 35.8 MB at 279,624 (**Estimate**) exceeds the 25 MB ceiling, so it is split into chunks `<c>` of at most
65,536 films (8 MB each), 5 chunks.

**films** (JSON array, one object per film, sorted by id). Keys are short (02's L-variants, DA §5):
`id`, `t` title, `ot` original title if different, `y` year, `l` language, `g` genre ids, `rt` runtime, `d` up to two
director names, `x` overview ≤ 600 chars (C8), `m` first 8 hex of `text_md5`, `tr` tier. Fields allowed are exactly
those in `config/site.toml` (section 3).

**cards** (JSON): columnar arrays `{"id":[...],"t":[...],"y":[...],"l":[...]}` sorted by id. Columnar keeps keys
out of every record.

**dna** (JSON array): 04's compact form, `{"i","m","v","e"}`, offsets converted to UTF-16 code units (NA §4.1-4.2).

**pairs** (JSON array): one object per precomputed comparison, `{"a","b", ...}`. The body (label, matches,
differences, spans, confidence) is 06's evidence schema and 04's comparison output. 07 defines only the container,
keys `a`, `b` and the sort order.

**kind index** (plain JSON): `{"kind","format_version","shards":M,"key":"tmdb_id mod 512","hashes":["<h16>",...]}`
plus kind parameters (bm25: `N, avgdl, k1, b, tokenizer`; neighbours: `k`, `src_present`; dna: `prompt_version`,
`vocab`). Hash list for 4,096 BM25 shards ≈ 78 KB raw (**Estimate**, 4,096 × 19 B); loaded on the first free-text
query.

### 2.4 Shard sizing (Measured key spread; sizes Estimate)

```sh
S=<scratch>; sqlite3 $S/work.db < pipelines/corpus/p1/pool_flags.sql
sqlite3 $S/work.db "with b as (select tmdb_id % 512 k, count(*) n from fr where primary_reason='in_pool' group by 1)
                    select count(*), min(n), max(n), avg(n) from b"
```

| Key | Shards | Films per shard min / max / mean |
|---|---|---|
| `tmdb_id / 5000` (range) | 376 | 30 / 2,795 / 743.7 |
| `tmdb_id / 2000` (range) | 938 | 7 / 1,366 / 298.1 |
| `tmdb_id mod 256` | 256 | 1,022 / 1,191 / 1,092.3 |
| **`tmdb_id mod 512`** | 512 | **471 / 611 / 546.1** |
| `tmdb_id mod 1024` | 1,024 | 223 / 317 / 273.1 |

All **Measured** (my run of 02's SQL in the scratch dir, 2026-12-22; in-pool count 279,624 and tmdb_id range
3-1,879,062 match DA §2). Range keys are uneven by a factor of ~100; modulo keys are within ±13 % of the mean at 512.

Per-shard and per-kind sizes at `mod 512` (all **Estimate**: measured per-film bytes from the cited doc × films):

| Kind | Per film (gzip) | One shard | Kind total | Basis |
|---|---|---|---|---|
| cards | 18.2 B | (one file) | ≈ 5.1 MB | SA §1 |
| films with `x` ≤ 600 | ≤ 201.2 B (L3 full overview, upper bound) | ≤ 110 KB | ≤ 56.3 MB | DA §5 |
| neighbours k = 50 | 154.7 B + directory | ≈ 88 KB | ≈ 43.3 MB (+ `src` byte, unmeasured) | SA §1 |
| bm25 S = 4,096 + docs | - | median 3.2 KB, max 41.8 KB | 19.6 MB (**Measured** on 287,278) | SA §2 |
| dna, `dense_dna` only | 80-120 B | 6-9 KB | 3-4.5 MB | NA §4.2 scaled to 37,841 |
| dna, whole pool | 80-120 B | 44-66 KB | 22-34 MB | NA §4.2 |
| pairs, `dense_dna` × top 20 | ≈ 3 KB | ≈ 220 KB | ≈ 114 MB | NA §4.3 (unmeasured there), scaled to 37,841 |
| vectors (opt-in) | 128 B raw | 8 MB chunk | ≈ 35.8 MB | SA §3.1 |
| **Total, all kinds, whole-pool DNA** | | | **≈ 310 MB** | within 10's 700 MB ceiling (DEP §6) |

File count: 4 per-film kinds × 512 + 4,096 BM25 + ~20 others ≈ 6,170. Whether a Pages deploy of that many files fits
the 10-minute limit is **Unverified** (SA §2 raised the same question at ~4,400). Fallback: BM25 S = 1,024 (17.5 MB,
**Measured** by 03) removes 3,072 files at ~2.3× the bytes per query.

A first film page in a cold cache fetches one shard each of films, neighbours, dna (≈ 0.2 MB) plus `cards`
(≈ 5.1 MB once). See C12.

### 2.5 Manifest (`data/manifest.json`)

Merges 10's schema (DEP §4), 03's index fields (SA §4) and 04's provenance (NA §4.1).

```json
{
  "schema_version": 1,
  "build_id": "2026-12-15-1a2b3c4d",
  "snapshot_date": "2026-12-15",
  "source": {"name": "tmdb", "built_utc": "2026-12-15T04:15:51+00:00"},
  "code_commit": "<40 hex>",
  "created_utc": "<from first S0 record>",
  "public": false,
  "models": {
    "embedder": {"id": "Qwen/Qwen3-Embedding-0.6B", "revision": "<HF commit>", "dims": 1024},
    "reranker": {"id": "Qwen/Qwen3-Reranker-0.6B", "revision": "<HF commit>"},
    "llm": {"id": "qwen2.5:7b", "digest": "845dbda0ea48"},
    "browser_query_model": null
  },
  "pipelines": {"bm25_tokenizer": "v1", "fusion": "rrf-60-bidir", "story_dna_prompt": "v1",
                "story_dna_schema": "0.1", "concept_vocab": "<version>", "evidence_rules": "<version>",
                "tropes_sha256": "<hex>"},
  "counts": {"published_films": 279624, "neighbour_lists": 279624, "dna_films": 37841, "pairs": 0},
  "licence_review": {"doc": "docs/architecture/licensing.md", "accepted_by_owner": null},
  "fields_published": ["id", "t", "ot", "y", "l", "g", "rt", "d", "x", "m", "tr"],
  "attribution": "This product uses the TMDB API but is not endorsed or certified by TMDB.",
  "kinds": {
    "cards":      {"format_version": 1, "file": "v1/cards/cards.<h16>.json.gz"},
    "films":      {"format_version": 1, "index": "v1/films/index.<h16>.json"},
    "neighbours": {"format_version": 1, "index": "v1/neighbours/index.<h16>.json"},
    "bm25":       {"format_version": 1, "index": "v1/bm25/index.<h16>.json"},
    "dna":        {"format_version": 1, "index": "v1/dna/index.<h16>.json"},
    "pairs":      {"format_version": 1, "index": "v1/pairs/index.<h16>.json"}
  },
  "audit": {"file": "v1/builds/2026-12-15-1a2b3c4d.json", "sha256": "<64 hex>"},
  "totals": {"files": 0, "bytes": 0}
}
```

Rules:
- Model ids are pinned by commit (HF revision) or digest (Ollama); a tag alone is rejected by validation.
- `browser_query_model` is null unless the owner approves opt-in dense search (SA §7); then it names the exact ONNX
  repo, revision and file, and must equal the offline `embedder` family.
- Counts and the numbers above are illustrative values from DA, not a real build.
- The audit file holds 10's `files` list: `{"path","bytes","sha256"}` for every file except `manifest.json` itself,
  plus `totals`. 10's deploy check (DEP §5) reads it.
- `public: true` only when `licence_review.accepted_by_owner` is a date (DEP §4).

### 2.6 Versioning and compatibility between `web/` and data

- **Immutable URLs.** Every file except `data/manifest.json` has its content hash in the name and never changes.
  The manifest is fetched with `cache: "no-cache"` (DEP §4, §7).
- **schema_version** (integer, also the `v1` path segment) changes on any breaking change: path scheme, shard key
  function, shard count, binary layout, removed or renamed field, changed meaning of a field.
- **format_version** per kind changes on additive or compatible changes inside a kind (a new optional JSON key, a new
  header flag bit). Readers ignore unknown JSON keys and unknown flag bits, and reject a `format_version` higher than
  they know.
- **web/ declares** `SUPPORTED_SCHEMA` (e.g. `[1]`) and the highest `format_version` it reads per kind. The deploy
  pointer `web/data-release.json` (DEP §3) records the build id and schema version each code commit expects; 10's
  workflow fails if the manifest's `schema_version` is not in `SUPPORTED_SCHEMA` or a kind's `format_version` is too
  new.
- **At runtime**, if the fetched manifest has an unsupported schema (old cached app shell after a deploy), the page
  reloads once to get the new shell; if it still does not match, it shows "site is updating" and renders no data.
- **Mid-deploy 404.** If a shard returns 404, the app refetches the manifest and retries once; a changed build id
  means the shell or data changed under it.
- A schema bump ships only together with 08's matching reader in the same deploy; 00 schedules it.

### 2.7 As implemented (proof slice, 2026-12-22)

Precisions the code fixed where 2.3-2.5 were silent. Readers must follow these.

1. **Optional film keys are omitted, not null.** Always present: `id, t, l, x, m, tr`. Omitted when unknown or
   empty: `ot` (also when equal to `t`), `y`, `g`, `rt`, `d`. `m` is the first 8 hex of the MD5 of the **full**
   normalised overview, not of `x`. `cards.y` is `null` where the year is unknown (columnar arrays must align).
2. **Overview cut.** Over 600 code points: cut at the last space at or before 600 and strip trailing spaces; no space
   in the first 600 code points: hard cut at 600. Nothing is appended, so `x` is always a prefix of the overview.
   There is no "was cut" key (not on the allow-list); the films index records the count as `x_cut`.
3. **neighbours** directory `byte_offset` is absolute from the start of the uncompressed file.
4. **bm25 shard** postings: the first `doc_gap` is the doc id itself; each next gap is `doc - previous doc`.
5. **Empty shards.** A shard with no records has no file; its entry in the kind index `hashes` is `null`. For
   bm25 this means "no term of the index falls in this shard": do not fetch, treat every query term there as
   absent. Kind indexes also carry `pattern` (e.g. `v1/films/{sss}.{h16}.json.gz`).
6. **Kind index extras.** films: `x_max_chars`, `x_cut`, `records`. neighbours: `k`, `src_present`, `fusion`,
   `nb_fp`, `src_bits`, `lists`. bm25: `docs` (path of the docs file, relative to `data/`), `N`, `total_dl`,
   `avgdl` (= total_dl / N, unrounded), `k1`, `b`, `tokenizer`, `stopwords`, `terms`, `postings`, `idf`, `score`.
7. **lookup** is a manifest kind: `"lookup": {"format_version": 1, "genres": "v1/lookup/genres.<h16>.json"}`,
   plain JSON object `{"<genre id>": "<name>"}`.
8. **Absent kinds.** A kind with no data in the build (proof slice: `dna`, `pairs`) is left out of `kinds`; counts
   say 0. Readers treat a missing kind as "not available in this build".
9. **Manifest extras.** `dirty`, `test_only`, `test_only_reasons`, `inputs` (`corpus_build_id`, `slice`),
   `pipelines.nb_fp`, `pipelines.embed_fp`, `counts.overview_cut`. Unused models are `null`.
   `totals` = every file except `manifest.json` (audit file included).
10. **Audit file** lists every file except `manifest.json` **and itself** (it cannot hold its own hash);
    `manifest.audit.sha256` covers it. It also carries per-kind `files`, `stored_bytes`, `raw_bytes`.
11. **Test builds.** Sample (`-s<N>`) and dirty builds get `test_only: true`, `public: false`. S10 promotes them to
    `data/site/` only with `--allow-test` (proof-slice exception to 1.3; reported to 00, no ADR changed).
12. **Poster `p`** (owner decision 2026-12-22: hot-linked from `image.tmdb.org`, never rehosted). Optional films key,
    omitted when null: the TMDB file name only (e.g. `/abc.jpg`), checked against `config/site.toml`
    `[validate] film_p_pattern`; values that fail are dropped and counted (`p_dropped_invalid`). The browser builds
    `https://image.tmdb.org/t/p/{size}{p}` in code. Films `format_version` is now **2** (2.6: a new optional key
    bumps the kind's format version). Films index adds `p_published`, `p_dropped_invalid`, `p_url`; manifest
    `counts.films_with_p`. Count keys avoid the denied `^poster` key pattern.

### 2.8 Schema 2: ADR 0005 families (P2A 50,000-film proof, 2026-12-22)

Schema 2 implements ADR 0005 (every explorable film gets a record and a title entry; comparison data stays
pool-only). Schema 1 (2.2-2.7) is unchanged and still built for `proof-s5000` (its 5,119 data files are
byte-identical to build `2026-12-15-8150f71e-s5000`, Measured in P2A-07). Built by
`python -m storyforensics.export all --slice proof-s50000 --allow-test`. Everything below is what the code writes.

**Paths.** Root segment `v2/` (2.6: shard count and scope changes are breaking). All other rules of 2.2 hold
(content-hashed names, pre-gzipped shards, plain manifest and kind indexes, audit at `v2/builds/<build_id>.json`).

```
data/manifest.json
data/v2/builds/<build_id>.json
data/v2/cards/cards.<h16>.json.gz                 pool films only (titles for neighbour lists)
data/v2/films/index.<h16>.json
data/v2/films/<s..>.<h16>.json.gz                 every film; s = tmdb_id mod films shards
data/v2/titles/index.<h16>.json                   title index: leaf ranges + hashes
data/v2/titles/<n..>.<h16>.json.gz                leaf n
data/v2/neighbours/index.<h16>.json
data/v2/neighbours/<s..>.<h16>.bin.gz             pool films only; s = tmdb_id mod neighbours shards
data/v2/bm25/index.<h16>.json
data/v2/bm25/docs.<h16>.bin.gz
data/v2/bm25/<t..>.<h16>.bin.gz                   t = crc32(term) mod bm25 shards
data/v2/lookup/genres.<h16>.json
```

**Shard counts are build parameters.** Every kind index carries `shards` and `key` (e.g. `"tmdb_id mod 84"`).
The shard number in a file name is zero-padded to `len(str(shards - 1))` digits (512 -> 3, 4096 -> 4, 84 -> 2,
160 -> 3, 2048 -> 4); `pattern` shows it (`{ss}`, `{ttt}`). The manifest records them:
`"partition": {"schema": 2, "films_mod", "nb_mod", "bm25_shards", "title_cap_bytes", "full_scale": {...},
"scale_note"}`. Profiles: `proof-s50000` = films 84, neighbours 21, bm25 160 (scaled so per-shard bytes match the
full build: 2,048 x 50,000 / 1,219,849 = 83.9; 512 x 11,485 / 279,624 = 21.0; 4,096 x 1,006,939 / ~25.8 M postings
= 159.9); full E1 = films 2,048, neighbours 512, bm25 4,096 (`FULL_V2`). CLI overrides: `--films-mod --nb-mod
--bm25-shards --title-cap`. The partition and the title rules are part of `export_fp`, so they change the build id.

**Manifest (schema 2 additions).** `schema_version: 2`; `kinds.films.format_version: 3`; new
`kinds.titles: {"format_version": 1, "index": "v2/titles/index.<h16>.json"}`; `partition` (above);
`scope: {"films", "titles", "cards", "neighbours", "bm25", "pool_tiers"}` (strings, plus the pool tier list);
`counts` adds `pool_films`, `bm25_docs`, `title_entries`, `title_leaves`, `cards`.

**films format 3.** Same keys as format 2 (2.7 points 1, 2, 12). Changes: (1) records exist for every film of the
slice, not only the pool; (2) `tr` can be `lexical` or `none` as well as `dense`/`dense_dna`; (3) **pool flag:**
a film is in the analysed pool iff `tr` is in the films index `pool_tiers` (`["dense", "dense_dna"]`); no new key,
so the allow-list is unchanged; (4) `x` is always present but can be `""` (no overview, 7,510 of 50,000; or
withheld, below); (5) films index adds `pool_tiers`, `pool_records`, `x_empty`, `x_withheld_denied_string`.
**Withheld overview:** if the cut overview contains a `[deny] string_patterns` match (IMDb-like id), `x` is `""`
and counted. One film in the 50K sample (1859725) quotes an IMDb id in its overview.

**cards (format 1, scope changed).** Pool films only. A non-pool film is never a neighbour, so neighbour lists stay
covered; BM25 results and title search are **not** covered by cards in schema 2.

**neighbours, bm25 (format 1, unchanged layout).** Neighbour lists only for pool films (a non-pool film's id is
absent from its shard's directory: "no list"). BM25 covers published films with `len(overview) >= 40` code points
(03's scope); its index adds `scope`, `min_overview_chars`, `terms_withheld_denied_string`. `N` is the number of
BM25 docs (40,478), not the number of films (50,000). A BM25 term matching a denied string pattern is dropped
(one term, `tt36983916`, in the 50K sample); document lengths are unchanged, so scores of other terms are unchanged.

**titles format 1 (new kind).**
- Normalisation `title_norm_v1`: lowercase (Unicode default; JS `toLowerCase()`), then U+03C2 -> U+03C3; NFKD;
  drop every code point of general category `M*`; every code point not `L*`/`N*` becomes a space; collapse runs of
  spaces; trim. Golden cases: `tests/unit/export/golden/title_norm_v1.json` (35 strings incl. Turkish dotted I,
  final sigma, full-width, Devanagari, Hangul, astral CJK, emoji, ligatures).
- Keys of a film: `norm(t)`, `norm(ot)`, and every form left after removing one leading article at a time while
  an article (index `articles`) is followed by a space and a non-empty rest ("the a team" -> "the a team",
  "a team", "team"). The query is **not** stripped.
- Leaves: all (key, film) entries sorted by key in **code-point order**, then id; cut greedily into consecutive
  leaves of at most `cap_bytes` (65,536) gzip bytes, never between equal keys. Leaf k holds keys in
  `[lo_k, lo_(k+1))`; `lo_0 = ""`. A leaf is columnar JSON `{"id":[...],"t":[...],"ot":[...],"y":[...]}`, each film
  once, sorted by id; `ot` null when absent or equal to `t`; `y` null when unknown. Keys are not stored.
- Index: `{"kind":"titles","format_version":1,"norm":"title_norm_v1","articles":[...],"leaf_rule":"key-range-v1",
  "order":"code points","cap_bytes":65536,"pattern":"v2/titles/{nn}.{h16}.json.gz","films","entries","keys",
  "oversize":[lo...],"leaves":[[lo, h16, n_films], ...]}`. Leaf file = `v2/titles/<k zero-padded to
  len(str(len(leaves) - 1))>.<h16>.json.gz`.
- Lookup: `q = norm(input)`; if empty, nothing. `k0` = last leaf with `lo <= q` (code-point comparison); then every
  next leaf while its `lo` starts with `q`. Read the first one or two of these; if there are more, the result is
  partial ("keep typing"). A film matches if any of its keys (recomputed from `t`, `ot`) starts with `q`.
- Why not ADR 0005's "2-character prefix buckets": at 50,000 films they gave 5,128 leaves with a median of 1 entry
  (Measured, P2A-07): titles in many scripts make many distinct 2-character prefixes.

**Validation (S9) for schema 2.** All schema-1 checks, re-scoped: pool flag (`tr` in `pool_tiers` iff `in_pool`);
cards = pool; I5 lists = pool films exactly; I4 docs = films with overview >= 40 in id order; E2 withheld overviews
and BM25 terms counted; partition = build parameters and `len(hashes) = shards`; G1 golden file chosen per slice
(`experiments/retrieval/p1s/golden/bm25_<slice with _>.json`, must exist); T1 leaf <= cap; T2 every leaf holds exactly
the films with a key in its range, columns equal the corpus; T3 every key of every film is found by the lookup;
T4 counts and norm version. Title keys are checked against `config/site.toml [fields] titles` when 10 adds it, until
then against `{id, t, ot, y}` of the films list.

### 2.9 Schema 2, P2B revision: labels, BM25 format 2, no cards (2026-12-23)

Owner approval 2026-12-23 (fix payload issues A, B, C of P2A-07). Still `schema_version: 2` and the `v2/` root; the
affected kinds bump `format_version`. Readers must check `format_version` per kind (2.6). Everything below is what
the code writes (`src/storyforensics/export/`, build `2026-12-15-8f9d318f-s50000-dirty`). Section 2.8 still holds
except where this section changes it. Schema 1 (2.2-2.7) is unchanged: its 5,119 data files are byte-identical to
build `2026-12-15-8150f71e-s5000` (Measured, P2B-07).

**Summary of changes against 2.8**

| Kind | 2.8 (P2A) | 2.9 (P2B) |
|---|---|---|
| `bm25` | format 1: term shards (doc id gaps, tf) + `docs.<h16>.bin.gz` (doc id -> tmdb_id, dl) | **format 2**: postings carry tmdb_id, tf and dl; **no docs file**; index has no `docs` key |
| `labels` | - | **new kind, format 1**: id -> t, y, l, p, tr for every film, `tmdb_id mod labels_mod` |
| `poollabels` | - | **new kind, format 1** (option B2, 00 decision 2026-12-23): id -> t, y, l for pool films only, `tmdb_id mod pool_labels_mod`; titles of neighbour rows |
| `cards` | one pool-only file, kind `cards` in the manifest | **removed** from schema 2 (manifest has no `kinds.cards`) |
| `films`, `titles`, `neighbours`, `lookup` | format 3, 1, 1, 1 | unchanged (same bytes for the same inputs) |
| partition | `films_mod, nb_mod, bm25_shards, title_cap_bytes` | adds `labels_mod`, `pool_labels_mod`; full scale bm25 **4,096**, labels 2,048, poollabels **512**; proof-s50000 bm25 **160** (P2B first cut these to 2,048 / 80; the owner restored them 2026-12-24), labels **84**, poollabels **21** |

**Manifest.** `kinds.labels = {"format_version": 1, "index": "v2/labels/index.<h16>.json"}`; `kinds.bm25.format_version
= 2`; no `kinds.cards`. `scope.labels = "every film of the slice"` (replaces `scope.cards`). `counts.labels` = number of
labels rows (= `published_films`; replaces `counts.cards`). `partition.labels_mod`, `partition.pool_labels_mod` and `partition.full_scale` =
`{"films_mod": 2048, "nb_mod": 512, "bm25_shards": 4096, "title_cap_bytes": 65536, "labels_mod": 2048,
"pool_labels_mod": 512}`. `kinds.poollabels = {"format_version": 1, "index": "v2/poollabels/index.<h16>.json"}`;
`scope.poollabels = "pool films only"`; `counts.poollabels` = pool films.
`fields_published` is unchanged (labels keys are films keys).

**labels format 1 (new kind; fixes B and C).**
- Path `v2/labels/<s>.<h16>.json.gz`, `s = tmdb_id mod shards`, zero-padded to `len(str(shards - 1))` digits (84 -> 2,
  2048 -> 4). Empty shard: `null` hash, no file (2.7 point 5).
- Content: columnar JSON, keys in this order: `{"id":[...],"t":[...],"y":[...],"l":[...],"p":[...],"tr":[...]}`,
  all arrays the same length, sorted by `id`, each film of the slice exactly once.
- Values are the film's films record values: `t` title, `y` year or `null`, `l` original language, `p` poster file
  name or `null` (same `film_p_pattern` rule as films; build the URL from `p_url`), `tr` tier. Pool flag: a film is
  in the analysed pool iff `tr` is in the labels index `pool_tiers` (same rule as films, 2.8).
- Index: `{"kind":"labels","format_version":1,"shards","key":"tmdb_id mod <shards>","pattern":"v2/labels/{ss}.{h16}.json.gz",
  "columns":["id","t","y","l","p","tr"],"records","pool_tiers","pool_records","p_published","p_url","hashes":[...]}`.
- Lookup: fetch the shard `id mod shards`, find `id` in the `id` array (sorted; binary search or a map), read the
  same index in every column. A missing id means "not published".
- Use: titles, years, language, posters and pool flag for every list row (neighbour rows, BM25 result rows, title
  search results, compare picks) and the Explore wall. Fetch the films shard only when the full record (`x`, `d`,
  `g`, `rt`, `ot`, `m`) is needed: the film page, or a row's synopsis snippet.
- Why one family keyed like films, and not labels inside neighbour shards or pool-only labels (P2B-07, Measured at
  50K): labels inline in each neighbour list cost ≈ 228 B (top 10) to ≈ 851 B (all 50) gzip per list, ≈ 64-238 MB
  at full; a single all-film family at the films modulus is 38.45 B/film, ≈ 23 KB per shard at full scale, and
  serves every list type.

**poollabels format 1 (new kind; option B2, 00 decision 2026-12-23).**
- Path `v2/poollabels/<s>.<h16>.json.gz`, `s = tmdb_id mod shards` (21 at 50K, 512 at full; same scaling as
  neighbours), zero-padded to `len(str(shards - 1))` digits. Empty shard: `null` hash, no file.
- Content: columnar JSON `{"id":[...],"t":[...],"y":[...],"l":[...]}`, keys in this order, arrays the same length,
  sorted by `id`. Exactly the pool films (every row is a pool film; no `tr`, no `p`). Values = the films record
  (`y` `null` when unknown).
- Index: `{"kind":"poollabels","format_version":1,"shards","key","pattern","columns":["id","t","y","l"],"records",
  "use","hashes"}`.
- Why no `p`: 18.39 B/pool film without it, 39.90 B with it (Measured at 50K); the neighbour table shows no
  posters. Shard ≈ 10.0 KB at 50K (Measured, median 9,977 B) and ≈ 10.0 KB at full (Estimate).
- **Which kind for which rows (08):**

  | Rows | Read | Why |
  |---|---|---|
  | Neighbour list rows (film page, compare "films like this") | `poollabels` | every neighbour is a pool film; ≈ 10 KB per shard instead of ≈ 23 KB |
  | BM25 result rows, title-search results (posters), compare picks, Explore wall | `labels` | may be non-pool films; need `p` and the pool flag `tr` |
  | Film page header, row synopsis snippet (`x`), director (`d`), genres | `films` | full record |

  A neighbour row that needs a poster later can read `labels` for that row only.

**Explore wall (replaces the pool `cards` list).** Labels shard `k` is a wall page: its pool films (`tr` in
`pool_tiers`; 147 in shard 0 at 50K, ≈ 136 per shard at full, Estimate) with titles and posters, from one file.
Next page = next shard. There is no file with every pool title any more, so language/decade filters and sorting
over the whole pool are not available from data alone; a filter can apply to the loaded pages. A browse family
(section 6, B-min) would restore whole-pool ordering later. 08 decides the UX.

**bm25 format 2 (fixes A).**
- Term shard file: binary header (2.3) with kind 2, **format_version 2**, flags 0, count = terms in the shard, shard
  number. Then per term, sorted by UTF-8 bytes:
  `term UTF-8, 0x00, varint df,` then three columns of `df` values each:
  1. `df` x varint **tmdb_id gap**: the first is the tmdb_id itself, each next is `id - previous id` (ids strictly
     ascend, so every gap after the first is >= 1);
  2. `df` x u8 **tf** (capped at 255);
  3. `df` x varint **dl**: the document's length in tokens (exact, same value as format 1's docs file).
  Varints are unsigned LEB128. The file must end exactly after the last term.
- Index (`v2/bm25/index.<h16>.json`): as 2.8 but **no `docs` key**; adds `"doc_key": "tmdb_id"` and
  `"posting_layout"` (a one-line description). `N` (number of BM25 documents), `total_dl`, `avgdl = total_dl / N`,
  `k1`, `b`, `tokenizer`, `stopwords`, `idf`, `score` are unchanged. `shards` = 160 at 50K, 4,096 at full.
- Scoring is unchanged and exact: `idf = ln(1 + (N - df + 0.5) / (df + 0.5))`; per posting
  `idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl))`; sum over distinct query terms; results are tmdb_ids
  directly. A cold query reads the bm25 index and the term shards of the query, nothing else. G1 golden queries
  pass from the format 2 shards (Measured, S9 54/54).
- Documents with no indexed token (dl = 0) appear in no posting list; they still count in `N` and `total_dl`.

**Validation (S9) additions.** Kinds present (schema 1: `cards`, no `labels`/`poollabels`; schema 2: `labels` and `poollabels`, no `cards`); bm25
format and docs file (1 with, 2 without); E1 labels keys on `[fields] labels` (until 10 adds it: the films keys
`id,t,y,l,p,tr`); E1 poollabels keys on `[fields] poollabels` (fallback `id,t,y,l`); PL1 every pool film exactly
once and no other film, right shard, aligned, sorted, no orphan file; PL2 columns = films record, index counts;
L1 every film once, in shard `id mod shards`, columns aligned, sorted, no orphan file; L2 columns =
the films record, `p` matches `film_p_pattern`; L3 index counts and pool flag; E8 bm25 postings = 03's parquet mapped
through `docs.parquet` (tmdb_id and dl per posting); I4 `N`, `total_dl` = 03's docs; partition includes
`labels_mod`.

**Sizes (P2B-07; 50K Measured, full E1 Estimate).** labels 38.45 B/film (84 shards, median 22,910 B, max 24,930 B)
-> ≈ 46.9 MB / 2,049 files at full. bm25 format 2: 3.936 B/posting at 50K (real ids; the 50K sample is sparse in id
space, so gaps are larger than at full); 3.227 B/posting with full-scale id density (scratch simulation, Estimate)
-> ≈ 79 MB / 4,097 files at full (term shard ≈ 19 KB; upper bound ≈ 97 MB at 3.936 B). cards (-4.2 MB) and the docs
file (-3.6 MB) are gone. poollabels 18.39 B/pool film -> ≈ 5.1 MB / 513 files at full. Full E1 total ≈ 443 MB
(upper ≈ 460 MB), ≈ 9,855 files, ≈ 9,900 with `web/` (Estimate; 7,807 with the earlier 2,048 term shards). That leaves
about 100 files under the 10,000-file guard. The bm25 index is ≈ 78 KB raw at full (Estimate; was ≈ 39 KB).

## 3. Validation (S9, fails the build; runs on `staging/<build_id>/` before promotion)

Stage-level input checks (fail the stage that produced the data):

| # | Check | Source of the rule |
|---|---|---|
| I1 | Corpus rows = `_meta.films` (1,287,230 for this snapshot); `tmdb_id` unique; no row dropped; same text gives same md5 across builds | DA §1 |
| I2 | Pool and tier counts reproduce for this snapshot (279,624; 37,841 `dense_dna`) unless the rules changed with a recorded decision | DA §2-3 |
| I3 | Embeddings: one vector per pool film, finite, unit norm within tolerance; `meta.json` fingerprint = `embed_fp` | DA §4 |
| I4 | BM25: doc count = published films; total postings match the build's own count; tokenizer golden tests pass | SA §2 |
| I5 | Neighbours: every pool film has exactly k (or fewer, recorded); no self; every id published | SA §1 |
| I6 | Story DNA: every span satisfies `overview_norm[start:end] == quote`; no dangling character ids; no DNA for films with `overview_len < 150`, boilerplate or non-narrative flags | NA §1.2 |
| I7 | Pairs: both ids published; label in the seven allowed labels (AGENTS.md); each pair lists similarities **and** differences with spans; "not in source" never used as a difference | AGENTS.md, NA §3.4 |

Export checks:

| # | Check |
|---|---|
| E1 | **Field allow-list.** Every JSON key at every depth, and every binary kind's declared fields, is in the allow-list in `config/site.toml`, which 10 copies from LIC §3. `fields_published` in the manifest equals the set actually written. |
| E2 | **No IMDb data.** No key matching `imdb*`, `rating`, `votes`; no string value matching `\btt\d{7,8}\b`. `imdb_id` is a corpus join key only (DA §1) and never reaches the exporter's input view. |
| E3 | **No restricted TMDB fields** unless the owner decided otherwise: no `vote_count`, `popularity`, `tagline`, image paths (LIC §3, §4 recommends no images in V1). |
| E4 | **Overview length** `x` ≤ 600 code points (LIC §3). Spans converted to UTF-16 still select the same quote from the published `x`; elements cut off by truncation counted in the report. |
| E5 | **No Wikipedia-derived content** unless the owner approved the source; if approved, it lives in separate files with per-text attribution (LIC §3, share-alike). |
| E6 | **Denylist** of file types under the export: `*.sqlite`, `*.parquet`, `*.npy`, `*.jsonl`, `.env*`, `*.pem`, images (DEP §5). |
| E7 | **Hashes.** For every file: name hash = sha256 of bytes (first 16 hex); audit file lists it with matching bytes and sha256; no unlisted files; every hash referenced by an index exists. |
| E8 | **Round trip.** Every shard decompresses, parses with the reference reader, and its records equal the source rows (sampled 1 % plus all shards of a fixed test-film list). |
| E9 | **Determinism.** Re-export of 10 random shards from the same inputs gives identical bytes. |
| E10 | **Size budget.** Total ≤ 700 MB and ≤ 1 GB hard; every file ≤ 25 MB; per-kind totals within the budget table 10 fills (DEP §6); file count reported against the deploy-time limit. |
| E11 | **Licence gate.** `public: true` requires `licence_review.accepted_by_owner` non-null; otherwise the build is tagged local-preview only. |
| E12 | **Provenance.** Model ids pinned by revision or digest; `code_commit` is clean (not `-dirty`); `snapshot_date` present. |

10's deploy workflow repeats E7, E10 and E6 on the assembled `_site/` (DEP §5). That repetition is intended.

## 4. Module layout proposal (design only, no code)

```
src/storyforensics/
  storage/                 07
    paths.py               data/ layout, build and cache directories
    source.py              read-only SQLite connector (mode=ro enforced, refuses writable URIs)
    atomic.py              tmp-write, fsync, rename; append-only JSONL with key index
  jobs/                    07
    fingerprint.py         canonical JSON, sha256, build_id
    stage.py               Stage protocol: name, inputs(), fingerprint(), run(ctx), verify(ctx)
    runner.py              DAG order, skip-if-recorded, gpu.lock, run records, --sample profile
    registry.py            binds stages to owners' functions: data (02), retrieval (03), narrative (04), evidence (06)
    cli.py                 python -m storyforensics.jobs build | status | verify | clean
  export/                  07 (proposed; replaces the api/ slot, see below)
    layout.py              shard key (tmdb_id mod 512, crc32 mod 4096), content-hashed names
    binfmt.py              header, LEB128 varint, writers and a reference reader for every binary kind
    jsonfmt.py             canonical JSON and deterministic gzip
    kinds/                 cards, films, neighbours, bm25, dna, pairs, vectors (one writer each)
    manifest.py            entry manifest, kind indexes, audit file
    allowlist.py           loads config/site.toml; field and denylist rules
    validate.py            checks I1-I7 hooks and E1-E12
tests/storage/, tests/jobs/, tests/export/
  golden/                  small fixed shards + expected decoded JSON; 08's JS readers test against the same files
```

- Stages contain no domain logic; they call functions owned by 02, 03, 04 and 06 in their own packages and pass
  paths and fingerprints.
- The golden files are the cross-language contract: Python writes them, Python and JS readers must decode them to
  the same JSON. 09 adds them to integration tests.
- `docs/agents/FILE_OWNERSHIP.md` lists `src/storyforensics/{api,storage,jobs}/` for 07. Under ADR 0002 there is no
  API. Request to 00: replace `api/` with `export/` for 07.
- Proposed new config `config/build.toml` (stage parameters: k, shard counts, model revisions, fusion settings).
  10 owns `config/site.toml` (DEP §2); ownership of `config/build.toml` is for 00 to assign.

## 5. Open items and dependencies

1. 03: confirm `mod 512` neighbour shards (C5), the `src` byte (C11), and the score definition.
2. 08: confirm the reader contract (header, LEB128, UTF-16 offsets), `DecompressionStream` use, and the
   runtime compatibility behaviour (2.6). Browser support of `DecompressionStream` is Unverified here.
3. 10: accept content-hashed names instead of build-id directories (C3) and the three-level manifest (C4); copy the
   LIC field table into `config/site.toml`; decide the `cards` first-visit question (C12) and whether a titles list
   counts as bulk.
4. 04/06: pair body schema and the k for precomputed pairs (C10); 06 rules version string.
5. 02: build the Python corpus with the columns DA §1 lists (`meta_hash`, `embed_input_md5`, `tier`).
6. Owner: licensing acceptance (gates `x`, DNA and pairs), opt-in dense search (gates `vectors`).
7. Unverified items that a first private test deploy must measure: deploy time with ~6,000 files, Pages
   compression of `.json.gz` served as-is, `DecompressionStream` in target browsers.
8. Owner decision 2026-12-22: visitors explore all films, lazy-loaded. Sizing proposal in section 6.
9. P2A (2026-12-22): schema 2 built and measured at 50,000 films (2.8; `docs/agents/reports/P2A-07-backend-architect.md`).
   Open: BM25 docs file is ~3.6 MB at full scale (Estimate) and is fetched on the first query; result rows fetch
   one films shard each. Proposals in the P2A-07 report; need 03, 08 and 00.
10. P2B (2026-12-23): A, B, C fixed in the exporter (section 2.9): bm25 format 2, labels kind, no cards. Open: 08
    reader (2.9), 10 `[fields] labels` and a `p` value check for labels in `check_site.py`; 03 to note that the
    browser no longer needs doc ids.

## 6. Proposal: explore all films, lazy-loaded (P2 input, design only)

Superseded in part by 2.8 and the P2A-07 measurements (films mod 2,048 built as a parameter; title index uses key
ranges, not hashed 3-character prefixes; browse pages not built). Kept for history.

Owner decisions 2026-12-22: posters hot-linked; the site lets visitors explore every film in the snapshot, not only
the pool. Comparison (neighbours, BM25, DNA, pairs) stays pool-only. Explorable set: 02's options E1-E6
(`docs/agents/reports/P1S-02-dataset-intelligence.md`, addendum). Sizes below use **E1** (1,219,849 films;
941,782 with poster; 279,624 pool). All sizes are **Estimate** unless marked.

### 6.1 Measured inputs

From the proof-slice export `2026-12-15-fbdc9429-s5000-dirty` (5,000 pool films), re-grouped into ~294-film
shards to match the proposed full-size shards (07 script over the exported films shards; **Measured**):

| Component (gzip) | Bytes |
|---|---|
| films record, all keys, pool film (mean `x` 342 chars) | 237.3 / film |
| films record without `x` and `p` | 54.1 / film |
| `x` | 0.466 / char |
| `p` | 25.7 / poster |
| columnar card `id,t,y,l` (1,000-film chunk) | 15.3 / film |
| columnar card `id,t,y,l,p` (1,000-film chunk) | 37.5 / film |
| neighbours, k = 50, `src` byte + directory (as exported) | 257.5 / film |
| kind index with 4,096 hashes | 77,836 plain, 42,541 gzip |

Catalogue facts (read-only aggregate over `movies` joined to 02's `fr`; **Measured**): E1 outside pool 940,225,
685,560 of them with poster, overview chars (capped at 600) 166,007,806, so mean `x` 176.6; 1,405,992 genre rows
over 910,879 films; 178 languages. Title-prefix entries (film x distinct 3-char prefix of title / original-title
words, length >= 2, a few articles dropped): 3,774,750, 3.09 per film; the largest 2-char prefix holds 79,960 films.

Note: neighbours measured 257.5 B/film, not the 154.7 B of SA §1 (no `src`, different ids). Full-pool neighbours
are therefore ≈ 72 MB, not the 43 MB of 2.4.

### 6.2 Tree (two tiers)

| Kind | Who | Key / layout | Per file |
|---|---|---|---|
| films | every explorable film | `tmdb_id mod 2048` (was 512) | ~600 films, ~104 KB |
| neighbours, bm25, dna, pairs | pool only | unchanged (2.2) | unchanged |
| pool cards | pool only | one file: titles for neighbour lists (C12) | 4.4 MB |
| title search | every explorable film | bucket = `crc32(3-char prefix) mod 2048`; prefixes over 4,000 entries split to 4 chars and listed in the index | ~1,850 entries, ~28 KB |
| browse | every explorable film | precomputed ordered lists, 1,000 films per page, columnar `id,t,y,l,p` | ~37 KB |

- **Title search.** After 3 typed characters (2 for CJK), fetch the one bucket for the first word's prefix, filter
  on the full typed string client-side, rank exact-prefix before word-start, then year. Entries carry
  `id,t,y,l`, so no further fetch until a film is opened. Shorter input searches nothing.
- **Browse.** B-min: one ordering (release year desc, then title). B-full: also per genre (a film appears once per
  genre) and per language. A facet index lists page hashes and the first key of each page, so a year or letter
  jump is one fetch.
- **Film page.** Films shard by id. Pool films also fetch their neighbours shard and the pool cards file once.
- `films` shard count changes from 512 to 2,048: that changes a shard key function, so it is schema_version 2 and
  needs an ADR (ADR 0003 C5). At 512 a films shard would be ~415 KB.

### 6.3 Sizes and file counts (Estimate)

| Kind | Bytes | Files | Basis |
|---|---|---|---|
| films, pool 279,624 | 66.4 MB | | 237.3 B/film |
| films, non-pool 940,225 | 145.8 MB | | 54.1 + 25.7 x 0.729 + 0.466 x 176.6 = 155.1 B/film (upper: non-pool films have fewer directors/genres) |
| films total | 212.2 MB | 2,049 | |
| neighbours | 72.0 MB | 513 | 257.5 B/film |
| bm25 (S = 4,096) | 19.1 MB | 4,098 | SA §2 19.6 MB (Measured on 287,278), scaled |
| pool cards | 4.4 MB | 1 | 15.7 B/film (Measured at 5,000) |
| title search | 57.8 MB | ~2,250 | 3,774,750 entries x 15.3 B |
| browse B-min (year) | 45.7 MB | ~1,221 | 1,219,849 x 37.5 B |
| browse B-full (+ genre, + language) | 144.1 MB | ~4,050 | + 1,405,992 and 1,219,849 entries |
| audit, indexes, lookup | ~2 MB | ~10 | 136.7 B per audit entry (Measured) |
| **Total, B-min** | **≈ 413 MB** | **≈ 10,140** | |
| **Total, B-full** | **≈ 511 MB** | **≈ 12,970** | |
| later: DNA (`dense_dna`) + pairs + vectors (opt-in) | + ≈ 154 MB | + ~1,030 | 2.4 |
| **All kinds, B-full** | **≈ 666 MB** | **≈ 14,000** | |

- Bytes: all variants fit 10's 700 MB ceiling and the 1 GB Pages limit; B-full with every later kind leaves ~34 MB
  of headroom, so B-full should wait until pairs are measured. Per-file sizes are far below 25 MB.
- Files: every variant exceeds the 10,000 guard in `config/site.toml` (the real deploy limit is Unverified).
  Levers: BM25 S = 1,024 (−3,072 files; 17.5 MB, Measured by 03; ~2.3x bytes per query), browse pages of 2,000
  (−~600 to −2,000), films mod 1,024 (−1,024 files, ~208 KB per shard). B-min with BM25 S = 1,024: ≈ 7,070 files.
- Kind indexes with 2,048-4,096 hashes are 39-78 KB plain. Proposal: store large kind indexes gzip
  (`index.<h16>.json.gz`, ~55 % of plain, Measured on random hashes), a format change for 08.

### 6.4 First-visit and per-action bytes (Estimate, our data only)

| Action | Files | Bytes |
|---|---|---|
| Landing (manifest + browse index + first browse page) | 3 | ≈ 62 KB |
| First title keystroke (title index + one bucket) | 2 | ≈ 50-90 KB |
| Non-pool film page (films index + films shard) | 2 | ≈ 125-150 KB |
| Pool film page, cold (+ neighbours index + shard + pool cards) | 5 | ≈ 4.7 MB (pool cards 4.4 MB once; C12 unchanged) |
| 3-term BM25 query | 5 | ≈ 0.1-0.2 MB (index + docs + 3 shards at full size) |

Posters come from `image.tmdb.org`, not from us; their bytes are not in the Pages budget. About 20 posters per
browse screen; their size per image is Unverified.

### 6.5 Ordering without publishing popularity

`popularity` and `vote_count` are never published (LIC §3). Using them offline to order a list still publishes the
**rank order**: anyone can read which film TMDB ranks above another, though not the values. Selecting a "popular"
subset leaks membership above a threshold. Proposal: default orderings use only published fields (year, then title;
search: match quality, then year). A "popular first" ordering or a featured set is added only if 10 (licensing)
accepts that a rank order is not the restricted field. Neighbour lists do not use votes (03).

### 6.6 Open questions

1. 00/owner: explorable set (E1-E6) and B-min vs B-full.
2. 00 + 08 + 10: films key `mod 2048` (schema 2, new ADR), gzip kind indexes, file-count limit for deploys.
3. 10: is a popularity rank order the restricted field? Are 940,225 extra overviews (≤ 600 chars) covered by LIC §3?
4. 02: normalised overview and `text_md5` for non-pool films (today only the pool corpus has them).
5. C12 is still open: 4.4 MB pool cards on the first pool film page.

