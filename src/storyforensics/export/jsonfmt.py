"""Canonical JSON, deterministic gzip, content-hashed names, overview cut (backend.md 1.2 rule 3, 2.2, C8). Owner: 07."""
from __future__ import annotations

import gzip
import hashlib
import json
import zlib

N_SHARDS = 512        # per-film kinds: tmdb_id mod 512
N_TERM_SHARDS = 4096  # bm25: crc32(term) mod 4096
X_MAX = 600           # overview cut, code points (licensing.md section 3)


def dumps(obj) -> bytes:
    """Fixed key order (as built), compact separators, UTF-8, no NaN."""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def gz(raw: bytes) -> bytes:
    """gzip level 9, mtime 0, no file name: same bytes in, same bytes out (for one zlib build)."""
    return gzip.compress(raw, compresslevel=9, mtime=0)


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def h16(b: bytes) -> str:
    return sha256(b)[:16]


def film_shard(tmdb_id: int) -> int:
    return tmdb_id % N_SHARDS


def term_shard(term: str) -> int:
    return zlib.crc32(term.encode("utf-8")) % N_TERM_SHARDS


def cut_overview(s: str, limit: int = X_MAX) -> tuple[str, bool]:
    """Cut to <= limit code points at the last space; hard cut if the head has no space (e.g. CJK).
    The result is always a prefix of s, so Story DNA spans that end inside it stay valid."""
    if len(s) <= limit:
        return s, False
    if s[limit].isspace():
        return s[:limit].rstrip(), True
    head = s[:limit]
    i = head.rfind(" ")
    return (head[:i].rstrip() if i > 0 else head), True
