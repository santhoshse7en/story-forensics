"""Browser BM25 index size on the FULL narrative pool (287,278 overviews). Lexical only: no model, no embedding.

Same tokenizer and posting encoding as static_sizing.py (varint doc gaps + 1-byte tf; term-hash shards; gzip -6).
Measures total size per shard count and bytes fetched for (a) the 54 pilot overview queries and (b) short
free-text queries (first 6 and 12 content words of each pilot overview). Read-only on the source DB.
Writes results/bm25_fullpool.json. Nothing large is written.
"""
import gzip
import json
import zlib
from collections import Counter, defaultdict

import numpy as np

from common import POOL_SQL, POSITIVES, RES, src
from static_sizing_lib import toks, varint

con = src()
rows = con.execute(f"SELECT tmdb_id, overview FROM movies WHERE tmdb_id IN ({POOL_SQL}) ORDER BY tmdb_id").fetchall()
N = len(rows)
post = defaultdict(list)
for i, (_, ov) in enumerate(rows):
    for w, c in Counter(toks(ov)).items(): post[w].append((i, min(c, 255)))
enc = {}
for w, pl in post.items():
    b = bytearray(w.encode() + b"\0" + varint(len(pl))); prev = 0
    for i, c in pl: b += varint(i - prev) + bytes([c]); prev = i
    enc[w] = bytes(b)
ovs = dict(con.execute("SELECT tmdb_id, overview FROM movies WHERE tmdb_id IN (%s)" %
                       ",".join(str(x) for a, b, _ in POSITIVES for x in (a, b))).fetchall())
qsets = {"full_overview": [], "first12": [], "first6": []}
for a, b, _ in POSITIVES:
    for q in (a, b):
        t = [w for w in toks(ovs[q]) if w in enc]
        u = list(dict.fromkeys(t))
        qsets["full_overview"].append(u); qsets["first12"].append(u[:12]); qsets["first6"].append(u[:6])
out = dict(N=N, terms=len(enc), postings=sum(len(v) for v in post.values()),
           postings_raw_MB=round(sum(map(len, enc.values())) / 1e6, 1), side_arrays_MB=round(N * 6 / 1e6, 2))
dfs = np.array([len(v) for v in post.values()])
out["df_quantiles"] = {q: int(np.quantile(dfs, q)) for q in (0.5, 0.9, 0.99, 0.999)}
out["max_df_term"] = max(post, key=lambda w: len(post[w])), int(dfs.max())
for S in (1024, 4096, 16384):
    by = defaultdict(list)
    for w, e in enc.items(): by[zlib.crc32(w.encode()) % S].append(e)
    gsz = {s: len(gzip.compress(b"".join(v), 6)) for s, v in by.items()}
    g = np.array(list(gsz.values()))
    r = dict(total_gzip_MB=round(g.sum() / 1e6, 1), files=len(g), shard_KB_median=round(float(np.median(g)) / 1e3, 1),
             shard_KB_max=round(float(g.max()) / 1e3, 1))
    for name, qs in qsets.items():
        f = [sum(gsz[s] for s in {zlib.crc32(w.encode()) % S for w in q}) for q in qs]
        r[f"fetch_{name}_KB_median"] = round(float(np.median(f)) / 1e3, 1)
        r[f"fetch_{name}_KB_p90"] = round(float(np.percentile(f, 90)) / 1e3, 1)
        r[f"fetch_{name}_requests_median"] = int(np.median([len({zlib.crc32(w.encode()) % S for w in q}) for q in qs]))
    out[f"S{S}"] = r
(RES / "bm25_fullpool.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
