"""Shared code for the P1 proof slice, stages S3-S5 (agent 03). Pure functions; no I/O on import.

Reference definitions that 07 (export) and 08 (browser JS) must reproduce:
- tokenize(): BM25 tokenizer v1.
- bm25_scores(): BM25 scorer (formula in the docstring).
- fuse_bidir(): neighbour fusion "rrf-60-bidir".
"""
import fcntl
import hashlib
import json
import math
import os
import re
import unicodedata
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
# Slice selection (P2A): SF_SLICE=proof-s50000 runs the same stages on 02's 50,000-film sample.
# proof-s5000 keeps its P1S output path (data/index/); later slices write to data/retrieval/<slice>/ and 07's exporter
# reaches them through the symlink data/index/<slice> -> ../retrieval/<slice>.
SLICE = os.environ.get("SF_SLICE", "proof-s5000")
CORPUS = REPO / "data" / "corpus" / SLICE
INDEX = REPO / "data" / ("index" if SLICE == "proof-s5000" else "retrieval") / SLICE
GOLDEN_BM25 = HERE / "golden" / f"bm25_{SLICE.replace('-', '_')}.json"
LEX_MIN_CHARS = 40  # BM25 docs: overview_len >= 40 (ADR 0005); every proof-s5000 film passes (>= 150)
CACHE_EMBED = REPO / "data" / "cache" / "embed"
GPU_LOCK = REPO / "data" / "runs" / "gpu.lock"
# P1 cache (main checkout, read only): candidates.parquet + emb_qwen3.npy, same row order.
P1_DATA = Path("/Users/santhosh.kumar/Documents/GitHub_Personal/story-forensics/data/p1")

# ---------------- S3: embedding fingerprints ----------------
MODEL = "Qwen/Qwen3-Embedding-0.6B"
REVISION = "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"
QWEN_TASK = "Given a film plot synopsis, retrieve other films that tell the same or a very similar story"
EMBED_CFG = {  # document side: overview only, no prompt (as in P1 embed.py, which made data/p1/emb_qwen3.npy)
    "model": MODEL, "revision": REVISION, "input_template": "overview-v1", "prompt": None,
    "max_seq_length": 512, "dtype": "bfloat16", "pooling": "last-token+l2 (sentence-transformers config)",
}
EMBED_CFG_INST = dict(EMBED_CFG, input_template="overview-inst-v1", prompt=f"Instruct: {QWEN_TASK}\nQuery:")


def fp(cfg):
    """sha256 of canonical JSON; directory names use the first 12 hex (backend.md 1.1)."""
    return hashlib.sha256(json.dumps(cfg, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def load_corpus(cols, subset):
    """Corpus rows for one stage. subset: "pool" = in_pool films (embeddings, neighbours);
    "lexical" = overview_len >= LEX_MIN_CHARS, pool and non-pool (BM25 over the whole sample, ADR 0005 scope).
    proof-s5000 has in_pool always true and overviews >= 150 chars, so both subsets are the whole slice there."""
    import pandas as pd
    c = pd.read_parquet(CORPUS / "corpus.parquet", columns=sorted(set(cols) | {"in_pool", "overview"}))
    if subset == "pool": c = c[c.in_pool]
    elif subset == "lexical": c = c[c.overview.str.len() >= LEX_MIN_CHARS]
    else: raise ValueError(subset)
    return c[list(cols)].reset_index(drop=True)


def md5(text):
    return hashlib.md5(text.encode("utf-8")).hexdigest()


@contextmanager
def gpu_lock(owner="03-s3-embed"):
    """Exclusive non-blocking flock on data/runs/gpu.lock; fails at once if another job holds it."""
    GPU_LOCK.parent.mkdir(parents=True, exist_ok=True)
    f = open(GPU_LOCK, "a+")
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        f.close()
        raise SystemExit(f"{GPU_LOCK} is held by another job")
    f.seek(0); f.truncate(); f.write(f"{owner} pid={os.getpid()}\n"); f.flush()
    try:
        yield
    finally:
        f.seek(0); f.truncate(); f.flush()
        fcntl.flock(f, fcntl.LOCK_UN); f.close()


# ---------------- S4: BM25 tokenizer v1 and scorer ----------------
TOKENIZER_VERSION = "v1"
# P0 stopword list (experiments/retrieval/p0/fts_query.py STOP), copied verbatim so the golden file is self-contained.
STOPWORDS = sorted(set("""the and for with his her their its this that from into who when where what which while are was
were has have had but not they them him she he you your our out all one two can will would about after before over
than then there these those through until upon also just only more most some such very own being been off yet""".split()))
_STOP = frozenset(STOPWORDS)
_TOK = re.compile(r"[a-z0-9]+")
_ASCII_LOWER = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz")
K1, B = 1.2, 0.75


def tokenize(text):
    """Tokenizer v1. Steps, in order:
    1. Unicode NFC normalisation (JS: text.normalize("NFC")).
    2. Lowercase ASCII A-Z only; every other character is left as is (no full Unicode lowercasing, no accent stripping).
    3. Tokens = maximal runs of [a-z0-9]; every other character is a separator.
    4. Drop tokens shorter than 3 characters and tokens in STOPWORDS. No stemming. Duplicates are kept, in order.
    """
    t = unicodedata.normalize("NFC", text).translate(_ASCII_LOWER)
    return [w for w in _TOK.findall(t) if len(w) >= 3 and w not in _STOP]


class BM25:
    """Index over docs in sorted tmdb_id order. tf capped at 255 (u8), doc length = token count (u16, capped)."""

    def __init__(self, ids, texts, k1=K1, b=B):
        order = np.argsort(np.asarray(ids), kind="stable")
        self.ids = np.asarray(ids, dtype=np.int64)[order]
        self.k1, self.b = k1, b
        self.post = {}  # term -> list of (doc_index, tf)
        dl = []
        for i, j in enumerate(order):
            toks = tokenize(texts[j])
            dl.append(min(len(toks), 65535))
            for w, c in Counter(toks).items():
                self.post.setdefault(w, []).append((i, min(c, 255)))
        self.dl = np.array(dl, dtype=np.int64)
        self.N = len(self.ids)
        self.avgdl = float(self.dl.sum()) / self.N

    def idf(self, w):
        n = len(self.post[w])
        return math.log(1.0 + (self.N - n + 0.5) / (n + 0.5))

    def scores(self, query):
        """score(q, d) = sum over DISTINCT query terms w that occur in the index:
             idf(w) * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl))
           idf(w) = ln(1 + (N - df + 0.5) / (df + 0.5)); tf = capped term count in d; dl = d's token count.
           Query term frequency is ignored. Terms are summed in sorted (byte) order of the term string."""
        sc = np.zeros(self.N)
        for w in sorted(set(tokenize(query))):
            if w not in self.post: continue
            idf = self.idf(w)
            for i, tf in self.post[w]:
                sc[i] += idf * tf * (self.k1 + 1) / (tf + self.k1 * (1 - self.b + self.b * self.dl[i] / self.avgdl))
        return sc

    def top(self, query, k, exclude=None):
        """Docs with score > 0, by score desc then tmdb_id asc. Returns [(tmdb_id, score)]."""
        sc = self.scores(query)
        nz = np.nonzero(sc > 0)[0]
        if exclude is not None: nz = nz[self.ids[nz] != exclude]
        o = np.lexsort((self.ids[nz], -sc[nz]))[:k]
        return [(int(self.ids[nz[i]]), float(sc[nz[i]])) for i in o]


# ---------------- S5: fusion rrf-60-bidir ----------------
RRF_K, DEPTH, NB_K = 60, 1000, 50


def rank_matrix(S, ids, depth=DEPTH):
    """S: (n, n) score matrix in ids order, self already set to -inf, non-candidates to -inf.
    Returns R (n, n) float: 1-based rank of column j in row i's list (score desc, tmdb_id asc), inf beyond depth
    or where S is -inf."""
    n = S.shape[0]
    R = np.full((n, n), np.inf)
    for i in range(n):
        row = S[i]
        o = np.lexsort((ids, -row))[:depth]
        o = o[np.isfinite(row[o])]
        R[i, o] = np.arange(1, len(o) + 1)
    return R


def rrf(R):
    """1 / (RRF_K + rank), 0 where rank is inf."""
    return np.where(np.isfinite(R), 1.0 / (RRF_K + R), 0.0)


def topk_rows(F, ids, k):
    """Top-k columns per row by F desc, tmdb_id asc; entries with F <= 0 dropped."""
    out = []
    for i in range(F.shape[0]):
        o = np.lexsort((ids, -F[i]))[:k]
        out.append([j for j in o if F[i, j] > 0])
    return out


def fuse_bidir(R_bm25, R_dense, ids, k=NB_K):
    """rrf-60-bidir. s(a->b) = sum over m in {bm25, dense} of 1/(60 + r_m(a->b)), ranks <= DEPTH only.
    F(a, b) = s(a->b) + s(b->a) (symmetric). a's list = top-k b != a by F desc, tmdb_id asc.
    src bits: 0 = BM25 rank <= k in either direction; 1 = dense rank <= k in either direction;
    2 = b is NOT in a's top-k under forward-only s(a->.) (it got in through the reverse direction); 3 = reranked (0).
    Returns list of (row index, rank, col index, F, u8 score, src)."""
    s = rrf(R_bm25) + rrf(R_dense)
    F = s + s.T
    np.fill_diagonal(F, 0.0); np.fill_diagonal(s, 0.0)
    fwd = topk_rows(s, ids, k)
    nb = topk_rows(F, ids, k)
    bm_near = np.minimum(R_bm25, R_bm25.T) <= k
    de_near = np.minimum(R_dense, R_dense.T) <= k
    rows = []
    for i, lst in enumerate(nb):
        f_set = set(fwd[i]); top = F[i, lst[0]] if lst else 1.0
        for r, j in enumerate(lst, 1):
            src = int(bm_near[i, j]) | int(de_near[i, j]) << 1 | int(j not in f_set) << 2
            rows.append((i, r, j, float(F[i, j]), int(round(255 * F[i, j] / top)), src))
    return rows
