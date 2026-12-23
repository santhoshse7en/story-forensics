#!/usr/bin/env python3
"""Synthetic GitHub Pages site with the shape of a real build and none of its content. Owner: 10 devops-security.

Purpose: time GitHub Pages deploys (owner decision 3, P2A) in a separate public test repo without publishing any
TMDB-derived data (owner decision 1). deployment.md section 12.10.

What is copied from the real build: only its *shape*: for every file in the audit list, the kind directory, the
shard stem (e.g. "042"), the suffix and the stored byte size. Nothing else is read from shard contents.
What is generated (seeded RNG, deterministic): film ids >= 1,000,000,000 (outside TMDB's id range today), titles
and overviews made of invented syllables, genres "Genre n", random binary payloads for .bin/.bin.gz, fresh content
hashes and names, a new manifest (synthetic: true, public: false) and audit file. No poster paths ("p"), no names,
no TMDB text, no attribution line.

Scaling: --kind NAME=FILES:BYTES replaces a kind's file count and total stored bytes (sizes resampled from the real
size distribution of that kind, or equal sizes for a kind the real build lacks, e.g. the ADR 0005 title index).
--single KIND/STEM=BYTES sets the stored size of one non-shard file (e.g. bm25/docs, cards/cards), whose size does
not scale with the shard count. The schema version and the v<N>/ path prefix are taken from the real build
(schema 1 -> v1/, schema 2 -> v2/ with the titles family as columnar {id, t, ot, y} leaves).
--web DIR assembles the generated data with DIR (08's web/) through assemble.sh --noindex instead of writing the
minimal synthetic shell page; the shell is our own code, not TMDB data.

    python3 infra/pages/synth_site.py data/site/<build_id> /path/_site --check config/site.toml
    python3 infra/pages/synth_site.py data/site/<build_id> /path/_site \
        --kind films=2048:178000000 --kind neighbours=512:72000000 --kind bm25=4096:80000000 \
        --kind titles=1000:30000000 --single cards/cards=4200000 --check config/site.toml --web web

The output passes check_site.py --mode test (noindex page, robots Disallow, public false, allow-listed keys).
Stdlib only. Exit 0 = written (and checked, if --check), 1 = check failed, 2 = usage error.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import random
import re
import sys
import shutil
import subprocess
import tempfile
import tomllib
from pathlib import Path

HERE = Path(__file__).resolve().parent
NAME = re.compile(r"^(?P<stem>.+?)\.(?P<h>[0-9a-f]{16})\.(?P<suffix>json\.gz|bin\.gz|json|bin)$")
ID_BASE = 1_000_000_000
SYL = ["ka", "lo", "mi", "ren", "su", "ta", "vo", "ze", "bri", "dal", "fen", "gor", "hal", "jun", "kel", "mor",
       "nai", "pel", "quo", "ras", "sel", "tor", "ul", "ver", "wyn", "xa", "yor", "zul", "an", "es", "ir", "on"]
SHELL_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="robots" content="noindex, nofollow">
<meta name="referrer" content="no-referrer">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; connect-src 'self'; \
style-src 'self'; img-src 'self'; base-uri 'none'; form-action 'none'; object-src 'none'">
<title>Synthetic deploy test</title></head>
<body><p>Synthetic deploy-timing test site. Generated data only; no TMDB or other third-party data.</p>
<p>Build: {build_id}</p></body></html>
"""


def sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class Gen:
    def __init__(self, seed: int):
        self.r = random.Random(seed)

    def word(self) -> str:
        return "".join(self.r.choice(SYL) for _ in range(self.r.randint(1, 3)))

    def title(self) -> str:
        # "Synth" marker: short syllable titles alone can equal a real title by chance (P2A-10: "Ka Ka", "Ze Ren").
        return "Synth " + " ".join(self.word().capitalize() for _ in range(self.r.randint(2, 4)))

    def text(self, max_chars: int) -> str:
        words, n = [], 0
        target = self.r.randint(max_chars // 4, max_chars)
        while n < target:
            w = self.word()
            words.append(w)
            n += len(w) + 1
        s = " ".join(words)[: max_chars - 1].rstrip()
        return s[:1].upper() + s[1:] + "."

    def film(self, fid: int, max_chars: int) -> dict:
        r = self.r
        rec = {"id": fid, "t": self.title(), "y": r.randint(1900, 2026), "l": r.choice(["xa", "xb", "xc", "xd"]),
               "g": sorted(r.sample(range(1, 20), r.randint(0, 3))), "rt": r.randint(41, 200),
               "x": self.text(max_chars), "m": f"{r.getrandbits(32):08x}", "tr": "synthetic"}
        if r.random() < 0.3:
            rec["ot"] = self.title()
        return rec

    def bytes_(self, n: int) -> bytes:
        return self.r.randbytes(n)


def fit_json_gz(target: int, make) -> bytes:
    """gzip(json(make(n))) with stored size close to target; n is calibrated in a few rounds."""
    n, best = max(1, target // 150), None
    for _ in range(6):
        blob = gzip.compress(json.dumps(make(n), separators=(",", ":")).encode(), mtime=0)
        if best is None or abs(len(blob) - target) < abs(len(best) - target):
            best = blob
        if abs(len(blob) - target) <= max(64, target * 0.02):
            break
        n = max(1, round(n * target / len(blob)))
    return best


def fit_json(target: int, make) -> bytes:
    """json(make(n)) (uncompressed) with size closest to target, n = 1, 2, ..."""
    best, n = None, 1
    while True:
        blob = json.dumps(make(n), separators=(",", ":")).encode()
        if best is None or abs(len(blob) - target) < abs(len(best) - target):
            best = blob
        if len(blob) >= target or n > 100_000:
            return best
        n += 1


def fit_bin(target: int, gz: bool, g: Gen) -> bytes:
    if not gz:
        return g.bytes_(target)
    n = max(0, target - 23)  # gzip header+trailer+stored-block overhead for incompressible data
    for _ in range(3):
        blob = gzip.compress(g.bytes_(n), mtime=0)
        if len(blob) == target or n == 0:
            break
        n = max(0, n + target - len(blob))
    return blob


def plan(audit: dict, overrides: dict[str, tuple[int, int]],
         singles_set: dict[str, int] | None = None) -> dict[str, list[tuple[str, str, int]]]:
    """kind -> [(stem, suffix, stored_bytes)] for shards and singletons (index/lookup files kept separately)."""
    singles_set = singles_set or {}
    kinds: dict[str, list[tuple[str, str, int]]] = {}
    for e in audit["files"]:
        parts = e["path"].split("/")
        if len(parts) != 3 or parts[1] == "builds":
            continue
        m = NAME.match(parts[2])
        if not m:
            raise SystemExit(f"unexpected file name in audit list: {e['path']}")
        kinds.setdefault(parts[1], []).append((m["stem"], m["suffix"], int(e["bytes"])))
    for kind, (n_files, n_bytes) in overrides.items():
        old = kinds.get(kind, [])
        singles = [(st, sf, singles_set.get(f"{kind}/{st}", b)) for st, sf, b in old if not st.isdigit()]
        shards = sorted((f for f in old if f[0].isdigit()), key=lambda f: f[2])
        suffix = shards[0][1] if shards else "json.gz"
        budget = max(0, n_bytes - sum(f[2] for f in singles))
        if shards:
            sizes = [shards[min(len(shards) - 1, int(i * len(shards) / n_files))][2] for i in range(n_files)]
        else:
            sizes = [1] * n_files
        scale = budget / max(1, sum(sizes))
        width = max(3, len(str(n_files - 1)))
        new = [(f"{i:0{width}d}", suffix, max(40, round(s * scale))) for i, s in enumerate(sizes)]
        if kind not in kinds or not any(f[0] == "index" for f in singles):
            singles.append(("index", "json", 0))
        kinds[kind] = singles + new
    for key, size in singles_set.items():
        kind, stem = key.split("/", 1)
        files = kinds.get(kind, [])
        if not any(f[0] == stem for f in files):
            raise SystemExit(f"--single {key}: no such non-shard file in the real build")
        kinds[kind] = [(st, sf, size if st == stem else b) for st, sf, b in files]
    return kinds


def build(real: Path, out: Path, overrides: dict, seed: int, max_chars: int,
          singles_set: dict[str, int] | None = None) -> dict:
    man_real = json.loads((real / "manifest.json").read_text())
    audit_real = json.loads((real / man_real["audit"]["file"]).read_text())
    ver = man_real["audit"]["file"].split("/", 1)[0]  # "v1" or "v2": path prefix of every data file
    if not re.fullmatch(r"v\d+", ver):
        raise SystemExit(f"unexpected audit path in real manifest: {man_real['audit']['file']}")
    schema = int(man_real.get("schema_version", 1))
    kinds = plan(audit_real, overrides, singles_set)
    g = Gen(seed)
    n_shard_films = 0
    files: dict[str, bytes] = {}
    index_of: dict[str, str] = {}
    for kind in sorted(kinds):
        shards = [f for f in kinds[kind] if f[0].isdigit()]
        singles = [f for f in kinds[kind] if not f[0].isdigit()]
        hashes: list[str] = []
        width = len(shards[0][0]) if shards else 3
        for i, (stem, suffix, size) in enumerate(shards):
            if suffix == "json.gz" and kind == "films":
                def make(n, i=i):
                    return [g.film(ID_BASE + (i + k * len(shards)), max_chars) for k in range(n)]
                blob = fit_json_gz(size, make)
                n_shard_films += len(json.loads(gzip.decompress(blob)))
            elif suffix == "json.gz" and kind == "titles":
                blob = fit_json_gz(size, lambda n: {"id": [ID_BASE + g.r.getrandbits(24) for _ in range(n)],
                                                    "t": [g.title() for _ in range(n)],
                                                    "ot": [g.title() if g.r.random() < 0.3 else None for _ in range(n)],
                                                    "y": [g.r.randint(1900, 2026) for _ in range(n)]})
            elif suffix == "json.gz":
                blob = fit_json_gz(size, lambda n: [{"id": ID_BASE + g.r.getrandbits(24), "t": g.title(),
                                                     "y": g.r.randint(1900, 2026)} for _ in range(n)])
            elif suffix == "json":
                blob = json.dumps({"kind": kind, "synthetic": True, "pad": g.text(max(1, size - 40))}).encode()
            else:
                blob = fit_bin(size, suffix.endswith(".gz"), g)
            h = sha(blob)[:16]
            hashes.append(h)
            files[f"{ver}/{kind}/{stem}.{h}.{suffix}"] = blob
        extra: dict[str, str] = {}
        for stem, suffix, size in singles:
            if stem == "index":
                continue
            if kind == "cards":
                blob = fit_json_gz(size, lambda n: {"id": [ID_BASE + j for j in range(n)],
                                                    "t": [g.title() for _ in range(n)],
                                                    "y": [g.r.randint(1900, 2026) for _ in range(n)],
                                                    "l": [g.r.choice(["xa", "xb"]) for _ in range(n)]})
            elif kind == "lookup":
                blob = fit_json(size, lambda n: {"kind": stem, "synthetic": True,
                                                 "items": {str(j): f"Genre {j}" for j in range(1, n + 1)}})
            elif suffix == "json.gz":
                blob = fit_json_gz(size, lambda n: [g.r.getrandbits(16) for _ in range(n)])
            else:
                blob = fit_bin(size, suffix.endswith(".gz"), g)
            name = f"{ver}/{kind}/{stem}.{sha(blob)[:16]}.{suffix}"
            files[name] = blob
            extra[stem] = name
        if any(f[0] == "index" for f in singles):
            idx = {"kind": kind, "format_version": 1, "synthetic": True, "shards": len(shards),
                   "key": f"synthetic id mod {len(shards)}",
                   "pattern": f"{ver}/{kind}/{{{'s' * width}}}.{{h16}}.{shards[0][1] if shards else 'json.gz'}",
                   **extra, "hashes": hashes}
            blob = json.dumps(idx, separators=(",", ":")).encode()
            name = f"{ver}/{kind}/index.{sha(blob)[:16]}.json"
            files[name] = blob
            index_of[kind] = name
        elif extra:
            index_of[kind] = next(iter(extra.values()))

    stored = sum(len(b) for b in files.values())
    bid = f"2026-12-15-synth{seed:04d}-s{max(1, n_shard_films)}"
    listing = [{"path": n, "bytes": len(b), "sha256": sha(b)} for n, b in sorted(files.items())]
    audit = json.dumps({"build_id": bid, "synthetic": True, "files": listing,
                        "totals": {"files": len(listing), "bytes": stored}}, separators=(",", ":")).encode()
    audit_name = f"{ver}/builds/{bid}.json"
    files[audit_name] = audit
    fields = ["id", "t", "ot", "y", "l", "g", "rt", "x", "m", "tr"]
    man = {"schema_version": schema, "build_id": bid, "synthetic": True, "public": False, "test_only": True,
           "test_only_reasons": ["synthetic deploy-timing site; generated data only (infra/pages/synth_site.py)"],
           "shape_from": {"build_id": man_real.get("build_id"), "overrides": {k: list(v) for k, v in overrides.items()},
                          "singles": dict(singles_set or {})},
           "licence_review": {"doc": "docs/architecture/licensing.md", "accepted_by_owner": None},
           "fields_published": fields,
           "kinds": {k: ({"index": v} if "/index." in v else {"file": v}) for k, v in sorted(index_of.items())},
           "audit": {"file": audit_name, "sha256": sha(audit)}}

    out.mkdir(parents=True)
    for name, blob in files.items():
        p = out / "data" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(blob)
    (out / "data" / "manifest.json").write_text(json.dumps(man, indent=1))
    (out / "index.html").write_text(SHELL_HTML.format(build_id=bid))
    (out / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    (out / ".nojekyll").write_bytes(b"")
    per_kind = {}
    for name, blob in files.items():
        k = name.split("/")[1]
        c = per_kind.setdefault(k, [0, 0])
        c[0] += 1
        c[1] += len(blob)
    return {"build_id": bid, "schema_version": schema, "films_in_shards": n_shard_films, "data_files": len(files),
            "data_bytes": sum(len(b) for b in files.values()), "per_kind": per_kind,
            "real_per_kind": {k: [len(v), sum(f[2] for f in v)] for k, v in plan(audit_real, {}).items()}}


def build_with_web(real: Path, out: Path, web: Path, overrides: dict, seed: int, max_chars: int,
                   singles_set: dict[str, int] | None = None) -> dict:
    """Generate the data into a private temp dir next to out, then assemble.sh <web> <data> <out> --noindex."""
    tmp = Path(tempfile.mkdtemp(prefix=".synth-", dir=out.parent))
    try:
        summary = build(real, tmp / "gen", overrides, seed, max_chars, singles_set)
        r = subprocess.run(["bash", str(HERE / "assemble.sh"), str(web), str(tmp / "gen" / "data"), str(out),
                            "--noindex"], capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(f"assemble.sh failed: {r.stderr.strip()[-500:]}")
        summary["web"] = {"dir": str(web), "assemble": r.stdout.strip()}
        return summary
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def parse_kind(s: str) -> tuple[str, tuple[int, int]]:
    m = re.fullmatch(r"([a-z0-9_]+)=(\d+):(\d+)", s)
    if not m or int(m[2]) < 1:
        raise argparse.ArgumentTypeError(f"--kind wants NAME=FILES:BYTES, got {s!r}")
    return m[1], (int(m[2]), int(m[3]))


def parse_single(s: str) -> tuple[str, int]:
    m = re.fullmatch(r"([a-z0-9_]+/[a-z0-9_]+)=(\d+)", s)
    if not m or int(m[2]) < 1:
        raise argparse.ArgumentTypeError(f"--single wants KIND/STEM=BYTES, got {s!r}")
    return m[1], int(m[2])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("real_build", type=Path, help="data/site/<build_id> (only its shape is read)")
    ap.add_argument("out", type=Path, help="output _site dir (must not exist)")
    ap.add_argument("--kind", type=parse_kind, action="append", default=[], metavar="NAME=FILES:BYTES")
    ap.add_argument("--single", type=parse_single, action="append", default=[], metavar="KIND/STEM=BYTES")
    ap.add_argument("--web", type=Path, metavar="WEB_DIR", help="assemble with this web/ dir (assemble.sh --noindex)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--check", type=Path, metavar="CONFIG", help="run check_site.py --mode test on the output")
    a = ap.parse_args(argv)
    if not (a.real_build / "manifest.json").is_file():
        print(f"no manifest.json in {a.real_build}", file=sys.stderr)
        return 2
    if a.out.exists():
        print(f"refusing to overwrite {a.out}", file=sys.stderr)
        return 2
    max_chars = 600
    cfg = None
    if a.check:
        cfg = tomllib.loads(a.check.read_text())
        max_chars = cfg["deploy"]["max_overview_chars"]
    if a.web is not None and not (a.web / "index.html").is_file():
        print(f"no index.html in {a.web}", file=sys.stderr)
        return 2
    a.out.parent.mkdir(parents=True, exist_ok=True)
    if a.web is not None:
        summary = build_with_web(a.real_build, a.out, a.web, dict(a.kind), a.seed, max_chars, dict(a.single))
    else:
        summary = build(a.real_build, a.out, dict(a.kind), a.seed, max_chars, dict(a.single))
    rc = 0
    if cfg is not None:
        sys.path.insert(0, str(HERE))
        import check_site  # noqa: PLC0415
        errors, stats = check_site.check(a.out, cfg, "test")
        summary["check"] = {"ok": not errors, "errors": errors[:20], "files": stats["files"],
                            "bytes": stats["bytes"]}
        rc = 0 if not errors else 1
    print(json.dumps(summary, indent=1))
    return rc


if __name__ == "__main__":
    sys.exit(main())
