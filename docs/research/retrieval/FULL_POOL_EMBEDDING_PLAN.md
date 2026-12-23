# Full-pool embedding: execution plan (plan only, NOT run)

Owner: 03. Date: 2026-12-23 (P2B). Status: **Planned**. Nothing in this document has been run at full scale.
Labels: **Measured** (command shown or cited), **Estimate**, **Unverified**.

## Headline

| Item | Value | Label |
|---|---|---|
| Films to cover | 279,624 (2026-12-15 pool) or 280,123 (2026-12-22 pool) | Measured (02's pool-flag work dbs, read-only) |
| Already in the cache (same tmdb_id + text MD5) | 11,513 / 11,518 | Measured (`pool_texts.py`) |
| Reusable from P1 vectors (same id + MD5, copied, not re-encoded) | 17,457 / 17,425 | Measured |
| To embed | **250,654** / 251,180 | Measured (count) |
| Embedding time | **~81 min** at 51.5 films/s; range **75-110 min** | Estimate from measured throughput |
| GPU memory | 2.3 GB MPS driver peak | Measured at 5K and 11K; full run Unverified |
| Process memory | < 6 GB | Estimate, Unverified |
| New disk | cache +1.10 GB; lists 2.24 GB (optional); neighbours ~144 MB | Estimate (arithmetic) |
| S5 after it | ~6-7 min, 8.4 GB RSS, 13 GB footprint | Measured with synthetic vectors (`S5_BLOCKED_NEIGHBOURS.md`) |
| Downloads | none (model already local, run with `HF_HUB_OFFLINE=1`) | Measured: revision `97b0c614…` present, 1.1 GB |

## 1. Inputs

**Pool definition.** `pipelines/corpus/p1/pool_flags.sql` (02): `primary_reason = 'in_pool'`, i.e. not adult, not
video, not documentary (genre 99), runtime known and > 40 min, overview >= 150 chars after trim, not boilerplate, not
a duplicate record, not non-narrative. Document text = 02's `norm()` of the overview (NFC, CR/NBSP to space, collapsed
whitespace, trimmed), and `text_md5` = MD5 of that string (`pipelines/corpus/p1s/select_sample.py`).

**Snapshot: decision needed.** Since 2026-12-23 08:55, `cinematic-universe/data/tmdb/cinematic.sqlite` is snapshot
**2026-12-22** (1,290,468 films); the 2026-12-15 snapshot is now `cinematic.previous.sqlite` (Measured: `_meta`
tables). `AGENTS.md` still names 2026-12-15 as canonical. Pool sizes: 279,624 (2026-12-15) and 280,123 (2026-12-22)
(Measured: `data/work/pool_flags-<snapshot>.db`, `select count(*) from fr where primary_reason='in_pool'`). The run
should embed the pool of the snapshot the full export will use. Cached rows from either snapshot are reused where the
text is unchanged, so embedding one now does not waste the other (only changed texts would need new vectors).

**Corpus file (dependency on 02).** `s3_embed.py` reads `data/corpus/<slice>/corpus.parquet` (columns `id`,
`overview`, `text_md5`, `in_pool`, `build_id`) and, for the pair check, `pairs.csv`. 02 must build a full-pool slice,
proposed name `pool-<snapshot>` (e.g. `pool-2026-12-15`), with all pool films and the 179 eval pairs, same schema as
`proof-s50000`. 03's read-only extract `data/retrieval/p2b-scale/<snapshot>/pool_texts.parquet` is **not** that corpus;
it was used only to count cache coverage and to time S5. Check before the run: 02's corpus ids and `text_md5` equal the
extract (my extract reproduces all 11,485 `proof-s50000` pool MD5s exactly, Measured).

**Cache.** `data/cache/embed/10eadc5018d5/` (doc side, overview only, no prompt; `embed_fp` 10eadc5018d5…), now 11,544
rows (47 MB), shared by all slices and snapshots, keyed by (tmdb_id, text_md5). P1 vectors: `data/p1/emb_qwen3.npy`
(read-only; same model and input template; reuse drift check cos min 1.0 on 256 rows twice, Measured in P1S/P2A).

## 2. Hardware and time

M4 Pro (14 CPU cores), 24 GB unified memory, MPS, bfloat16, batch 32, max 512 tokens.

Measured throughput (`experiments/retrieval/p1s/results/s3_runs.jsonl`): 50.3 films/s (4,613 films, P1S), 51.5
films/s (6,063 films, P2A). (A 57-film run gave 24.2/s: start-up dominated, not representative.) Overview length is
the same in the full pool and the sample (mean 358.8 vs 358.2 chars, Measured), so per-film cost should carry over.

Estimate: 250,654 / 51.5 = 4,867 s = **81 min**. Range **75-110 min**: 75 min if it runs slightly faster than the
samples, up to ~110 min if other jobs share the GPU/CPU or the machine throttles over a long run. The earlier "~96 min"
in `PROJECT_STATUS.md` came from P1 sizing and sits inside this range. Plus: P1 reuse copy (seconds), model load
(~1-2 s), final cache load and checks (~1 min). The machine was on battery (49 %) when this plan was written; the run
needs mains power.

## 3. Commands

From `experiments/retrieval/p1s/`, `P=../../../../cinematic-universe/.venv-embed/bin/python`, `SLICE=pool-2026-12-15`
(or the chosen snapshot), `export PYTHONDONTWRITEBYTECODE=1`.

**3.0 Pre-flight (no GPU, minutes).**
```sh
pmset -g batt | head -1                         # must say 'AC Power'
df -h ../../../data | tail -1                   # need >= 10 GB free (uses ~3.5 GB)
cat ../../../data/runs/gpu.lock                 # must be empty (no other GPU job); s3 also refuses if locked
$P test_s3_cache.py && $P test_s5_blocked.py    # cache functions + S5 equivalence unit tests
for S in proof-s5000 proof-s50000; do SF_SLICE=$S $P ../p2b/validate_embed.py; done   # existing cache healthy
cp -Rp ../../../data/cache/embed/10eadc5018d5 ../../../data/cache/embed-backup-10eadc5018d5-$(date +%Y%m%d)  # rollback point (47 MB)
SF_SLICE=$SLICE $P -c "from p1s_lib import load_corpus; c=load_corpus(['id','text_md5'],'pool'); print(len(c))"  # = pool size
```

**3.1 Pilot (~1 min of encoding).** Copies the 17,457 P1-reusable vectors, embeds 2,048 new films, prints films/s and
an ETA per 1,024-film chunk, runs the reuse drift check.
```sh
SF_SLICE=$SLICE HF_HUB_OFFLINE=1 caffeinate -i /usr/bin/time -l $P s3_embed.py --side doc --limit 2048 \
  2>&1 | tee ../../../data/runs/embed-$SLICE-pilot.log
```
Go on only if: films/s >= 40, `reuse_drift_check.cos_min` >= 0.9999, `repair` is null.

**3.2 Full run (~80 min).** Same command without `--limit`; it skips everything already cached.
```sh
SF_SLICE=$SLICE HF_HUB_OFFLINE=1 caffeinate -i /usr/bin/time -l $P s3_embed.py --side doc \
  2>&1 | tee ../../../data/runs/embed-$SLICE.log
```

**3.3 Validation (Section 5), then S4/S5 (~10 min).**
```sh
SF_SLICE=$SLICE $P ../p2b/validate_embed.py
SF_SLICE=$SLICE HF_HUB_OFFLINE=1 $P ../p2b/validate_embed.py --reembed 256
SF_SLICE=$SLICE $P s4_bm25.py
SF_SLICE=$SLICE /usr/bin/time -l $P s5_blocked.py --out neighbours.parquet --keep-lists
SF_SLICE=$SLICE $P selftest.py
SF_SLICE=$SLICE $P pairs_check_lists.py
```
Do not run `s5_neighbours.py` or `pairs_check.py` on the full pool: they build N x N matrices (625 GB each).

## 4. Checkpoint, resume, safe stop

- `s3_embed.py` saves every 1,024 films as one chunk (`vec_NNNNN.npy`, then `tmdb_ids.npy`, then `text_md5.npy`,
  each written to a temp file, fsynced, renamed). A stop loses at most the chunk in progress (~20 s of work).
- **Stop:** Ctrl-C in the terminal, or `kill -INT <pid>` (pid in `data/runs/gpu.lock`). `kill -9` is also safe for the
  data, but avoid it.
- **Resume:** run the same command. It skips every (tmdb_id, text_md5) already cached. If the stop hit the middle of
  a chunk save, the next run detects the mismatch, moves the half-written chunk aside as `vec_NNNNN.npy.orphan` and
  truncates the id/MD5 arrays to the last complete chunk (`p1s_lib.cache_repair`, unit-tested in
  `test_s3_cache.py`), and logs `repair` in `s3_runs.jsonl`.
- **One writer:** `s3_embed.py` holds `<cache>/.writer.lock` for the whole run, and the GPU lock while encoding. A
  second writer exits at once. (Before P2B, the P1-reuse write happened outside any lock; fixed.)

## 5. Validation criteria (all must pass before 07 uses the vectors)

| Check | Pass rule | Tool |
|---|---|---|
| Counts | every pool (id, MD5) has a cache row; `missing` = 0; no duplicate cache keys | `s3_embed.py` (asserts), `validate_embed.py` |
| No NaN/inf | 0 non-finite values | both (s3 checks each chunk before saving) |
| Norms | max abs(L2 norm - 1) < 1e-3 | both |
| Reuse equality | every row copied from P1 is bit-equal to the P1 vector (cosine 1.0) | `validate_embed.py` (`p1_bit_equal = p1_rows_checked`; 809/809 on proof-s50000 now) |
| Re-encode drift | 256 random films re-encoded in a different batch: cosine min >= 0.999 (expect >= 0.9999) | `validate_embed.py --reembed 256` |
| No mix-ups | no identical vector shared by two different texts | `validate_embed.py` (`dup_vectors_with_different_text` = 0) |
| Lists | 50 per pool film, no self, ranks 1..50, scores non-increasing, symmetric fused scores | `selftest.py` |
| S5 exactness | already shown on three samples; the unit test runs in pre-flight | `test_s5_blocked.py` |
| Pair check | ranks for the 179 eval pairs (pairs with both films in the pool); report remake fwd k=50 recall next to the sample values (22/27, 20/27). Sample-style check, **not sfb-v1** | `pairs_check_lists.py` |
| Spot-check | top-10 lists, read by hand, for 10 films from `pairs.csv` (incl. Jaws 578, The Shawshank Redemption 278, Seven Samurai 346, Taken 8681); note obvious junk, do not judge influence | ad-hoc read of `neighbours.parquet` + corpus titles |
| Determinism | a second `s3_embed.py` run reports `new: 0`; a second `s5_blocked.py` run gives the same sha256 for `neighbours.parquet` | `shasum -a 256` |

## 6. Disk and memory

| Item | Size | Label |
|---|---|---|
| New cache rows: (17,457 + 250,654) x 1,024 x 4 B | 1.10 GB | Estimate (arithmetic) |
| `tmdb_ids.npy` + `text_md5.npy` (rewritten per chunk) | ~37 MB | Estimate |
| BM25 intermediate parquet (pool only) | tens of MB | Estimate |
| `lists_bm25.npy` + `lists_dense.npy` (`--keep-lists`) | 2.24 GB | Estimate (arithmetic) |
| `neighbours.parquet` | ~144 MB | Estimate (scaled from 5.9 MB at 11,485) |
| Backup of the current cache | 47 MB | Measured (`du`) |

Process memory during S3: model weights ~1.2 GB in unified memory, MPS driver peak 2.3 GB (Measured on samples), the
final cache load holds all vectors (~1.15 GB) plus a temp copy for norms. Estimate < 6 GB; recorded by
`/usr/bin/time -l` in the run.

## 7. Rollback

The cache is additive: new rows never change old ones, and every reader keys on (tmdb_id, text_md5), so extra rows
do not affect other slices. To undo the run anyway: restore the backup (`rm -r data/cache/embed/10eadc5018d5 && mv
data/cache/embed-backup-10eadc5018d5-<date> data/cache/embed/10eadc5018d5`) and delete `data/retrieval/<slice>/`.
Source data is only read. Nothing is published or committed by these steps.

## 8. What the owner must approve

1. The run itself: ~81 min (75-110) of GPU time on this laptop, on mains power, with other GPU jobs paused (owner
   question 1 in `PROJECT_STATUS.md`).
2. The snapshot: 2026-12-15 (279,624 films, matches every proof sample) or 2026-12-22 (280,123, current
   `cinematic.sqlite`).
3. 02 building the full-pool corpus slice (`data/corpus/pool-<snapshot>/`).
4. ~3.5 GB of local disk under the gitignored `data/` (cache, lists, neighbours).
No model download, no network use (`HF_HUB_OFFLINE=1`), no paid API, no publish, no commit.

## 9. Risks

- Another session writing the same cache at the same time: now refused by the writer lock. Sessions using an older
  copy of `s3_embed.py` (before P2B) do not take that lock.
- Throughput lower than in the samples if the laptop is shared or throttles: the ETA line per chunk shows it early;
  stop and resume later if needed.
- bf16 on MPS is not bit-reproducible across batch compositions (drift ~1e-6 in cosine on samples). The cache makes
  later runs deterministic; a full re-embed would give slightly different vectors and could swap near-tied neighbours.
