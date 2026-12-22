"""CLI: python -m storyforensics.export {build,validate,promote,all,measure} (PYTHONPATH=src). Owner: 07.

    all --slice proof-s5000 --allow-test    S8 export -> S9 validate (+E9) -> S10 promote
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .build import build_identity, export, Inputs
from .jsonfmt import sha256
from .measure import measure
from .promote import promote
from .validate import validate

ROOT = Path(__file__).resolve().parents[3]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="storyforensics.export")
    ap.add_argument("cmd", choices=["build", "validate", "promote", "all", "measure"])
    ap.add_argument("--slice", default="proof-s5000")
    ap.add_argument("--root", type=Path, default=ROOT)
    ap.add_argument("--allow-test", action="store_true", help="promote a sample/dirty build as test-only")
    ap.add_argument("--no-e9", action="store_true", help="skip the determinism re-export")
    a = ap.parse_args(argv)
    root = a.root.resolve()
    bid = build_identity(Inputs(root, a.slice))["build_id"]
    staging = root / "data" / "staging" / bid
    if a.cmd in ("build", "all"):
        res = export(root, a.slice, staging)
        print(json.dumps({k: res[k] for k in ("build_id", "out", "files", "overview_cut", "created_utc")}))
    if a.cmd in ("validate", "all"):
        rep = validate(root, a.slice, staging, determinism=not a.no_e9)
        out = root / "data" / "runs" / bid / "validate.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps({"build_id": bid, "ok": rep.ok,
                                   "manifest_sha256": sha256((staging / "manifest.json").read_bytes()),
                                   "checks": rep.checks}, indent=1, ensure_ascii=False) + "\n")
        for c in rep.checks:
            print(("PASS " if c["ok"] else "FAIL ") + c["id"] + ("" if c["ok"] else f"  {c['detail']}"))
        print(f"validate: {'OK' if rep.ok else 'FAILED'} ({sum(c['ok'] for c in rep.checks)}/{len(rep.checks)})"
              f" -> {out}")
        if not rep.ok:
            return 1
    if a.cmd in ("promote", "all"):
        print("promoted:", promote(root, bid, allow_test=a.allow_test))
    if a.cmd == "measure":
        tree = root / "data" / "site" / bid
        print(json.dumps(measure(tree if tree.exists() else staging), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
