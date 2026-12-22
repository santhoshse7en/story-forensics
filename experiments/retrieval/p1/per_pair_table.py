"""Join per-pair ranks across methods into one wide table (results/per_pair_wide.csv) plus a markdown version.

Columns: pair number and label from p0/pilot_pairs.py, source/target tmdb_ids, and "fwd/rev" ranks for each method.
'-' = not retrieved (BM25 / RRF only return a top-1000 list). Joinable with 01's P1_EVAL_PAIRS.md by tmdb_id pair.
"""
import pandas as pd

from common import POSITIVES, RES

df = pd.read_csv(RES / "pilot_per_pair.csv")
rr = pd.read_csv(RES / "rerank_rrf_bm25+qwen3_inst_k50.csv").assign(method="rerank50(rrf_bm25+qwen3_inst)")
rr = rr.rename(columns={"reranked": "rank"})[["pair", "dir", "method", "rank"]]
df = pd.concat([df[["pair", "dir", "method", "rank"]], rr])
M = ["bm25", "minilm", "mpnet", "qwen3", "qwen3_inst", "qwen3_inst_d256", "rrf_bm25+minilm", "rrf_bm25+qwen3_inst",
     "rerank50(rrf_bm25+qwen3_inst)"]
f = lambda x: "-" if pd.isna(x) else str(int(x))
rows = []
for i, (a, b, lab) in enumerate(POSITIVES, 1):
    r = dict(pair=i, label=lab, source=a, target=b)
    for m in M:
        s = df[(df.pair == i) & (df.method == m)].set_index("dir")["rank"]
        r[m] = f"{f(s.get('fwd'))}/{f(s.get('rev'))}"
    rows.append(r)
W = pd.DataFrame(rows)
W.to_csv(RES / "per_pair_wide.csv", index=False)
md = ["| # | pair | ids | " + " | ".join(M) + " |", "|" + "---|" * (len(M) + 3)]
for r in rows:
    md.append(f"| {r['pair']} | {r['label']} | {r['source']}→{r['target']} | " + " | ".join(r[m] for m in M) + " |")
(RES / "per_pair_wide.md").write_text("\n".join(md) + "\n")
print("\n".join(md))
