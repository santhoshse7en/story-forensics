"""Rerank a hybrid list's top-k with Qwen3-Reranker-0.6B (CrossEncoder, MPS) and report the partner's new rank.

Usage: HF_HUB_OFFLINE=1 python rerank.py <list_name> <k>   e.g. rrf_bm25+qwen3_inst 50
Needs data/p1/lists.pkl from evaluate.py. A partner outside the top-k keeps its stage-1 rank (it cannot be promoted).
Query and document are the two overviews. Writes results/rerank_<list>_k<k>.csv and appends to results/rerank_runs.jsonl.
"""
import json
import pickle
import resource
import sys
import time

import pandas as pd
import torch
from sentence_transformers import CrossEncoder

from common import DATA, NEGATIVES, POSITIVES, RERANKER, RES, mrr, rank_of, recall_at

name, k = sys.argv[1], int(sys.argv[2])
INSTR = ("Given a film plot synopsis, judge whether the document describes the same story, "
         "for example a remake or an adaptation of the same film")
lists = pickle.load(open(DATA / "lists.pkl", "rb"))
cand = pd.read_parquet(DATA / "candidates.parquet")
ov = dict(zip(cand.tmdb_id, cand.overview))
t0 = time.time()
ce = CrossEncoder(RERANKER[0], revision=RERANKER[1], device="mps", max_length=1024,
                  prompts={"film": INSTR}, default_prompt_name="film")
t_load = time.time() - t0
rows, n_pairs, t_score, peak = [], 0, 0.0, 0
for pi, (a, b, lab) in enumerate(POSITIVES):
    for d, (q, t) in (("fwd", (a, b)), ("rev", (b, a))):
        lst = lists[(q, name)]
        head = lst[:k]
        t1 = time.time()
        sc = ce.predict([(ov[q], ov[x]) for x in head], batch_size=16, show_progress_bar=False)
        t_score += time.time() - t1; n_pairs += len(head)
        peak = max(peak, torch.mps.driver_allocated_memory())
        new = [x for _, x in sorted(zip(sc, head), key=lambda z: -z[0])] + lst[k:]
        before, after = rank_of(lst, t), rank_of(new, t)
        tscore = float(sc[head.index(t)]) if t in head else None
        rows.append(dict(pair=pi + 1, label=lab, dir=d, query=q, target=t, stage1=before, reranked=after,
                         target_score=tscore, top1_score=float(max(sc))))
df = pd.DataFrame(rows)
df.to_csv(RES / f"rerank_{name}_k{k}.csv", index=False)
neg = []
for a, b, lab in NEGATIVES:
    lst = lists.get((a, name))
    if lst is None or b not in lst[:k]:
        neg.append(dict(label=lab, stage1=rank_of(lst, b) if lst else None, reranked=None, score=None)); continue
    head = lst[:k]
    sc = ce.predict([(ov[a], ov[x]) for x in head], batch_size=16, show_progress_bar=False)
    new = [x for _, x in sorted(zip(sc, head), key=lambda z: -z[0])]
    neg.append(dict(label=lab, stage1=rank_of(lst, b), reranked=rank_of(new, b), score=float(sc[head.index(b)])))
cl = lambda s: [None if pd.isna(x) else int(x) for x in s]
summ = lambda r: {"R@1": round(recall_at(r, 1), 3), "R@10": round(recall_at(r, 10), 3),
                  "R@50": round(recall_at(r, 50), 3), "MRR": round(mrr(r), 3)}
rec = dict(list=name, k=k, instruction=INSTR, pairs_scored=n_pairs, score_s=round(t_score, 1),
           pairs_per_s=round(n_pairs / t_score, 1), ms_per_query=round(t_score / 54 * 1000),
           load_s=round(t_load, 1), peak_mps_driver_gb=round(peak / 1e9, 2),
           peak_rss_gb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9, 2))
for d in ("fwd", "rev"):
    s = df[df.dir == d]
    rec[f"stage1_{d}"] = summ(cl(s.stage1)); rec[f"rerank_{d}"] = summ(cl(s.reranked))
rec["stage1_either"] = summ(cl(df.groupby("pair").stage1.min())); rec["rerank_either"] = summ(cl(df.groupby("pair").reranked.min()))
rec["negatives"] = neg
rec["pos_target_score_min_median"] = [round(df.target_score.min(), 3), round(df.target_score.median(), 3)]
with open(RES / "rerank_runs.jsonl", "a") as f: f.write(json.dumps(rec) + "\n")
print(json.dumps(rec, indent=1))
print(df[["pair", "dir", "stage1", "reranked", "target_score", "top1_score"]].to_string(index=False))
