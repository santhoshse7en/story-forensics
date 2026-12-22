"""P0 BM25 feasibility: SQLite FTS5 over the narrative-feature pool's overviews (overview text only, no titles).

Read-only on the source DB (opened with mode=ro). Writes ONE scratch file (argv[1]); delete it afterwards.
Pool (as in docs/PHASE0_AUDIT.md): runtime > 40, not Documentary (genre 99), adult = 0, plus overview non-empty.
Query = the query film's own overview, tokenised (lowercase alnum, len >= 3, minus a small stopword list), OR-ed.
Run: cinematic-universe/.venv/bin/python bm25_fts5_feasibility.py /private/tmp/.../scratchpad/fts_p0.sqlite
"""
import os
import sqlite3
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from metrics import summary  # noqa: E402
from pilot_pairs import NEGATIVES, POSITIVES  # noqa: E402
from fts_query import query  # noqa: E402

SRC = "/Users/santhosh.kumar/Documents/GitHub_Personal/cinematic-universe/data/tmdb/cinematic.sqlite"
OUT = sys.argv[1]
K = 1000

if os.path.exists(OUT): os.remove(OUT)
t0 = time.time()
src = sqlite3.connect(f"file:{SRC}?mode=ro", uri=True)
pool = src.execute("""SELECT tmdb_id, overview FROM movies
  WHERE runtime > 40 AND COALESCE(adult,0) = 0 AND overview IS NOT NULL AND length(overview) > 0
  AND tmdb_id NOT IN (SELECT tmdb_id FROM movie_genres WHERE genre_id = 99)""").fetchall()
t_read = time.time() - t0
print(f"pool with overview: {len(pool):,} films (read {t_read:.1f}s)")

db = sqlite3.connect(OUT)
db.execute("CREATE VIRTUAL TABLE f USING fts5(overview, tokenize='porter unicode61 remove_diacritics 2')")
t1 = time.time()
db.executemany("INSERT INTO f(rowid, overview) VALUES (?, ?)", pool)
db.commit()
t_ins = time.time() - t1
db.execute("INSERT INTO f(f) VALUES ('optimize')"); db.commit()
t_build = time.time() - t1
db.execute("VACUUM")
print(f"FTS5 insert {t_ins:.1f}s, insert+optimize {t_build:.1f}s, size {os.path.getsize(OUT) / 1e6:.1f} MB")

ov = dict(pool)


def rank(a, b):
    if a not in ov: return "query-not-in-pool", None, 0
    if b not in ov: return "target-not-in-pool", None, 0
    q = query(ov[a])
    t = time.perf_counter()
    res = [r for (r,) in db.execute("SELECT rowid FROM f WHERE f MATCH ? ORDER BY bm25(f) LIMIT ?", (q, K + 1))]
    ms = (time.perf_counter() - t) * 1000
    res = [r for r in res if r != a][:K]
    return "ok", (res.index(b) + 1 if b in res else None), ms


lat, out = [], {"fwd": [], "rev": []}
for a, b, lab in POSITIVES:
    line = []
    for d, (q, t) in (("fwd", (a, b)), ("rev", (b, a))):
        st, r, ms = rank(q, t)
        out[d].append(r); lat.append(ms) if st == "ok" else None
        line.append(f"{d} {st} rank={r} {ms:.0f}ms")
    print(f"{lab:80s} | " + " | ".join(line))
for d in out:
    print(d, {k: round(v, 3) for k, v in summary(out[d]).items()})
best = [min([x for x in p if x is not None], default=None) for p in zip(out["fwd"], out["rev"])]
print("either", {k: round(v, 3) for k, v in summary(best).items()})
print("NEGATIVES (rank of B for query A, top-1000):")
for a, b, lab in NEGATIVES:
    st, r, ms = rank(a, b); print(f"  {lab}: {st} rank={r}")
lat.sort()
print(f"query latency ms over {len(lat)} queries (top-{K + 1}, warm): median {statistics.median(lat):.0f}, "
      f"p90 {lat[int(0.9 * len(lat)) - 1]:.0f}, max {lat[-1]:.0f}")
print(f"total {time.time() - t0:.0f}s")
