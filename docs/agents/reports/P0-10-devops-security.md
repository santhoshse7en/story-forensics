# P0-10 devops-security report

Agent: 10 devops-security. Date: 2026-12-22. Phase 0.

## Objective

Measure the build machine, size storage and compute for corpus / FTS / embeddings / LLM extraction, set deployment,
secrets, logging, backup, rollback and pinning policy, record licence constraints, and review `.gitignore`.

## Files inspected

- story-forensics: `.agents/roles/10-devops-security.md`, `AGENTS.md`, `docs/PHASE0_AUDIT.md` (sections 1, 3.6-3.8),
  `docs/agents/FILE_OWNERSHIP.md` (ownership rows only), `.gitignore`.
- cinematic-universe (read-only): `DATA_NOTICE.md`, `docs/DEPLOYMENT.md`, `docs/NOTES.md` (build-machine section,
  lines 64-92), `requirements.txt`, `requirements-embed.txt`, `data/story_embed/meta.json`, grep of
  `scripts/model/build_story_embeddings.py`.
- `.env`: existence and permissions only (`-rw-------`). Contents not read.

## Findings

1. Hardware: M4 Pro, 14 cores (10P + 4E), 24 GiB RAM, 147 GiB free. Enough for the MVP.
2. Python 3.14.3 in both upstream venvs. torch 2.15.0 with MPS available. SQLite FTS5 works (CLI 3.54.0, Python 3.50.4).
3. Ollama 0.32.3 with `qwen2.5:7b` is already installed: local LLM extraction is possible without downloads. No
   llama.cpp or MLX.
4. No multilingual embedding model is cached. One must be downloaded (needs owner approval) before Phase 1 retrieval.
5. Zscaler is running. No proxy or CA env vars are set in the shell; the Zscaler CA bundle file exists. HF downloads
   will need `REQUESTS_CA_BUNDLE` / `SSL_CERT_FILE`. Never disable TLS verification.
6. Small benchmarks (section Evidence): MiniLM ~1,970 texts/s, mpnet ~294 texts/s on MPS; FTS5 over 717,711
   overviews builds in 12.3 s, 530 MB, top-200 BM25 query 0.055 s; qwen2.5:7b extraction ~4.1 s per film warm.
7. Estimates (in the assessment): 430k embeddings ≈ 27 min (base model) to ≈ 1.6 h (large); LLM tier A (34,094 films)
   ≈ 40 h, tier B (~159k) ≈ 186 h. Total storage < 20 GB incl. models.
8. Licences (DATA_NOTICE): TMDB data private, no redistribution, non-commercial; IMDb non-commercial; Wikipedia CC BY-SA.
   Recommendation: local-only MVP; public deployment blocked pending owner approval and licence review.
9. `.gitignore` lacked SQLite sidecars (`-wal`/`-shm`), model weights, `.env.*`, keys, logs and caches. Fixed.

## Evidence (commands and output, trimmed)

```text
$ sysctl hw.memsize hw.ncpu; sysctl -n machdep.cpu.brand_string
hw.memsize: 25769803776
hw.ncpu: 14
Apple M4 Pro
$ sysctl hw.perflevel0.physicalcpu hw.perflevel1.physicalcpu
10 / 4
$ df -h
/dev/disk3s5  460Gi  284Gi  147Gi  66%  /System/Volumes/Data
$ sw_vers  -> macOS 27.0

$ ls -la .venv .venv-embed          (cinematic-universe)
.venv -> ~/Desktop/DIY/moviemap/.venv ; .venv-embed -> ~/Desktop/DIY/moviemap/.venv-embed
$ .venv/bin/python -V ; .venv-embed/bin/python -V   -> Python 3.14.3 (both)
$ .venv-embed/bin/python -c "import torch;print(torch.__version__, torch.backends.mps.is_available())"
2.15.0 True
$ pip list (.venv-embed): sentence-transformers 6.3.0, transformers 5.24.0, tokenizers 0.23.3,
  huggingface_hub 2.4.0, safetensors 0.8.0, numpy 2.5.5, pandas 3.1.1, pyarrow 26.0.1. No faiss/mlx/llama.
$ pip list (.venv): requests 2.34.2, certifi 2026.11.20, numpy 2.5.5, pandas 3.1.1, pyarrow 26.0.1

$ sqlite3 --version -> 3.54.0 ; pragma compile_options -> ENABLE_FTS5, ENABLE_FTS4, ENABLE_RTREE
$ python: sqlite3.sqlite_version -> 3.50.4 (both venvs); "create virtual table t using fts5(x)" -> ok

$ which ollama llama-cli llama-server mlx_lm.generate brew uv pyenv git-lfs docker
ollama: /usr/local/bin/ollama ; docker: Docker.app ; all others: not found
$ ollama --version -> 0.32.3 ; ollama list -> qwen2.5:7b 845dbda0ea48 4.7 GB
$ du -sh ~/.ollama ~/.cache/huggingface -> 4.4G, 924M (MiniLM-L6-v2, mpnet-base-v2)

$ du -sh data data/tmdb data/story_embed data/catalog.parquet   (cinematic-universe)
27G  8.4G  3.2G  528M
cinematic.sqlite 4,161,826,816 B ; cinematic.previous.sqlite 4,138,070,016 B
emb.npy 1,093,577,600 ; story_idx.npy 1,139,143,328 ; story_sim.npy 1,139,143,328
$ du -sh .venv .venv-embed (targets) -> 625M, 1.3G

$ env var check (names only; values never printed)
HTTPS_PROXY HTTP_PROXY https_proxy http_proxy NO_PROXY ALL_PROXY REQUESTS_CA_BUNDLE SSL_CERT_FILE
CURL_CA_BUNDLE NODE_EXTRA_CA_CERTS PIP_CERT HF_HOME HF_HUB_OFFLINE: all unset
$ scutil --proxy -> HTTPEnable 0, HTTPSEnable 0, ProxyAutoConfigEnable 0, SOCKSEnable 0
$ ls -la ~/.config/certs/ca-with-zscaler.pem -> exists, 225,407 B
$ pgrep -l -i zscaler -> Zscaler, ZscalerService running
$ ls -la cinematic-universe/.env -> -rw------- (contents not read); story-forensics has no .env

$ sqlite3 -readonly cinematic.sqlite "select count(*), sum(length(overview)), avg(length(overview)),
    sum(length(overview)>=150), sum(case when length(overview)>=150 then length(overview) end)
    from movies where overview is not null and overview<>''"
1088976|289445456|265.8|717711|256642862

# Embedding benchmark (scratchpad bench_embed.py; HF_HUB_OFFLINE=1; MPS; 4,096 overviews >=150 chars, mean 327 chars;
# batch 128; max_seq_length 256; after warm-up)
all-MiniLM-L6-v2: 4096 in 2.1s = 1956-1987/s dim=384
all-mpnet-base-v2: 4096 in 13.9s = 294/s dim=768

# FTS5 benchmark (scratchpad DB, attached source read-only; deleted afterwards)
create virtual table f using fts5(tmdb_id unindexed, overview, tokenize='unicode61 remove_diacritics 2');
insert ... where length(overview)>=150; optimize  -> 717711 rows, 12.3 s, 530,247,680 B
+ contentless copy, optimize, vacuum -> 750,321,664 B (contentless ≈ 220 MB)
match 'amnesia OR revenge OR detective OR village' order by bm25 limit 200 -> 200 rows, 0.055 s

# LLM benchmark (scratchpad bench_llm.py; Ollama /api/generate on 127.0.0.1; qwen2.5:7b; format json; temp 0; num_ctx 2048)
0 tmdb=11 chars=312 wall=6.8s load=2.9s prompt_tok=151 out_tok=183 gen_tok_s=52.3 json_ok=True
1 tmdb=12 chars=333 wall=4.2s out_tok=200 gen_tok_s=52.2 json_ok=True
2 tmdb=16 chars=379 wall=5.1s out_tok=246 gen_tok_s=51.6 json_ok=True
3 tmdb=17 chars=378 wall=4.1s out_tok=195 gen_tok_s=51.8 json_ok=True
4 tmdb=21 chars=489 wall=3.7s out_tok=167 gen_tok_s=51.2 json_ok=True
5 tmdb=22 chars=343 wall=4.0s out_tok=188 gen_tok_s=51.6 json_ok=True
ollama ps -> qwen2.5:7b 4.6 GB 100% GPU ; then `ollama stop qwen2.5:7b`
```

## Files modified

- `docs/architecture/P0_INFRA_ASSESSMENT.md` (new, 1,496 words by `wc -w`).
- `.gitignore` (rewritten: data, SQLite sidecars, vectors/indexes, model weights, `.env.*` except `.env.example`,
  keys, logs, Python caches, `.claude/settings.local.json`).
- This report.

Nothing written under `cinematic-universe/`. No installs, no downloads. Temporary benchmark files were in the session
scratchpad; the 750 MB test FTS DB was deleted.

## Tests performed

- `git check-ignore --no-index` on 12 paths: `.env`, `.env.local`, `data/x.sqlite`, `x.sqlite-wal`, `models/m.gguf`,
  `logs/a.log`, `key.pem` ignored; `.env.example`, `docs/PHASE0_AUDIT.md`, `AGENTS.md`, `.agents/roles/...`, `src/a.py`
  not ignored. All as intended.
- `git status --porcelain --ignored -uall experiments` -> only 7 `.py` files, none ignored, none > 1 MB.

## Results

Assessment written with measured environment, measured micro-benchmarks and labelled estimates. `.gitignore` hardened
and verified.

## Outstanding issues

- Multilingual embedder speed is extrapolated from mpnet (proxy), not measured.
- LLM timing is from 6 samples, sequential, one prompt; extraction quality not assessed; parallel throughput unknown.
- Whether Zscaler lets `huggingface.co` downloads through is Unverified.
- Whether a private server counts as redistribution under TMDB terms is Unverified (needs licence review).
- Python 3.14 wheels for faiss / onnxruntime / mlx are Unverified.
- `.env.example`, `config/`, `docs/architecture/{deployment,security}.md` not created yet (Phase 1).

## Dependencies

- Owner: approval to download multilingual embedding and reranker models (~3-5 GB); decision on deployment scope.
- 03 nlp-retrieval: final embedding model choice (sets vector size and time).
- 04 narrative-intelligence: extraction schema and prompt (sets output tokens, i.e. LLM time).
- 02 dataset-intelligence: final corpus size N (430k assumed; 717,711 movie overviews ≥ 150 chars is the upper bound).
- 07 backend-architect: build-directory / manifest layout should match section 7 of the assessment.

## Completed / Pending / Blocked

- **Completed:** environment measurement; embedding, FTS5 and LLM micro-benchmarks; storage, compute, deployment,
  secrets, logging, backup, rollback, pinning and risk sections; `.gitignore` update and check.
- **Pending:** `.env.example`, `config/`, deployment and security docs, pre-commit secret scan; re-measure with the
  chosen multilingual model.
- **Blocked:** public or private-server deployment (owner approval + licence review); model downloads (owner approval).
