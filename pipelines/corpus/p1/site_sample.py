"""Usage: python3 -I pipelines/corpus/p1/site_sample.py <scratch_dir>  (needs work.db from pool_flags.sql)
Serialise a 10k in-pool sample in candidate site-subset shapes; measure raw/gzip sizes.
Source opened read-only (mode=ro). Output only to the scratchpad."""
import sqlite3, json, gzip, re, sys, unicodedata
SRC = "file:/Users/santhosh.kumar/Documents/GitHub_Personal/cinematic-universe/data/tmdb/cinematic.sqlite?mode=ro"
W = sqlite3.connect(sys.argv[1] + "/work.db")
ids = [r[0] for r in W.execute("select tmdb_id from fr where primary_reason='in_pool' "
                               "order by (tmdb_id*2654435761)%4294967296 limit 10000")]
S = sqlite3.connect(SRC, uri=True)
S.execute("create temp table s(tmdb_id integer primary key)")  # temp schema only
S.executemany("insert into temp.s values (?)", [(i,) for i in ids])
rows = S.execute("select m.tmdb_id, m.title, m.original_title, substr(m.release_date,1,4), m.original_language, "
                 "m.runtime, m.overview, m.poster_path from movies m join temp.s using(tmdb_id)").fetchall()
gen = {}
for t, g in S.execute("select g.tmdb_id, g.genre_id from movie_genres g join temp.s using(tmdb_id) order by g.tmdb_id, g.[order]"):
    gen.setdefault(t, []).append(g)
dirs = {}
for t, n in S.execute("select c.tmdb_id, p.name from crew c join temp.s using(tmdb_id) join people p using(person_id) where c.job='Director'"):
    dirs.setdefault(t, []).append(n)
def norm(x):
    x = unicodedata.normalize("NFC", x or "").replace(" ", " ")
    return re.sub(r"\s+", " ", x).strip()
def excerpt(x, n=200):
    if len(x) <= n: return x
    cut = x[:n].rsplit(" ", 1)[0]
    return cut + "…"
def rec(r, level):
    t, title, ot, yr, lang, rt, ov, poster = r
    d = {"id": t, "t": title, "y": int(yr) if yr else None, "l": lang, "g": gen.get(t, [])}
    if ot and ot != title: d["ot"] = ot
    if level >= 1: d["rt"] = rt; d["d"] = dirs.get(t, [])[:2]
    if level == 2: d["x"] = excerpt(norm(ov))
    if level == 3: d["x"] = norm(ov)
    if level >= 4: d["x"] = norm(ov); d["p"] = poster
    return d
out = {}
for name, lvl in [("L0_ident", 0), ("L1_ident_rt_dir", 1), ("L2_excerpt200", 2), ("L3_full_overview", 3), ("L4_full_plus_poster", 4)]:
    s = json.dumps([rec(r, lvl) for r in rows], ensure_ascii=False, separators=(",", ":")).encode()
    open(f"{sys.argv[1]}/{name}.json", "wb").write(s)
    out[name] = (len(s), len(gzip.compress(s, 9)))
print("n", len(rows))
for k, (raw, gz) in out.items(): print(k, raw, gz)
