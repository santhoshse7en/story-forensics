"""Binary shard formats (backend.md section 2.3). Owner: 07.

All integers little-endian. Every .bin starts with a 16-byte header:
    magic b"SFD1" | u8 kind | u8 format_version | u16 flags | u32 record count | u32 shard number
Varints are unsigned LEB128.

kind 1 neighbours: header, directory of `count` x (u32 tmdb_id, u32 byte_offset), sorted by id. byte_offset is
    absolute from the start of the uncompressed file. At each offset: u8 n, then n x (u32 tmdb_id, u8 score[, u8 src]).
    Flag bit 0 = src byte present.
kind 2 bm25 term shard: header (count = terms in shard), then per term, sorted by UTF-8 bytes:
    term UTF-8, 0x00, varint df, then df x (varint doc_gap, u8 tf). The first gap is the doc id itself; each next
    gap is doc - previous doc. Doc ids ascend. tf capped at 255.
kind 3 bm25 docs: header (count = N, shard 0), then N x (u32 tmdb_id, u16 doc_length) in doc order.
    (bm25 format 1 only; schema 1 builds.)
kind 2 bm25 term shard, format_version 2 (schema 2 from P2B; no docs file): header (count = terms in shard), then per
    term, sorted by UTF-8 bytes: term UTF-8, 0x00, varint df, then three columns of df values each:
    df x varint tmdb_id gap (first = the tmdb_id itself, then id - previous id; ids ascend),
    df x u8 tf (capped at 255), df x varint doc_length (the document's length in tokens, exact).
    A posting is (tmdb_id, tf, dl); BM25 needs nothing else but N and avgdl from the kind index.
"""
from __future__ import annotations

import struct

MAGIC = b"SFD1"
HEADER = struct.Struct("<4sBBHII")
KIND_NEIGHBOURS, KIND_BM25_SHARD, KIND_BM25_DOCS = 1, 2, 3
FLAG_SRC = 1


def header(kind: int, fmt: int, flags: int, count: int, shard: int) -> bytes:
    return HEADER.pack(MAGIC, kind, fmt, flags, count, shard)


def read_header(buf: bytes) -> dict:
    magic, kind, fmt, flags, count, shard = HEADER.unpack_from(buf, 0)
    if magic != MAGIC:
        raise ValueError(f"bad magic {magic!r}")
    return {"kind": kind, "format_version": fmt, "flags": flags, "count": count, "shard": shard}


def varint(n: int) -> bytes:
    if n < 0:
        raise ValueError("varint must be >= 0")
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def read_varint(buf: bytes, pos: int) -> tuple[int, int]:
    n = shift = 0
    while True:
        b = buf[pos]
        pos += 1
        n |= (b & 0x7F) << shift
        if not b & 0x80:
            return n, pos
        shift += 7


# ---- writers -----------------------------------------------------------------------------------------------

def write_neighbours(shard: int, lists: list[tuple[int, list[tuple[int, int, int]]]], with_src: bool = True) -> bytes:
    """lists: [(tmdb_id, [(neighbour_id, score_u8, src), ...]), ...] sorted by tmdb_id."""
    count = len(lists)
    rec = 6 if with_src else 5
    offset = HEADER.size + 8 * count
    directory, body = bytearray(), bytearray()
    for tid, nbs in lists:
        if len(nbs) > 255:
            raise ValueError("more than 255 neighbours")
        directory += struct.pack("<II", tid, offset + len(body))
        body.append(len(nbs))
        for nid, score, src in nbs:
            body += struct.pack("<IBB", nid, score, src) if with_src else struct.pack("<IB", nid, score)
    assert len(body) == sum(1 + rec * len(n) for _, n in lists)
    return header(KIND_NEIGHBOURS, 1, FLAG_SRC if with_src else 0, count, shard) + bytes(directory) + bytes(body)


def write_bm25_shard(shard: int, terms: list[tuple[str, list[int], list[int]]]) -> bytes:
    """terms: [(term, docs ascending, tfs), ...] sorted by UTF-8 bytes."""
    out = bytearray(header(KIND_BM25_SHARD, 1, 0, len(terms), shard))
    for term, docs, tfs in terms:
        tb = term.encode("utf-8")
        if b"\x00" in tb:
            raise ValueError("NUL in term")
        out += tb + b"\x00" + varint(len(docs))
        prev = 0
        for i, (d, tf) in enumerate(zip(docs, tfs)):
            out += varint(d - prev if i else d)
            out.append(min(int(tf), 255))
            prev = d
    return bytes(out)


def write_bm25_shard_v2(shard: int, terms: list[tuple[str, list[int], list[int], list[int]]]) -> bytes:
    """terms: [(term, tmdb_ids ascending, tfs, doc_lengths), ...] sorted by UTF-8 bytes. Format 2 (P2B)."""
    out = bytearray(header(KIND_BM25_SHARD, 2, 0, len(terms), shard))
    for term, ids, tfs, dls in terms:
        tb = term.encode("utf-8")
        if b"\x00" in tb:
            raise ValueError("NUL in term")
        if not (len(ids) == len(tfs) == len(dls)) or not ids:
            raise ValueError(f"bad postings for {term!r}")
        out += tb + b"\x00" + varint(len(ids))
        prev = None
        for i in ids:
            if prev is not None and i <= prev:
                raise ValueError(f"tmdb ids of {term!r} not strictly ascending")
            out += varint(i if prev is None else i - prev)
            prev = i
        out += bytes(min(int(tf), 255) for tf in tfs)
        for dl in dls:
            out += varint(int(dl))
    return bytes(out)


def write_bm25_docs(docs: list[tuple[int, int]]) -> bytes:
    out = bytearray(header(KIND_BM25_DOCS, 1, 0, len(docs), 0))
    for tid, dl in docs:
        out += struct.pack("<IH", tid, dl)
    return bytes(out)


# ---- reference readers (the contract 08's JS readers must match) -------------------------------------------

def read_neighbours(buf: bytes) -> dict[int, list[tuple[int, int, int | None]]]:
    h = read_header(buf)
    assert h["kind"] == KIND_NEIGHBOURS
    with_src = bool(h["flags"] & FLAG_SRC)
    out = {}
    for i in range(h["count"]):
        tid, off = struct.unpack_from("<II", buf, HEADER.size + 8 * i)
        out[tid] = _read_list(buf, off, with_src)
    return out


def lookup_neighbours(buf: bytes, tmdb_id: int):
    """Binary search in the directory, as the browser does. Returns None if the film is not in the shard."""
    h = read_header(buf)
    lo, hi = 0, h["count"] - 1
    while lo <= hi:
        mid = (lo + hi) // 2
        tid, off = struct.unpack_from("<II", buf, HEADER.size + 8 * mid)
        if tid == tmdb_id:
            return _read_list(buf, off, bool(h["flags"] & FLAG_SRC))
        lo, hi = (mid + 1, hi) if tid < tmdb_id else (lo, mid - 1)
    return None


def _read_list(buf: bytes, off: int, with_src: bool):
    n = buf[off]
    pos, res = off + 1, []
    for _ in range(n):
        if with_src:
            nid, score, src = struct.unpack_from("<IBB", buf, pos)
            pos += 6
        else:
            (nid, score), src = struct.unpack_from("<IB", buf, pos), None
            pos += 5
        res.append((nid, score, src))
    return res


def read_bm25_shard(buf: bytes) -> dict[str, tuple]:
    """Format 1: {term: (df, doc ids, tfs)}. Format 2: {term: (df, tmdb ids, tfs, doc lengths)}."""
    h = read_header(buf)
    assert h["kind"] == KIND_BM25_SHARD
    if h["format_version"] == 2:
        return _read_bm25_shard_v2(buf, h)
    if h["format_version"] != 1:
        raise ValueError(f"unknown bm25 shard format {h['format_version']}")
    pos, out = HEADER.size, {}
    for _ in range(h["count"]):
        end = buf.index(b"\x00", pos)
        term = buf[pos:end].decode("utf-8")
        df, pos = read_varint(buf, end + 1)
        docs, tfs, prev = [], [], 0
        for i in range(df):
            gap, pos = read_varint(buf, pos)
            prev = gap if i == 0 else prev + gap
            docs.append(prev)
            tfs.append(buf[pos])
            pos += 1
        out[term] = (df, docs, tfs)
    if pos != len(buf):
        raise ValueError("trailing bytes in bm25 shard")
    return out


def _read_bm25_shard_v2(buf: bytes, h: dict) -> dict[str, tuple[int, list[int], list[int], list[int]]]:
    pos, out = HEADER.size, {}
    for _ in range(h["count"]):
        end = buf.index(b"\x00", pos)
        term = buf[pos:end].decode("utf-8")
        df, pos = read_varint(buf, end + 1)
        ids, prev = [], 0
        for i in range(df):
            gap, pos = read_varint(buf, pos)
            prev = gap if i == 0 else prev + gap
            ids.append(prev)
        tfs = list(buf[pos:pos + df])
        pos += df
        dls = []
        for _ in range(df):
            dl, pos = read_varint(buf, pos)
            dls.append(dl)
        out[term] = (df, ids, tfs, dls)
    if pos != len(buf):
        raise ValueError("trailing bytes in bm25 shard")
    return out


def read_bm25_docs(buf: bytes) -> list[tuple[int, int]]:
    h = read_header(buf)
    assert h["kind"] == KIND_BM25_DOCS
    return [struct.unpack_from("<IH", buf, HEADER.size + 6 * i) for i in range(h["count"])]
