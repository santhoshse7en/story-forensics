"""Self-tests for the P1 experiment helpers and artefact consistency. Run: python selftest.py"""
import json

import numpy as np
import pandas as pd

from common import DATA, POSITIVES, RES, gold_ids, rank_of
from static_sizing_lib import toks, varint

assert rank_of([5, 7, 9], 7) == 2 and rank_of([5], 4) is None
assert varint(300) == b"\xac\x02" and toks("The DOG's 1999") == ["dog", "1999"]
cand = pd.read_parquet(DATA / "candidates.parquet")
assert cand.tmdb_id.is_unique and set(gold_ids()) <= set(cand.tmdb_id), "gold films missing"
assert cand.overview.str.len().min() > 0
for m in ("minilm", "mpnet", "qwen3", "qwen3_fp16"):
    E = np.load(DATA / f"emb_{m}.npy")
    assert E.shape[0] == len(cand), m
    n = np.linalg.norm(E, axis=1); assert abs(n.min() - 1) < 1e-3 and abs(n.max() - 1) < 1e-3, m
qi = np.load(DATA / "qemb_qwen3_ids.npy")
assert set(qi.tolist()) == set(gold_ids())
S = pd.read_csv(RES / "pilot_summary.csv")
assert set(S[S.dir == "fwd"].n) == {len(POSITIVES)}
s = json.loads((RES / "candidates_summary.json").read_text())
assert s["candidates"] == len(cand)
print("p1 selftest ok:", len(cand), "candidates,", len(gold_ids()), "gold films")
