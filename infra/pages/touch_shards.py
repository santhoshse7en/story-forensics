#!/usr/bin/env python3
"""Copy a site and re-encode some data shards, keeping it valid. Owner: 10 devops-security. Tests and measurements only.

Simulates a release in which some shards changed, without a new export: each chosen `.gz` shard is decompressed
and gzip-compressed again at another level (same content, different bytes), renamed to its new content hash, and
every reference is fixed (kind index files, which are renamed in turn; manifest kinds; audit list and totals;
manifest audit sha256). The copy passes check_site.py like the input. Used by test_publish_branch.sh and for the
push-size measurements in deployment.md 8.1.

    python3 infra/pages/touch_shards.py <site_in> <site_out> (--count N | --fraction F) [--seed S]

Prints JSON: files changed, their new bytes. Stdlib only.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import re
import shutil
import sys
from pathlib import Path

SHARD = re.compile(r"^(?P<stem>\d+)\.(?P<h>[0-9a-f]{16})\.(?P<suffix>json\.gz|bin\.gz)$")
INDEX = re.compile(r"^index\.(?P<h>[0-9a-f]{16})\.json$")


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("site_in", type=Path)
    ap.add_argument("site_out", type=Path)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--count", type=int)
    g.add_argument("--fraction", type=float)
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args(argv)
    if a.site_out.exists():
        print(f"refusing to overwrite {a.site_out}", file=sys.stderr)
        return 2
    shutil.copytree(a.site_in, a.site_out, symlinks=True)
    data = a.site_out / "data"
    man_p = data / "manifest.json"
    man = json.loads(man_p.read_text())
    audit_p = data / man["audit"]["file"]
    shards = sorted(p for p in data.glob("v*/*/*") if SHARD.match(p.name))
    n = a.count if a.count is not None else max(1, round(len(shards) * a.fraction))
    chosen = sorted(random.Random(a.seed).sample(shards, min(n, len(shards))))
    renames: dict[str, str] = {}  # old h16 -> new h16
    changed = []
    for p in chosen:
        m = SHARD.match(p.name)
        old = p.read_bytes()
        raw = gzip.decompress(old)
        new = gzip.compress(raw, compresslevel=1 if old[8:9] != b"\x04" else 6, mtime=1)
        if new == old:
            new = gzip.compress(raw, compresslevel=3, mtime=2)
        h = sha(new)[:16]
        q = p.with_name(f"{m['stem']}.{h}.{m['suffix']}")
        p.unlink()
        q.write_bytes(new)
        renames[m["h"]] = h
        changed.append({"path": q.relative_to(data).as_posix(), "bytes": len(new), "was": len(old)})
    # Kind indexes reference shard hashes; rewrite them, then rename each changed index (its own hash changes).
    for idx in sorted(data.glob("v*/*/index.*.json")):
        text = idx.read_text()
        new_text = text
        for o, nh in renames.items():
            new_text = new_text.replace(o, nh)
        if new_text != text:
            b = new_text.encode()
            h = sha(b)[:16]
            idx.unlink()
            idx.with_name(f"index.{h}.json").write_bytes(b)
            renames[INDEX.match(idx.name)["h"]] = h
    for kind in man.get("kinds", {}).values():
        for key, val in list(kind.items()):
            if isinstance(val, str):
                for o, nh in renames.items():
                    val = val.replace(o, nh)
                kind[key] = val
    audit = json.loads(audit_p.read_text())
    listing = []
    for p in sorted(data.rglob("*")):
        rel = p.relative_to(data).as_posix()
        if p.is_file() and p != man_p and p != audit_p:
            b = p.read_bytes()
            listing.append({"path": rel, "bytes": len(b), "sha256": sha(b)})
    old_keys = {e["path"]: e for e in audit["files"]}
    if len(listing) != len(old_keys):
        print("file count changed while re-encoding", file=sys.stderr)
        return 1
    audit["files"] = listing
    audit["totals"] = {**audit.get("totals", {}), "files": len(listing), "bytes": sum(e["bytes"] for e in listing)}
    ab = json.dumps(audit, separators=(",", ":")).encode()
    audit_p.write_bytes(ab)
    man["audit"]["sha256"] = sha(ab)
    if isinstance(man.get("totals"), dict) and "bytes" in man["totals"]:
        man["totals"]["bytes"] += sum(c["bytes"] - c["was"] for c in changed)
    man_p.write_text(json.dumps(man, separators=(",", ":")))
    print(json.dumps({"changed": len(changed), "of_shards": len(shards), "new_bytes": sum(c["bytes"] for c in changed)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
