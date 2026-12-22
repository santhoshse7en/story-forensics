"""Build the P1 candidate set: a seeded random sample of N_SAMPLE narrative-pool films + every pilot film.

Writes data/p1/candidates.parquet (tmdb_id, title, lang, year, vote_count, overview, in_pool, is_gold) and a small
summary to results/candidates_summary.json. Read-only on the source DB.
"""
import json

import numpy as np
import pandas as pd

from common import DATA, N_SAMPLE, POOL_SQL, RES, SEED, gold_ids, src

con = src()
pool = np.array(sorted(r for (r,) in con.execute(POOL_SQL)), dtype=np.int64)
rng = np.random.default_rng(SEED)
sample = set(rng.choice(pool, N_SAMPLE, replace=False).tolist())
gold = gold_ids()
ids = sorted(sample | set(gold))
q = f"""SELECT tmdb_id, title, original_language AS lang, substr(release_date,1,4) AS year, vote_count, overview
        FROM movies WHERE tmdb_id IN ({",".join(map(str, ids))})"""
df = pd.read_sql_query(q, con)
pool_set = set(pool.tolist())
df["in_pool"] = df.tmdb_id.isin(pool_set)
df["is_gold"] = df.tmdb_id.isin(gold)
df = df.sort_values("tmdb_id").reset_index(drop=True)
df.to_parquet(DATA / "candidates.parquet", index=False)
s = dict(pool_size=int(len(pool)), seed=SEED, sample=N_SAMPLE, gold_films=len(gold),
         gold_already_in_sample=len(set(gold) & sample), candidates=int(len(df)),
         gold_not_in_pool=df[df.is_gold & ~df.in_pool][["tmdb_id", "title", "lang"]].to_dict("records"),
         gold_overview_chars_min=int(df[df.is_gold].overview.str.len().min()),
         overview_chars_mean=round(float(df.overview.str.len().mean()), 1),
         sample_lang_top=df.lang.value_counts().head(12).to_dict())
(RES / "candidates_summary.json").write_text(json.dumps(s, indent=1))
print(json.dumps(s, indent=1))
