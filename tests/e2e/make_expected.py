"""Expected values for the P1S browser acceptance run (09).

Reads 02's corpus and 03's neighbour lists (read-only) and writes one JSON file:
the films to load cold, a same-shard and a different-shard warm pair, and the
neighbour order of 20 films drawn with a fixed seed.

Usage (from the worktree root):
  PYTHONDONTWRITEBYTECODE=1 <venv python> tests/e2e/make_expected.py <out.json>
"""
import json
import random
import sys

import pandas as pd

SEED = 20261222
SHARDS = 512  # films/neighbours shard count in the proof-s5000 export (id mod 512)


def main(out):
    corpus = pd.read_parquet("data/corpus/proof-s5000/corpus.parquet",
                             columns=["id", "title", "original_language", "vote_count"])
    nb = pd.read_parquet("data/index/proof-s5000/neighbours.parquet",
                         columns=["tmdb_id", "rank", "neighbour_id"])
    ids = sorted(int(i) for i in corpus["id"])
    idset = set(ids)
    for need in (578, 238, 77):
        assert need in idset, need
    # Indian-language film: the most-voted Hindi film and the most-voted Tamil film in the slice.
    indian = []
    for lang in ("hi", "ta"):
        sub = corpus[corpus.original_language == lang].sort_values(["vote_count", "id"], ascending=[False, True])
        r = sub.iloc[0]
        indian.append({"id": int(r.id), "title": r.title, "lang": lang})
    same_shard = [i for i in ids if i % SHARDS == 578 % SHARDS and i != 578]
    rng = random.Random(SEED)
    sample = rng.sample(ids, 20)
    nb = nb.sort_values(["tmdb_id", "rank"])
    expected = {int(k): [int(x) for x in g["neighbour_id"]] for k, g in nb[nb.tmdb_id.isin(sample)].groupby("tmdb_id")}
    titles = dict(zip(corpus["id"].astype(int), corpus["title"]))
    doc = {
        "seed": SEED,
        "cold_films": [{"id": 578, "title": titles[578]}, {"id": 238, "title": titles[238]},
                       {"id": 77, "title": titles[77]}] + indian,
        "warm": {"first": 578, "same_shard": same_shard[0], "other_shard": 238},
        "neighbour_sample": [{"id": i, "title": titles[i], "neighbours": expected[i]} for i in sample],
    }
    with open(out, "w") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print(json.dumps({"cold_films": doc["cold_films"], "warm": doc["warm"],
                      "sample_ids": sample}, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1])
