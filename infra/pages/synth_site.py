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

--faithful (schema 2 only; finding F6 of P2A-09): the data follows the reader's formats, so the film page, title
search and synopsis search work on the synthetic site. Film ids land in their `id mod N` shard (id base is a multiple
of the films and neighbours moduli); about a quarter of the films are pool films (`tr` "dense") with k = 50
neighbour lists in the real binary format; the BM25 index (docs + term shards) is built from the synthetic overviews
with the real tokenizer v1; the title index is built with 07's key-range-v1 leaves; every kind has its
`format_version`. Uses 07's writers read-only (src/storyforensics/export: binfmt, titles, jsonfmt, reader).
Kinds and formats follow the real build (backend.md 2.8 or 2.9): a P2A build gives cards + bm25 format 1 with a docs
file; a P2B build gives labels (every film, columnar id,t,y,l,p,tr with p null) + poollabels (pool films, id,t,y,l)
+ bm25 format 2 (tmdb_id gap, tf, dl per posting; no docs file) and no cards.
Counts are exact (P2A count-fidelity fix): films and pool films = the real manifest counts, scaled by the films
shard ratio when --kind films=... is given; --films N / --pool N set them directly. The films family keeps its
per-shard record counts and scales overview length so stored bytes approach the plan's per-shard bytes;
neighbours, BM25, titles, labels, poollabels and cards sizes follow from the generated content, and --kind for those
kinds sets the shard count only (bytes are ignored; titles leaves follow the cap). Compare with per_kind.
Full E1 shape (P2B): --kind films=2048:<bytes> --kind neighbours=512:0 --kind bm25=4096:0 --kind labels=2048:0
--kind poollabels=512:0 [--films 1222899 --pool 280123].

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
    # Real kind indexes are read for their format_version only (metadata, no film content).
    fmt_real = {k: v.get("format_version") for k, v in (man_real.get("kinds") or {}).items()}
    g = Gen(seed)
    n_shard_films = 0
    files: dict[str, bytes] = {}
    index_of: dict[str, str] = {}
    for kind in sorted(kinds):
        shards = [f for f in kinds[kind] if f[0].isdigit()]
        singles = [f for f in kinds[kind] if not f[0].isdigit()]
        # Hash list position = shard number from the stem (real builds leave empty shards as null).
        hashes: list[str | None] = [None] * (max((int(f[0]) for f in shards), default=-1) + 1)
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
            elif suffix == "json.gz" and kind in ("labels", "poollabels"):
                # Columnar, exact allow-list keys (backend.md 2.9); ids ascending in their shard; p always null.
                def make(n, i=i, kind=kind):
                    obj = {"id": [ID_BASE + i + k * len(shards) for k in range(n)],
                           "t": [g.title() for _ in range(n)],
                           "y": [g.r.randint(1900, 2026) if g.r.random() > 0.02 else None for _ in range(n)],
                           "l": [g.r.choice(["xa", "xb", "xc", "xd"]) for _ in range(n)]}
                    if kind == "labels":
                        obj["p"] = [None] * n
                        obj["tr"] = [g.r.choice(["dense", "none", "none", "none"]) for _ in range(n)]
                    return obj
                blob = fit_json_gz(size, make)
            elif suffix == "json.gz":
                blob = fit_json_gz(size, lambda n: [{"id": ID_BASE + g.r.getrandbits(24), "t": g.title(),
                                                     "y": g.r.randint(1900, 2026)} for _ in range(n)])
            elif suffix == "json":
                blob = json.dumps({"kind": kind, "synthetic": True, "pad": g.text(max(1, size - 40))}).encode()
            else:
                blob = fit_bin(size, suffix.endswith(".gz"), g)
            h = sha(blob)[:16]
            hashes[int(stem)] = h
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
            fv = fmt_real.get(kind) or 1
            idx = {"kind": kind, "format_version": fv, "synthetic": True, "shards": len(hashes),
                   "key": f"synthetic id mod {len(hashes)}",
                   "pattern": f"{ver}/{kind}/{{{'s' * width}}}.{{h16}}.{shards[0][1] if shards else 'json.gz'}",
                   **extra, **({"doc_key": "tmdb_id"} if kind == "bm25" and fv == 2 else {}), "hashes": hashes}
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
    fields = ["id", "t", "ot", "y", "l", "g", "rt", "x", "m", "tr"] + (["p"] if "labels" in kinds else [])
    man = {"schema_version": schema, "build_id": bid, "synthetic": True, "public": False, "test_only": True,
           "test_only_reasons": ["synthetic deploy-timing site; generated data only (infra/pages/synth_site.py)"],
           "shape_from": {"build_id": man_real.get("build_id"), "overrides": {k: list(v) for k, v in overrides.items()},
                          "singles": dict(singles_set or {})},
           "licence_review": {"doc": "docs/architecture/licensing.md", "accepted_by_owner": None},
           "fields_published": fields,
           "kinds": {k: {**({"index": v} if "/index." in v else {"file": v}),
                         **({"format_version": fmt_real[k]} if fmt_real.get(k) else {})}
                     for k, v in sorted(index_of.items())},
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


POOL_FRAC = 0.26     # pool films (tr dense) per films record, real 50K shards: 147 / 556 (P2A, Measured)
X_EMPTY_FRAC = 0.15  # records without overview, real 50K shards: 82 / 556
STOP_FRAC = 0.4      # share of English stopwords in synthetic overviews (tokenizer v1 drops them, as in real text)
NB_K = 50


def _export_modules():
    sys.path.insert(0, str(HERE.parent.parent / "src"))
    from storyforensics.export import binfmt, jsonfmt, titles as tix  # noqa: PLC0415
    from storyforensics.export.reader import tokenize_v1  # noqa: PLC0415
    return binfmt, jsonfmt, tix, tokenize_v1


def faithful_counts(man_real: dict, fm_real: int, fm: int, n_films: int | None, n_pool: int | None) -> tuple[int, int]:
    """Film and pool counts for --faithful: the real manifest's counts (published_films, pool_films or
    neighbour_lists) scaled by films shards fm / fm_real when the films family is overridden; --films/--pool win.
    P2A fix: the old mode sized films by bytes and drew the pool at random, so the 50K mirror had 49,328 films and
    14,746 pool films instead of 50,000 / 11,485."""
    c = man_real.get("counts") or {}
    real_n = int(c.get("published_films") or 0)
    real_p = int(c.get("pool_films") or c.get("neighbour_lists") or 0)
    if n_films is None:
        n_films = round(real_n * fm / fm_real) if real_n else 0
    if n_pool is None:
        n_pool = round(real_p * n_films / real_n) if real_n and real_p else round(n_films * POOL_FRAC)
    if n_films < fm or not 0 < n_pool <= n_films:
        raise SystemExit(f"--faithful: need films >= films shards ({fm}) and 0 < pool <= films; got {n_films}/{n_pool}")
    return n_films, n_pool


def build_faithful(real: Path, out: Path, overrides: dict, seed: int, max_chars: int,
                   singles_set: dict[str, int] | None = None, n_films: int | None = None,
                   n_pool: int | None = None) -> dict:
    """Reader-format synthetic data (see module doc, --faithful). Schema 2 only. Follows the real build's kinds and
    formats: P2A (cards, bm25 format 1 + docs file) or P2B (labels, poollabels, bm25 format 2, no cards)."""
    import math  # noqa: PLC0415
    from array import array  # noqa: PLC0415
    binfmt, jf, tix, tokenize_v1 = _export_modules()
    man_real = json.loads((real / "manifest.json").read_text())
    if int(man_real.get("schema_version", 1)) != 2:
        raise SystemExit("--faithful needs a schema 2 real build")
    kinds_real = man_real["kinds"]
    ix_real = {k: json.loads((real / v["index"]).read_text()) for k, v in kinds_real.items() if "index" in v}
    audit_real = json.loads((real / man_real["audit"]["file"]).read_text())
    plan_ = plan(audit_real, overrides, singles_set)
    fm = sum(1 for f in plan_["films"] if f[0].isdigit())
    n_films, n_pool = faithful_counts(man_real, ix_real["films"]["shards"], fm, n_films, n_pool)
    lm = overrides.get("labels", (ix_real.get("labels", {}).get("shards", 0), 0))[0]
    pm = overrides.get("poollabels", (ix_real.get("poollabels", {}).get("shards", 0), 0))[0]
    bm_fmt = int(kinds_real["bm25"].get("format_version", 1))
    nm = overrides.get("neighbours", (ix_real["neighbours"]["shards"], 0))[0]
    bs = overrides.get("bm25", (ix_real["bm25"]["shards"], 0))[0]
    cap = ix_real["titles"]["cap_bytes"]
    breal = ix_real["bm25"]
    stop = sorted(breal["stopwords"])
    lcm = math.lcm(fm, nm)
    base = -(-ID_BASE // lcm) * lcm  # smallest multiple of both moduli >= 1e9: id mod fm == shard
    g = Gen(seed)
    v = "v2"
    files: dict[str, bytes] = {}

    def add(kind: str, stem: str, ext: str, raw: bytes, compress: bool) -> str:
        stored = jf.gz(raw) if compress else raw
        rel = f"{v}/{kind}/{stem}.{jf.h16(stored)}.{ext}" + (".gz" if compress else "")
        files[rel] = stored
        return rel

    def text(scale: float) -> str:
        if g.r.random() < X_EMPTY_FRAC:
            return ""
        words, n, target = [], 0, min(max_chars, max(8, round(g.r.randint(max_chars // 4, max_chars) * scale)))
        while n < target:
            w = g.r.choice(stop) if g.r.random() < STOP_FRAC else g.word()
            words.append(w)
            n += len(w) + 1
        t = " ".join(words)[: max_chars - 1].rstrip()
        return t[:1].upper() + t[1:] + "."

    # Exact counts: shard i holds ids base + i + k*fm, k < its share of n_films; n_pool of them are pool films.
    per_shard = [n_films // fm + (1 if i < n_films % fm else 0) for i in range(fm)]
    all_ids = [base + i + k * fm for i in range(fm) for k in range(per_shard[i])]
    pool_set = set(g.r.sample(all_ids, n_pool))
    del all_ids

    def film(fid: int, scale: float) -> dict:
        r = g.r
        rec = {"id": fid, "t": g.title(), "y": r.randint(1900, 2026), "l": r.choice(["xa", "xb", "xc", "xd"]),
               "g": sorted(r.sample(range(1, 20), r.randint(0, 3))), "rt": r.randint(41, 200), "x": text(scale),
               "m": f"{r.getrandbits(32):08x}", "tr": "dense" if fid in pool_set else "none"}
        if r.random() < 0.3:
            rec["ot"] = g.title()
        return rec

    # films: exact record count per shard; overview length scaled so stored bytes approach the plan's shard size.
    films: list[dict] = []
    fh = [None] * fm
    scale = 1.0
    for i, (stem, _suffix, size) in enumerate(f for f in plan_["films"] if f[0].isdigit()):
        best = None
        for _ in range(5):
            recs = [film(base + i + k * fm, scale) for k in range(per_shard[i])]
            got = len(jf.gz(jf.dumps(recs)))
            if best is None or abs(got - size) < abs(best[0] - size):
                best = (got, recs)
            if abs(got - size) <= max(64, size * 0.02):
                break
            scale = min(4.0, max(0.02, scale * size / max(1, got)))
        recs = best[1]
        films.extend(recs)
        rel = add("films", jf.shard_stem(i, fm), "json", jf.dumps(recs), True)
        fh[i] = rel.split(".")[1]
    films.sort(key=lambda r: r["id"])
    pool = [r for r in films if r["tr"] == "dense"]
    fr = ix_real["films"]
    fix = {"kind": "films", "format_version": kinds_real["films"]["format_version"], "synthetic": True,
           "shards": fm, "key": f"synthetic id mod {fm}", "pattern": f"{v}/films/{{{'s' * jf.shard_width(fm)}}}.{{h16}}.json.gz",
           "x_max_chars": max_chars, "x_cut": 0, "records": len(films), "p_published": 0, "p_dropped_invalid": 0,
           "pool_tiers": fr.get("pool_tiers", ["dense", "dense_dna"]), "pool_records": len(pool),
           "x_empty": sum(1 for r in films if not r["x"]), "x_withheld_denied_string": 0, "hashes": fh}
    index_of = {"films": add("films", "index", "json", jf.dumps(fix), False)}

    if "cards" in kinds_real:  # P2A schema 2 (backend.md 2.8): one pool-only columnar file
        cards = {"id": [r["id"] for r in pool], "t": [r["t"] for r in pool], "y": [r["y"] for r in pool],
                 "l": [r["l"] for r in pool]}
        index_of["cards"] = add("cards", "cards", "json", jf.dumps(cards), True)

    def columnar_family(kind: str, mod: int, rows: list[dict], keys: list[str], extra_ix: dict) -> None:
        """labels / poollabels (backend.md 2.9): columnar {keys}, tmdb_id mod `mod`, sorted by id; null hash = empty."""
        by: dict[int, list[dict]] = {}
        for r in rows:  # films is sorted by id, so every shard's rows are too
            by.setdefault(r["id"] % mod, []).append(r)
        hs = [None] * mod
        for s_ in sorted(by):
            obj = {k: [r.get(k) for r in by[s_]] for k in keys}
            hs[s_] = add(kind, jf.shard_stem(s_, mod), "json", jf.dumps(obj), True).split(".")[1]
        ix = {"kind": kind, "format_version": kinds_real[kind]["format_version"], "synthetic": True, "shards": mod,
              "key": f"synthetic id mod {mod}", "pattern": f"{v}/{kind}/{{{'s' * jf.shard_width(mod)}}}.{{h16}}.json.gz",
              "columns": keys, "records": len(rows), **extra_ix, "hashes": hs}
        index_of[kind] = add(kind, "index", "json", jf.dumps(ix), False)

    if "labels" in kinds_real:  # every film; p null (no poster paths in synthetic data)
        lr = ix_real["labels"]
        columnar_family("labels", lm, films, ["id", "t", "y", "l", "p", "tr"],
                        {"pool_tiers": lr.get("pool_tiers", fr.get("pool_tiers")), "pool_records": len(pool),
                         "p_published": 0, "p_url": lr.get("p_url")})
    if "poollabels" in kinds_real:  # pool films only, no p, no tr
        columnar_family("poollabels", pm, pool, ["id", "t", "y", "l"],
                        {"use": ix_real["poollabels"].get("use", "titles of neighbour-list rows")})

    # neighbours: k = 50 random other pool films per pool film, scores descending, src bits 1..7.
    pids = [r["id"] for r in pool]
    by_nb: dict[int, list] = {}
    for tid in pids:
        nbs = g.r.sample(pids, min(NB_K + 1, len(pids)))
        nbs = [x for x in nbs if x != tid][:NB_K]
        sc = sorted((g.r.randint(1, 255) for _ in nbs), reverse=True)
        if sc:
            sc[0] = 255
        by_nb.setdefault(tid % nm, []).append((tid, [(x, s, g.r.randint(1, 7)) for x, s in zip(nbs, sc)]))
    nh = [None] * nm
    for s_ in sorted(by_nb):
        nh[s_] = add("neighbours", jf.shard_stem(s_, nm), "bin", binfmt.write_neighbours(s_, by_nb[s_], True),
                     True).split(".")[1]
    nr = ix_real["neighbours"]
    nix = {"kind": "neighbours", "format_version": kinds_real["neighbours"]["format_version"], "synthetic": True,
           "shards": nm, "key": f"synthetic id mod {nm}",
           "pattern": f"{v}/neighbours/{{{'s' * jf.shard_width(nm)}}}.{{h16}}.bin.gz", "k": NB_K,
           "src_present": True, "fusion": "synthetic", "nb_fp": "synthetic", "score": nr.get("score"),
           "src_bits": nr.get("src_bits"), "lists": len(pids), "hashes": nh}
    index_of["neighbours"] = add("neighbours", "index", "json", jf.dumps(nix), False)

    # bm25: docs = films with overview >= min chars, id order; postings from tokenizer v1.
    lo = int(breal.get("min_overview_chars", 40))
    stopset = set(stop)
    docs = [r for r in films if len(r["x"]) >= lo]
    post: dict[str, tuple] = {}
    dls = []
    n_post = 0
    for d, r in enumerate(docs):
        toks = tokenize_v1(r["x"], stopset)
        dls.append(min(len(toks), 65535))
        tf: dict[str, int] = {}
        for t in toks:
            tf[t] = tf.get(t, 0) + 1
        for t, c in tf.items():
            e = post.get(t)
            if e is None:
                e = post[t] = (array("I"), array("H"))
            e[0].append(d)
            e[1].append(c)
            n_post += 1
    docs_ix: dict = {}
    if bm_fmt == 1:  # P2A: separate docs file (doc id -> tmdb_id, dl)
        docs_ix = {"docs": add("bm25", "docs", "bin",
                               binfmt.write_bm25_docs([(r["id"], dl) for r, dl in zip(docs, dls)]), True)}
    elif bm_fmt == 2:  # P2B: postings carry tmdb_id gap, tf, dl; no docs file
        docs_ix = {"doc_key": "tmdb_id", "posting_layout": breal.get("posting_layout")}
    else:
        raise SystemExit(f"--faithful: bm25 format_version {bm_fmt} not supported")
    doc_tid = [r["id"] for r in docs]
    term_shards: dict[int, list] = {}
    for t in sorted(post, key=lambda w: w.encode("utf-8")):
        term_shards.setdefault(jf.term_shard(t, bs), []).append((t, list(post[t][0]), list(post[t][1])))
    bh = [None] * bs
    for s_ in sorted(term_shards):
        if bm_fmt == 1:
            raw = binfmt.write_bm25_shard(s_, term_shards[s_])
        else:
            raw = binfmt.write_bm25_shard_v2(s_, [(w, [doc_tid[d] for d in dl], tl, [dls[d] for d in dl])
                                                  for w, dl, tl in term_shards[s_]])
        bh[s_] = add("bm25", jf.shard_stem(s_, bs), "bin", raw, True).split(".")[1]
    total_dl = sum(dls)
    bix = {"kind": "bm25", "format_version": kinds_real["bm25"]["format_version"], "synthetic": True,
           "shards": bs, "key": f"crc32(term utf-8) mod {bs}",
           "pattern": f"{v}/bm25/{{{'t' * jf.shard_width(bs)}}}.{{h16}}.bin.gz", "empty_shard": breal.get("empty_shard"),
           **docs_ix, "N": len(docs), "total_dl": total_dl, "avgdl": total_dl / max(1, len(docs)),
           "k1": breal["k1"], "b": breal["b"], "tokenizer": breal["tokenizer"], "stopwords": breal["stopwords"],
           "terms": len(post), "postings": n_post, "idf": breal.get("idf"), "score": breal.get("score"),
           "scope": f"synthetic films with overview >= {lo} characters", "min_overview_chars": lo,
           "terms_withheld_denied_string": 0, "hashes": bh}
    index_of["bm25"] = add("bm25", "index", "json", jf.dumps(bix), False)
    del post, term_shards

    # titles: 07's key-range-v1 leaves over every film.
    tf_ = [{"id": r["id"], "t": r["t"], "ot": r.get("ot"), "y": r["y"]} for r in films]
    leaves, oversize = tix.build_leaves(tf_, cap)
    rows, n_entries = [], 0
    for k, (lo_k, members) in enumerate(leaves):
        obj = tix.leaf_obj(members)
        rows.append([lo_k, add("titles", jf.shard_stem(k, len(leaves)), "json", jf.dumps(obj), True).split(".")[1],
                     len(obj["id"])])
        n_entries += len(obj["id"])
    tobj = {"kind": "titles", "format_version": kinds_real["titles"]["format_version"], "synthetic": True,
            "norm": tix.NORM_VERSION, "articles": list(tix.ARTICLES), "leaf_rule": tix.LEAF_RULE,
            "order": "code points", "cap_bytes": cap,
            "pattern": f"{v}/titles/{{{'n' * jf.shard_width(len(leaves))}}}.{{h16}}.json.gz", "films": len(films),
            "entries": n_entries, "keys": len(tix.entries_of(tf_)), "oversize": oversize, "leaves": rows}
    index_of["titles"] = add("titles", "index", "json", jf.dumps(tobj), False)

    # lookup: genre ids 1..19 -> "Genre n" (the real file's shape: {"<id>": "<name>"}).
    index_of["lookup"] = add("lookup", "genres", "json", jf.dumps({str(j): f"Genre {j}" for j in range(1, 20)}), False)

    stored = sum(len(b) for b in files.values())
    snap = str(man_real.get("snapshot_date") or "2026-12-15")  # date of the real build's snapshot (07: id carries it)
    bid = f"{snap}-synth{seed:04d}-f{len(films)}"
    listing = [{"path": n, "bytes": len(b), "sha256": jf.sha256(b)} for n, b in sorted(files.items())]
    audit = jf.dumps({"build_id": bid, "synthetic": True, "files": listing,
                      "totals": {"files": len(listing), "bytes": stored}})
    audit_name = f"{v}/builds/{bid}.json"
    files[audit_name] = audit
    kinds = {}
    labels_counts = {k: len(films) if k == "labels" else len(pool) for k in ("labels", "poollabels") if k in index_of}
    for k, rel in sorted(index_of.items()):
        fv = kinds_real.get(k, {}).get("format_version", 1)
        kinds[k] = {"format_version": fv, **({"genres": rel} if k == "lookup" else
                                             {"file": rel} if k == "cards" else {"index": rel})}
    man = {"schema_version": 2, "build_id": bid, "synthetic": True, "public": False, "test_only": True,
           "test_only_reasons": ["synthetic site, reader formats (synth_site.py --faithful); generated data only"],
           "shape_from": {"build_id": man_real.get("build_id"), "overrides": {k: list(x) for k, x in overrides.items()},
                          "singles": dict(singles_set or {}), "faithful": True},
           "licence_review": {"doc": "docs/architecture/licensing.md", "accepted_by_owner": None},
           "fields_published": ["id", "t", "ot", "y", "l", "g", "rt", "x", "m", "tr"]
                               + (["p"] if "labels" in index_of else []),
           "counts": {"published_films": len(films), "pool_films": len(pool), "neighbour_lists": len(pids),
                      "bm25_docs": len(docs), "title_entries": n_entries, "title_leaves": len(leaves),
                      **({"cards": len(pool)} if "cards" in index_of else {}), **labels_counts},
           "kinds": kinds, "audit": {"file": audit_name, "sha256": jf.sha256(audit)}}
    out.mkdir(parents=True)
    for name, blob in files.items():
        p = out / "data" / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(blob)
    (out / "data" / "manifest.json").write_text(json.dumps(man, indent=1))
    (out / "index.html").write_text(SHELL_HTML.format(build_id=bid))
    (out / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
    (out / ".nojekyll").write_bytes(b"")
    per_kind: dict[str, list[int]] = {}
    for name, blob in files.items():
        c = per_kind.setdefault(name.split("/")[1], [0, 0])
        c[0] += 1
        c[1] += len(blob)
    return {"build_id": bid, "schema_version": 2, "faithful": True, "films": len(films), "pool": len(pool),
            "real_counts": {k: (man_real.get("counts") or {}).get(k) for k in ("published_films", "pool_films")},
            "bm25_format": bm_fmt,
            "id_base": base, "sample_ids": {"pool": pids[:2], "nonpool": [r["id"] for r in films if r["tr"] != "dense"][:2]},
            "data_files": len(files), "data_bytes": sum(len(b) for b in files.values()), "per_kind": per_kind,
            "real_per_kind": {k: [len(x), sum(f[2] for f in x)] for k, x in plan(audit_real, {}).items()}}


def build_with_web(real: Path, out: Path, web: Path, overrides: dict, seed: int, max_chars: int,
                   singles_set: dict[str, int] | None = None, builder=None) -> dict:
    """Generate the data into a private temp dir next to out, then assemble.sh <web> <data> <out> --noindex."""
    tmp = Path(tempfile.mkdtemp(prefix=".synth-", dir=out.parent))
    try:
        summary = (builder or build)(real, tmp / "gen", overrides, seed, max_chars, singles_set)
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
    ap.add_argument("--faithful", action="store_true", help="reader-format data (schema 2; F6)")
    ap.add_argument("--films", type=int, metavar="N", help="--faithful: number of films (default: real count, scaled)")
    ap.add_argument("--pool", type=int, metavar="N", help="--faithful: number of pool films (default: real, scaled)")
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
    if (a.films is not None or a.pool is not None) and not a.faithful:
        print("--films/--pool need --faithful", file=sys.stderr)
        return 2
    builder = build
    if a.faithful:
        def builder(*args):
            return build_faithful(*args, n_films=a.films, n_pool=a.pool)
    if a.web is not None:
        summary = build_with_web(a.real_build, a.out, a.web, dict(a.kind), a.seed, max_chars, dict(a.single), builder)
    else:
        summary = builder(a.real_build, a.out, dict(a.kind), a.seed, max_chars, dict(a.single))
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
