"""How often does the baseline input text exceed MiniLM's max_seq_length=160 (build_story_embeddings.py:42,58)?

Tokenizer only (no model weights loaded), from the local HF cache, offline. Run with cinematic-universe/.venv-embed:
  HF_HUB_OFFLINE=1 .venv-embed/bin/python token_truncation_check.py
Re-creates the build script's text() exactly (build_story_embeddings.py:45-47).
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from transformers import AutoTokenizer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pilot_pairs import POSITIVES  # noqa: E402

CU = Path("/Users/santhosh.kumar/Documents/GitHub_Personal/cinematic-universe/data")
SEQ = 160


def text(r):
    lst = lambda v: ", ".join(list(v)[:20]) if v is not None and len(v) else "none"
    return f"Genres: {lst(r.genres)}. Themes: {lst(r.keywords)}. Story: {r.overview or ''}".strip()


tok = AutoTokenizer.from_pretrained("sentence-transformers/all-MiniLM-L6-v2")
cat = pd.read_parquet(CU / "catalog.parquet", columns=["tmdb_id", "kind", "genres", "keywords", "overview", "vote_count"])
film = cat[(cat.kind == "film") & (cat.overview.fillna("").str.len() > 0)]
rng = np.random.default_rng(0)
for name, sub in (("random 20k films with overview", film.iloc[rng.choice(len(film), 20000, replace=False)]),
                  ("films with >=25 votes (all)", film[film.vote_count.fillna(0) >= 25])):
    L = np.array([len(x) for x in tok([text(r) for r in sub.itertuples(index=False)], add_special_tokens=True)["input_ids"]])
    print(f"{name}: n={len(L):,} median tokens {int(np.median(L))}, p90 {int(np.percentile(L, 90))}, "
          f"> {SEQ}: {(L > SEQ).mean() * 100:.1f}%")
pids = {x for a, b, _ in POSITIVES for x in (a, b)}
sub = film[film.tmdb_id.isin(pids)]
L = [len(x) for x in tok([text(r) for r in sub.itertuples(index=False)])["input_ids"]]
print(f"pilot films: n={len(L)}, > {SEQ} tokens: {sum(l > SEQ for l in L)}; max {max(L)}")
