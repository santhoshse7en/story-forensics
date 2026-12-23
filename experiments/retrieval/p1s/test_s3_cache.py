"""Unit tests for the S3 cache functions in p1s_lib (append, load, crash repair, writer lock). Temp dirs only.

Usage: python test_s3_cache.py
"""
import os
import tempfile
from pathlib import Path

import numpy as np

from p1s_lib import _save_npy_atomic, cache_append, cache_load, cache_repair, cache_writer_lock


def vecs(n, seed):
    V = np.random.default_rng(seed).normal(size=(n, 1024)).astype(np.float32)
    return V / np.linalg.norm(V, axis=1, keepdims=True)


with tempfile.TemporaryDirectory() as t:
    D = Path(t)
    cache_append(D, [1, 2], ["a" * 32, "b" * 32], vecs(2, 0))
    cache_append(D, [3, 1], ["c" * 32, "d" * 32], vecs(2, 1))       # tmdb_id 1 again, new text: a second row
    have, V = cache_load(D)
    assert len(V) == 4 and have[(1, "a" * 32)] == 0 and have[(1, "d" * 32)] == 3
    assert cache_repair(D) is None
    # crash after the vec chunk was written, before ids/md5: repair drops the chunk
    good_i, good_m = np.load(D / "tmdb_ids.npy"), np.load(D / "text_md5.npy")
    _save_npy_atomic(D / "vec_00002.npy", vecs(3, 2))
    msg = cache_repair(D)
    assert msg and (D / "vec_00002.npy.orphan").exists() and not (D / "vec_00002.npy").exists()
    assert len(cache_load(D)[1]) == 4
    os.remove(D / "vec_00002.npy.orphan")
    # crash after vec + ids, before md5
    _save_npy_atomic(D / "vec_00002.npy", vecs(3, 2))
    _save_npy_atomic(D / "tmdb_ids.npy", np.concatenate([good_i, [7, 8, 9]]))
    assert cache_repair(D) and (np.load(D / "tmdb_ids.npy") == good_i).all()
    assert (np.load(D / "text_md5.npy") == good_m).all() and len(cache_load(D)[1]) == 4
    # a second writer is refused
    with cache_writer_lock(D):
        try:
            with cache_writer_lock(D): raise AssertionError("second writer got the lock")
        except SystemExit:
            pass
    with cache_writer_lock(D): pass                                  # released after the first one
print("test_s3_cache ok")
