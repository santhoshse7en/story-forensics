#!/usr/bin/env python3
"""Upload stones: split one big push into several small ones. Owner: 10 devops-security.

Why (Measured, P2A): `git push` leaves out only objects reachable from the *parents* of the commits it sends
(edge commits). A blob that the remote already holds under another, unrelated commit is sent again. And through
this network's proxy an upload dies at ~58 s. So a push that adds more than ~60 MB of new blobs must be cut into
pushes that each add less.

A stone is a commit whose tree is its parent's tree with the next chunk of the target's new files written over it,
at their target paths. Same paths matter: push's object walk (pack.useSparse, on by default) treats a parent's
blob as already sent only where the new tree has it at the same path (Measured: with the chunks under a separate
`.upload/` directory the final commit re-sent the whole 4.39 MB test site).
Stones chain: parent -> stone 1 -> ... -> stone n. The caller then makes the real commit (tree = target, parent = stone n), which adds at most one more chunk. Pushing stone 1, 2, ...
to a temporary branch, and then the real commit, sends each chunk once. Stones are never deployed: they are pushed
only to `<branch>-upload`, which is not a Pages source, and are reachable afterwards only as ancestors.

Chunk size counts uncompressed blob bytes (`git cat-file` sizes). Data files are mostly gzip already, so this is
close to the pack size; for plain text it overstates the pack (safe side). A single blob larger than the chunk gets
a stone of its own.

    python3 infra/pages/stones.py --parent <commit|-> --tree <tree> --chunk-mb 60 [--label TEXT]
        prints the stone commit ids, oldest first (nothing if the target fits in one push)
    python3 infra/pages/stones.py --parent <commit|-> --tree <tree> --new-bytes
        prints the bytes of blobs in <tree> that are not in the parent's tree (what a push of the commit would add)

Stdlib only; runs git in the current repository. Exit 0 = ok, 2 = usage error.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile


def git(*args: str, inp: str | None = None, env: dict | None = None) -> str:
    r = subprocess.run(["git", *args], input=inp, capture_output=True, text=True, env=env)
    if r.returncode != 0:
        raise SystemExit(f"git {' '.join(args[:3])} failed: {r.stderr.strip()[-300:]}")
    return r.stdout


def blobs(treeish: str | None) -> list[tuple[str, str, int, str]]:
    """(mode, blob id, size, path) for every blob in the tree, in path order."""
    if not treeish:
        return []
    out = git("-c", "core.quotePath=false", "ls-tree", "-r", "-z",
              "--format=%(objectmode) %(objecttype) %(objectname) %(objectsize) %(path)", treeish)
    rows = []
    for rec in out.split("\0"):
        if not rec:
            continue
        mode, typ, oid, size, path = rec.split(" ", 4)
        if typ == "blob":
            rows.append((mode, oid, int(size), path))
    return rows


def new_blobs(parent: str | None, tree: str) -> list[tuple[str, str, int, str]]:
    have = {b[1] for b in blobs(parent)}
    seen: set[str] = set()
    out = []
    for b in blobs(tree):
        if b[1] not in have and b[1] not in seen:
            seen.add(b[1])
            out.append(b)
    return out


def chunks(items: list, limit: int) -> list[list]:
    groups, cur, size = [], [], 0
    for it in items:
        if cur and size + it[2] > limit:
            groups.append(cur)
            cur, size = [], 0
        cur.append(it)
        size += it[2]
    if cur:
        groups.append(cur)
    return groups


def make_stones(parent: str | None, tree: str, limit: int, label: str) -> list[str]:
    groups = chunks(new_blobs(parent, tree), limit)
    if len(groups) <= 1:
        return []
    stones, prev = [], parent
    fd, index = tempfile.mkstemp(prefix="sf-stone-index-")
    os.close(fd)
    env = {**os.environ, "GIT_INDEX_FILE": index}
    try:
        if parent:
            git("read-tree", f"{parent}^{{tree}}", env=env)
        else:
            git("read-tree", "--empty", env=env)
        n = len(groups) - 1  # the last chunk travels with the caller's real commit
        for k, group in enumerate(groups[:-1], 1):
            info = "".join(f"{mode} {oid}\t{path}\n" for mode, oid, _, path in group)
            git("update-index", "--add", "--index-info", inp=info, env=env)
            t = git("write-tree", env=env).strip()
            msg = (f"Upload stone {k}/{n} for {label}: {sum(g[2] for g in group)} bytes\n\n"
                   "Not a release: a mix of two site trees. Push only to <branch>-upload (infra/pages/stones.py).\n")
            args = ["commit-tree", t] + (["-p", prev] if prev else [])
            prev = git(*args, inp=msg).strip()
            stones.append(prev)
    finally:
        os.unlink(index)
    return stones


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--parent", required=True, help="commit the remote already has, or - for none")
    ap.add_argument("--tree", required=True, help="target tree (or commit)")
    ap.add_argument("--chunk-mb", type=float, default=60.0, help="max new blob MB (10^6 bytes) per push")
    ap.add_argument("--label", default="release")
    ap.add_argument("--new-bytes", action="store_true", help="print new blob bytes vs the parent tree and exit")
    a = ap.parse_args(argv)
    parent = None if a.parent in ("-", "") else a.parent
    tree = git("rev-parse", "--verify", f"{a.tree}^{{tree}}").strip()
    if a.new_bytes:
        print(sum(b[2] for b in new_blobs(parent, tree)))
        return 0
    if a.chunk_mb <= 0:
        return 0
    for s in make_stones(parent, tree, int(a.chunk_mb * 1_000_000), a.label):
        print(s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
