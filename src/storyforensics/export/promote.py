"""S10 promote: staging/<build_id>/ -> site/<build_id>/ after a passing S9 (backend.md 1.1). Owner: 07.

Refuses dirty or sample builds unless allow_test=True and the manifest says test_only + public false
(proof-slice exception for local and private test deploys; backend.md 1.3 conflict reported to 00).
"""
from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from .jsonfmt import sha256


def promote(root: Path, build_id: str, allow_test: bool = False) -> Path:
    staging = root / "data" / "staging" / build_id
    site = root / "data" / "site" / build_id
    rec = json.loads((root / "data" / "runs" / build_id / "validate.json").read_text())
    man = json.loads((staging / "manifest.json").read_text())
    if not rec["ok"]:
        raise SystemExit("refusing to promote: validation failed")
    if rec["manifest_sha256"] != sha256((staging / "manifest.json").read_bytes()):
        raise SystemExit("refusing to promote: staging changed since validation")
    if man.get("test_only") or build_id.endswith("-dirty"):
        if not allow_test:
            raise SystemExit("refusing to promote a test-only (sample or dirty) build without --allow-test")
        if man.get("public") is not False or man.get("test_only") is not True:
            raise SystemExit("test build must have public false and test_only true")
    site.parent.mkdir(parents=True, exist_ok=True)
    old = site.with_name(site.name + ".old")
    if old.exists():
        shutil.rmtree(old)
    if site.exists():
        os.replace(site, old)
    os.replace(staging, site)           # same filesystem: atomic rename
    if old.exists():
        shutil.rmtree(old)
    return site
