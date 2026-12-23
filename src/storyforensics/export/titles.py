"""Title index (schema 2, ADR 0005 "title index" family): normalised title-prefix buckets. Owner: 07.

Normalisation `title_norm_v1` (08's JS reader must give the same strings; golden cases in
tests/unit/export/golden/title_norm_v1.json):
    1. lowercase (Unicode default lowercase; JS `toLowerCase()`), then final sigma U+03C2 -> U+03C3
    2. NFKD, then drop every code point of general category M* (combining marks)
    3. every code point that is not a letter or a number (L*, N*) becomes a space
    4. runs of spaces collapse to one space; trim
Keys of a film: norm(title), norm(original_title), and each form left after removing leading articles (ARTICLES)
one at a time, while an article is followed by a space and a non-empty rest. Empty keys are dropped.

Leaves (key ranges): all (key, film) entries are sorted by key in code-point order (= UTF-8 byte order), then by
film id, and cut into consecutive leaves of at most `cap_bytes` gzip bytes. A cut never falls between two equal
keys. Leaf k covers keys in [lo_k, lo_{k+1}); lo_0 = "". A leaf is columnar JSON {"id","t","ot","y"} with each
film once, sorted by id; `ot` null when equal to `t` or empty; `y` null when unknown. The keys are not stored: the
reader recomputes them from t and ot.

Lookup for a normalised query q: all keys starting with q are one contiguous run, so the leaves to read are k0 =
the last leaf with lo <= q, up to the last leaf whose lo starts with q (find_leaves). Comparisons are by code points.

Why not 2-character prefix buckets (ADR 0005 wording): at 50,000 films they gave 5,128 leaves, median 1 entry
(Measured, P2A-07), because titles in many scripts make many distinct 2-character prefixes.
"""
from __future__ import annotations

import unicodedata

from .jsonfmt import dumps, gz

NORM_VERSION = "title_norm_v1"
LEAF_RULE = "key-range-v1"  # greedy gzip-capped cut of the code-point-sorted key list
ARTICLES = ("the", "a", "an", "le", "la", "les", "l", "el", "los", "las", "der", "die", "das", "il", "lo", "gli",
            "un", "una", "une", "o", "os", "as")


def norm(s: str | None) -> str:
    if not s:
        return ""
    s = s.lower().replace("ς", "σ")
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.category(c).startswith("M"))
    s = "".join(c if unicodedata.category(c)[0] in "LN" else " " for c in s)
    return " ".join(s.split())


def keys_of(title: str | None, original_title: str | None) -> list[str]:
    """Index keys of a film: norm(title), norm(original_title), and every form left after removing leading
    articles one at a time ("the a team" -> "the a team", "a team", "team"). The query is not stripped: a reader
    looks up norm(query) as typed, so "the go" and "godf" both reach The Godfather."""
    out = set()
    for k in (norm(title), norm(original_title)):
        while k:
            out.add(k)
            head, _, rest = k.partition(" ")
            k = rest if rest and head in ARTICLES else ""
    return sorted(out)


def leaf_obj(films: list[dict]) -> dict:
    """films: [{"id","t","ot","y"}...] -> columnar object sorted by id, each film once."""
    films = sorted({f["id"]: f for f in films}.values(), key=lambda f: f["id"])
    return {"id": [f["id"] for f in films], "t": [f["t"] for f in films],
            "ot": [f["ot"] if f["ot"] and f["ot"] != f["t"] else None for f in films],
            "y": [f["y"] for f in films]}


def entries_of(films: list[dict]) -> list[tuple[str, int]]:
    """Sorted (key, film index) pairs; code-point order of the key, then film id."""
    e = [(k, i) for i, f in enumerate(films) for k in keys_of(f["t"], f["ot"])]
    e.sort(key=lambda ki: (ki[0], films[ki[1]]["id"]))
    return e


def build_leaves(films: list[dict], cap_bytes: int):
    """Greedy range cut. Returns (leaves [(lo, [film dicts])], oversize [lo]) where oversize lists leaves that
    exceed the cap because one key alone is bigger than the cap."""
    entries = entries_of(films)
    groups: list[tuple[str, list[int]]] = []          # runs of equal keys
    for k, i in entries:
        if groups and groups[-1][0] == k:
            groups[-1][1].append(i)
        else:
            groups.append((k, [i]))

    def size(gs) -> int:
        return len(gz(dumps(leaf_obj([films[i] for _, ii in gs for i in ii]))))

    leaves, oversize, a = [], [], 0
    while a < len(groups):
        # largest b with size(groups[a:b]) <= cap: gallop (double the step), then binary search; b >= a + 1
        good, step = a + 1, 1
        while good < len(groups) and size(groups[a:min(len(groups), good + step)]) <= cap_bytes:
            good = min(len(groups), good + step)
            step *= 2
        bad = min(len(groups), good + step) if good < len(groups) else good
        while bad - good > 1:
            mid = (good + bad) // 2
            if size(groups[a:mid]) <= cap_bytes:
                good = mid
            else:
                bad = mid
        b = good
        lo = "" if a == 0 else groups[a][0]
        members = [films[i] for _, ii in groups[a:b] for i in ii]
        if size(groups[a:b]) > cap_bytes:
            oversize.append(lo)
        leaves.append((lo, members))
        a = b
    return leaves, oversize


def find_leaves(q: str, los: list[str]) -> list[int]:
    """Indices of the leaves whose key range can hold a key starting with q (los sorted, los[0] == "")."""
    import bisect
    if not q or not los:
        return []
    k0 = bisect.bisect_right(los, q) - 1
    out = [k0]
    k = k0 + 1
    while k < len(los) and los[k].startswith(q):
        out.append(k)
        k += 1
    return out
