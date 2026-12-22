"""P0 pilot: where does the remake partner sit in the existing MiniLM story neighbours?

Read-only. Run with cinematic-universe/.venv/bin/python (numpy + pandas). Loads story_embed/*.npy with mmap.
For each pilot pair reports:
  list_rank  rank of the partner in the precomputed top-200 list (story_idx.npy), or None
  indexed    whether the partner is in the searchable set the lists were built over (re-derived from the build
             script's filter: source_status ok, status in OUT_STATUSES, vote_count >= 25)
  exact_rank rank of the partner when the same MiniLM vectors are searched exhaustively over every catalog movie
             with a non-empty overview (no vote filter), self excluded
"""
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from metrics import summary  # noqa: E402
from pilot_pairs import NEGATIVES, POSITIVES  # noqa: E402

CU = Path("/Users/santhosh.kumar/Documents/GitHub_Personal/cinematic-universe/data")
SE = CU / "story_embed"
OUT_STATUSES = ["Released", "Returning Series", "Ended", "Canceled"]  # scripts/shared/common.py:35

t0 = time.time()
cat = pd.read_parquet(CU / "catalog.parquet", columns=["tmdb_id", "kind", "title", "lang", "year", "vote_count",
                                                       "status", "source_status", "overview"])
ids = np.load(SE / "tmdb_ids.npy", mmap_mode="r")
assert len(ids) == len(cat) and np.array_equal(np.asarray(ids), cat["tmdb_id"].to_numpy()), "row order mismatch"
idx = np.load(SE / "story_idx.npy", mmap_mode="r")
sim = np.load(SE / "story_sim.npy", mmap_mode="r")
emb = np.load(SE / "emb.npy", mmap_mode="r")
meta = json.loads((SE / "meta.json").read_text())

db = ((cat["source_status"].fillna("ok") == "ok") & cat["status"].fillna("Released").isin(OUT_STATUSES)
      & (cat["vote_count"].fillna(0) >= 25)).to_numpy()
print(f"catalog rows {len(cat):,}; kinds {cat['kind'].value_counts().to_dict()}")
print(f"re-derived searchable {int(db.sum()):,} (meta.json says {meta['searchable']:,}); "
      f"searchable movies {int((db & (cat['kind'] == 'film').to_numpy()).sum()):,}")
movie = (cat["kind"] == "film").to_numpy()
has_ov = cat["overview"].fillna("").str.len().to_numpy() > 0
cand = np.flatnonzero(movie & has_ov)
print(f"exhaustive-search candidates (movies with overview): {len(cand):,}")
Ec = np.asarray(emb[cand], dtype=np.float32)  # ~1.1M x 384 float32 ~ 1.7 GB
row_of = {int(t): r for r, t in zip(np.flatnonzero(movie), cat["tmdb_id"].to_numpy()[movie])}
pos_in_cand = {int(r): i for i, r in enumerate(cand)}


def info(a, b):
    ra, rb = row_of[a], row_of[b]
    lst = np.asarray(idx[ra])
    hit = np.flatnonzero(lst == rb)
    list_rank = int(hit[0]) + 1 if len(hit) else None
    q = np.asarray(emb[ra], dtype=np.float32)
    s = Ec @ q
    if ra in pos_in_cand: s[pos_in_cand[ra]] = -9
    cos = float(np.asarray(emb[rb], dtype=np.float32) @ q)
    exact_rank = int((s > cos).sum()) + 1 if rb in pos_in_cand else None
    return dict(list_rank=list_rank, indexed=bool(db[rb]), cos=round(cos, 4), exact_rank=exact_rank,
                sim1=float(sim[ra, 0]), sim10=float(sim[ra, 9]), sim200=float(sim[ra, 199]))


rows = []
for a, b, lab in POSITIVES:
    for d, (q, t) in (("fwd", (a, b)), ("rev", (b, a))):
        rows.append(dict(pair=lab, dir=d, q=q, t=t, **info(q, t)))
df = pd.DataFrame(rows)
pd.set_option("display.width", 250); pd.set_option("display.max_colwidth", 70); pd.set_option("display.max_rows", 200)
print(df.drop(columns=["q", "t"]).to_string(index=False))

cl = lambda s: [None if pd.isna(x) else int(x) for x in s]
for d in ("fwd", "rev"):
    sub = df[df.dir == d]
    print(d, "precomputed list:", {k: round(v, 3) for k, v in summary(cl(sub.list_rank)).items()})
    print(d, "exhaustive MiniLM:", {k: round(v, 3) for k, v in summary(cl(sub.exact_rank)).items()})
best = df.groupby("pair").agg(lr=("list_rank", "min"), er=("exact_rank", "min"))
print("either-direction precomputed list:", {k: round(v, 3) for k, v in summary(cl(best.lr)).items()})
print("either-direction exhaustive:", {k: round(v, 3) for k, v in summary(cl(best.er)).items()})
print(f"partner not indexed (fwd): {int((~df[df.dir=='fwd'].indexed).sum())}; (rev): {int((~df[df.dir=='rev'].indexed).sum())}")
print("positive cosine: median", round(float(df.cos.median()), 4), "min", df.cos.min(), "max", df.cos.max())

print("\nNEGATIVES (same trope, believed unrelated)")
neg = pd.DataFrame([dict(pair=lab, **info(a, b)) for a, b, lab in NEGATIVES])
print(neg.to_string(index=False))
print(f"done in {time.time() - t0:.0f}s")
