"""Shared paths, pool definition and candidate set for the P1 retrieval experiments (agent 03).

Source DB is opened read-only (mode=ro). Large artefacts go to story-forensics/data/p1/ (gitignored).
Reuses the P0 pilot pairs and metrics (experiments/retrieval/p0/).
"""
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "p0"))
from metrics import mrr, recall_at, summary  # noqa: E402,F401
from pilot_pairs import NEGATIVES, POSITIVES  # noqa: E402,F401

SRC = "/Users/santhosh.kumar/Documents/GitHub_Personal/cinematic-universe/data/tmdb/cinematic.sqlite"
REPO = HERE.parents[2]
DATA = REPO / "data" / "p1"
RES = HERE / "results"
DATA.mkdir(parents=True, exist_ok=True)
RES.mkdir(parents=True, exist_ok=True)

SEED = 20261222
N_SAMPLE = 20000

# Narrative pool, ADR 0002: movies only, runtime > 40, not adult, video = 0, not Documentary, overview >= 150 chars.
POOL_SQL = """SELECT tmdb_id FROM movies
  WHERE runtime > 40 AND COALESCE(adult,0) = 0 AND COALESCE(video,0) = 0
  AND overview IS NOT NULL AND length(overview) >= 150
  AND tmdb_id NOT IN (SELECT tmdb_id FROM movie_genres WHERE genre_id = 99)"""

MODELS = {  # short name -> HF id, pinned revision (cached snapshot hash)
    "minilm": ("sentence-transformers/all-MiniLM-L6-v2", "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"),
    "mpnet": ("sentence-transformers/all-mpnet-base-v2", "e8c3b32edf5434bc2275fc9bab85f82640a19130"),
    "qwen3": ("Qwen/Qwen3-Embedding-0.6B", "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"),
}
RERANKER = ("Qwen/Qwen3-Reranker-0.6B", "e61197ed45024b0ed8a2d74b80b4d909f1255473")
# Task instruction for the Qwen3 query side (the card recommends a task-specific English instruction).
QWEN_TASK = "Given a film plot synopsis, retrieve other films that tell the same or a very similar story"


def src():
    return sqlite3.connect(f"file:{SRC}?mode=ro", uri=True)


def gold_ids():
    return sorted({x for a, b, _ in POSITIVES + NEGATIVES for x in (a, b)})


def rank_of(lst, target):
    """1-based rank of target in a ranked id list, None if absent."""
    try:
        return lst.index(target) + 1
    except ValueError:
        return None
