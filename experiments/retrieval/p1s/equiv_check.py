"""Equivalence check: s5_blocked.py output vs the reference s5_neighbours.py output (exact, every column).

Usage: [SF_SLICE=...] python equiv_check.py [reference.parquet] [candidate.parquet]   (defaults: neighbours.parquet,
neighbours_blocked.parquet in the slice's INDEX). Exit 1 on any difference; prints per-column difference counts.
"""
import sys

import numpy as np
import pandas as pd

from p1s_lib import INDEX, SLICE

ref = pd.read_parquet(INDEX / (sys.argv[1] if len(sys.argv) > 1 else "neighbours.parquet"))
new = pd.read_parquet(INDEX / (sys.argv[2] if len(sys.argv) > 2 else "neighbours_blocked.parquet"))
same = ref.shape == new.shape and list(ref.dtypes) == list(new.dtypes) and ref.equals(new)
print(f"{SLICE}: reference {ref.shape}, blocked {new.shape}, identical={same}")
if not same and ref.shape == new.shape:
    for c in ref.columns:
        print(c, int((ref[c].to_numpy() != new[c].to_numpy()).sum()))
    d = np.abs(ref.score.to_numpy() - new.score.to_numpy()).max()
    print("max |score diff|", d)
sys.exit(0 if same else 1)
