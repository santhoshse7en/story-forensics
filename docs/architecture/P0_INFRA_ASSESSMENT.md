# P0 infrastructure assessment

Owner: 10 devops-security, 2026-12-22. Nothing deployed. Commands for **Measured** claims:
`docs/agents/reports/P0-10-devops-security.md`.

## 1. Measured environment

| Item | Value | Label |
|---|---|---|
| CPU | Apple M4 Pro, 14 cores (10 performance + 4 efficiency) | Measured |
| RAM | 24 GiB (`hw.memsize` 25,769,803,776) | Measured |
| Free disk | 147 GiB on the data volume (284 GiB used of 460 GiB) | Measured |
| OS | macOS 27.0 | Measured |
| Python | 3.14.3 in system `python3`, `.venv` and `.venv-embed` (both symlinks into `~/Desktop/DIY/moviemap/`) | Measured |
| torch | 2.15.0 in `.venv-embed`, MPS available = `True`; sentence-transformers 6.3.0, transformers 5.24.0 | Measured |
| SQLite | CLI 3.54.0 with `ENABLE_FTS5`; Python `sqlite3` module 3.50.4, FTS5 table creation works in both venvs | Measured |
| Local LLM | Ollama 0.32.3 installed, model `qwen2.5:7b` (4.7 GB) pulled. llama.cpp, mlx / mlx-lm: not found | Measured |
| Other tools | Docker.app present; brew, uv, pyenv, git-lfs not found | Measured |
| Model cache | `~/.cache/huggingface` 924 MB: MiniLM-L6, mpnet-base; no multilingual model | Measured |
| Network | Zscaler running, intercepts TLS (Sourced: upstream `docs/NOTES.md`). No proxy / CA / `HF_HOME` env vars set; system proxies off; CA bundle `~/.config/certs/ca-with-zscaler.pem` exists | Measured |

Upstream (read-only, Measured): `data/` 27 GB; `tmdb/` 8.4 GB (current 4.16 GB + previous 4.14 GB); `story_embed/`
3.2 GB (`emb.npy` 1.09 GB = 1,423,929 × 384 × 2 B; `story_idx`/`story_sim` 1.14 GB each = × 200 × 4 B);
`catalog.parquet` 528 MB.

## 2. Benchmarks run in Phase 0 (small samples, not final)

- **Embedding on MPS**, 4,096 movie overviews ≥ 150 chars (mean 327 chars), batch 128, offline: all-MiniLM-L6-v2
  ~1,970 texts/s; all-mpnet-base-v2 (12 layers, 768-D) ~294 texts/s. Measured.
- **FTS5**, all 717,711 movie overviews ≥ 150 chars (256.6 M chars), `unicode61 remove_diacritics 2`: build + optimize
  12.3 s; file 530 MB with stored text; a contentless copy added 220 MB. A 4-term OR query with `bm25()` top-200:
  0.055 s wall. Measured. Test DB deleted afterwards.
- **Local LLM extraction**, `qwen2.5:7b` via Ollama, 6 overviews (312-489 chars), JSON mode, temperature 0: 3.7-5.1 s
  per film warm (median ~4.1 s), ~52 output tok/s, 170-250 output tokens, 6/6 valid JSON. Cold load 2.9 s, 4.6 GB,
  100 % GPU. Measured. Quality not judged.

## 3. Storage plan (Estimate)

Planning size N = 430,000 films. Mean overview length for ≥ 150-char films = 256.6 M / 717,711 = 358 chars (Measured).

| Artefact | Arithmetic | Size |
|---|---|---|
| Canonical corpus (SQLite, text + metadata + provenance) | 430k × ~1 KB | ~0.45 GB |
| FTS5 with stored text | 530 MB × 430/718 | ~0.32 GB |
| FTS5 contentless (text read from corpus) | 220 MB × 430/718 | ~0.13 GB |
| Dense vectors, 1024-D float16, one model | 430,000 × 1024 × 2 B | 0.88 GB |
| Same, 768-D / 384-D | × 768 / × 384 | 0.66 / 0.33 GB |
| Benchmarking 3 candidate models | ~0.9 + 0.7 + 0.7 | ~2.3 GB |
| Optional top-100 neighbour cache (int32 + fp16) | 430,000 × 100 × 6 B | 0.26 GB |
| LLM extraction, tier A (34,094 films) | 34k × ~1 KB JSON + ~2 KB raw log | ~0.1 GB |
| LLM extraction, tier B (~159k films) | 159k × ~3 KB | ~0.5 GB |
| Models: 7B Q4 LLM (have), 2 multilingual embedders, 1 reranker | 4.7 + ~1.1 + ~2.3 + ~2.3 | ~10 GB |

Total: ~5-8 GB data (two builds) + ~10 GB models, under 20 GB of 147 GB free. Layout: `data/builds/<snapshot>-<id>/`
(gitignored) + `current` symlink; embeddings keep the upstream text-MD5 cache so refreshes embed only changed text.

RAM at query time: vectors 0.9 + LLM 4.6 + reranker ~1-2 + embedder ~1-2 ≈ 8-10 GB of 24 GB (Estimate). Brute-force
cosine on MPS fits; no vector database needed.

## 4. Compute and time (Estimate, basis shown)

**Embedding 430k overviews.** A base multilingual encoder (e.g. multilingual-e5-base: 12 layers, 768 hidden, so about
mpnet's compute) ≈ 294/s, minus ~10 % for longer text (358 vs 327 chars):
430,000 / 265 ≈ 1,620 s ≈ **27 min**. A large encoder (BGE-M3, e5-large: 24 layers, 1024 hidden ≈ 2 × (1024/768)² ≈ 3.6×
the compute) ≈ 75/s: 430,000 / 75 ≈ 5,700 s ≈ **1.6 h**. Re-measure after download (owner approval needed).

**LLM extraction.** Basis: 4.1-4.2 s per film warm (Measured, 6 samples, sequential).
- Tier A, 34,094 films (≥ 10 votes, ≥ 300 chars): 34,094 × 4.2 s ≈ 143,000 s ≈ **40 h** (about 4-5 overnight runs).
- Tier B, ~159k films (all ≥ 300 chars): 159,000 × 4.2 s ≈ 668,000 s ≈ **186 h** (~7.7 days of continuous GPU).
  Not for the MVP.
- Query time: one extraction ≈ 4-7 s (plus 2.9 s if the model is cold). Rerank ~100-200 candidates: Unverified.
- Ollama parallel slots: not measured.

Runs must be resumable (one JSONL row per `(tmdb_id, text_md5, model, prompt_version)`, skip existing keys), run under
`caffeinate -i`, and not overlap with embedding jobs (shared GPU).

## 5. Deployment options and licence constraints

Sourced: upstream `DATA_NOTICE.md` says the TMDB dataset "is kept private" and "not redistributed" (TMDB API terms
§2.A), use is non-commercial (free developer plan), IMDb ratings are under IMDb's non-commercial licence, and
Wikipedia figures are credited with no text copied. Wikipedia text is CC BY-SA (ShareAlike + attribution).

| Option | What it means | Licence position | Verdict |
|---|---|---|---|
| **Local only** (this Mac, `127.0.0.1`) | App and data on the build machine; nothing leaves it | No redistribution | **Recommended for MVP** |
| Private server | Owner-only access over VPN / SSH tunnel, with auth | Data copy on a second machine: Unverified whether this counts as redistribution; keep it single-user | Only after owner approval |
| Public | Anyone can query and see overviews | Needs a licence review: TMDB attribution notice and terms, non-commercial limits, IMDb non-commercial, CC BY-SA obligations if any Wikipedia text is stored or shown, plus defamation review of the labels | **Blocked** until owner approval + licence review |

Always: bind to `127.0.0.1` by default; no bulk export; source + snapshot date on every result; carry the TMDB notice;
no Wikipedia text in the corpus until its CC BY-SA handling is designed.

## 6. Secrets and config policy

- The MVP needs **no secrets** (all local). Any future key goes in gitignored `.env`, mode 600. Upstream `.env` is
  `-rw-------` (Measured; not read).
- `.env.example` in git lists variable names with empty values and a comment each. Planned names: `SF_SOURCE_DB`
  (path to `cinematic.sqlite`), `SF_DATA_DIR`, `SF_OLLAMA_URL` (default `http://127.0.0.1:11434`), `SF_LLM_MODEL`,
  `SF_EMBED_MODEL`, `HF_HOME`, `REQUESTS_CA_BUNDLE`.
- Precedence: code defaults < `config/*.toml` (in git, no secrets) < environment. Source DB opened `mode=ro` only.
- TLS: never `verify=False`. Downloads behind Zscaler use `REQUESTS_CA_BUNDLE=~/.config/certs/ca-with-zscaler.pem`
  (and `SSL_CERT_FILE` for libraries that ignore it). Run with `HF_HUB_OFFLINE=1` after models are cached.
- `.gitignore` (updated in P0) blocks data, SQLite sidecars, vectors, weights, `.env*` (not `.env.example`), keys,
  logs, caches. Phase 1: pre-commit secret scan and a "no file > 5 MB" check.

## 7. Logging, backup and recovery, rollback

- **Logging:** JSON lines in `logs/` (gitignored), one file per job: build id, snapshot, model, prompt version,
  counts, timing, errors. No keys; user queries kept minimal. Rotate by size.
- **Backup:** derived builds are reproducible from source + code + pinned models. Protect what is costly: LLM
  extraction JSONL (~40 h compute) and reviewed benchmark labels. Copy to an external disk / Time Machine after each run.
  Labels with ids only (no TMDB text) may live in git.
- **Rollback:** atomic build directories + `current` symlink; keep the previous build; roll back by repointing. Each
  build writes a manifest (snapshot date, source size/mtime, row counts, model ids/hashes, code commit); the app
  refuses to start on a mismatch. Code rollback via git.

## 8. Dependency and version pinning

- Python 3.14.3. Upstream `requirements-embed.txt` pins torch 2.15.0 and sentence-transformers 6.3.0 only.
- Exact `==` pins (or a hashed lockfile); separate `embed` and `app` sets; our own venv, never the upstream ones.
- Pin models by HF commit hash and Ollama digest (`qwen2.5:7b` = `845dbda0ea48`); record them in the manifest.
  New downloads need owner approval.

## 9. Risks

1. **Licence:** TMDB data is private; public deployment blocked until licence review.
2. **Defamation:** labels must stay evidential (AGENTS.md).
3. **Proxy:** Zscaler may block Hugging Face downloads; set the CA bundle, never disable TLS checks.
4. **LLM throughput:** tier A ties up the GPU ~40 h; resumable overnight jobs.
5. **Single machine:** no redundancy; upstream venvs can change under us. Use our own venv.
6. **Python 3.14 compatibility** of new packages (faiss, onnxruntime, mlx) is Unverified.
7. **Estimates** (sections 3-4) rest on small samples and proxy models; re-measure in Phase 1.
8. **Logs:** submitted synopses may be unpublished scripts; keep logs local and minimal.
