"""Independent allow-list scan of an assembled site (09, P1_ACCEPTANCE_CRITERIA.md 2.8).

Written separately from 10's check_site.py and 07's validate.py, so it does not share their code.
For every published file: decompress .gz, parse JSON where possible, collect every key at every depth,
and search the decompressed bytes for restricted markers. Prints a JSON report; exit 1 on any finding.

Usage: python3 tests/integration/scan_published.py <assembled _site dir> <config/site.toml>
"""
import gzip
import json
import re
import sys
import tomllib
from collections import Counter, defaultdict
from pathlib import Path

MARKERS = [b"vote_count", b"imdb", b"popularity", b"vote_average", b"poster_path", b"backdrop_path"]
TT = re.compile(rb"\btt\d{7,8}\b")


def walk_keys(obj, out, path=""):
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.add(k)
            walk_keys(v, out, path + "/" + k)
    elif isinstance(obj, list):
        for v in obj:
            walk_keys(v, out, path)


def walk_strings(obj):
    if isinstance(obj, dict):
        for v in obj.values():
            yield from walk_strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from walk_strings(v)
    elif isinstance(obj, str):
        yield obj


def main(site, cfg_path):
    site = Path(site)
    cfg = tomllib.loads(Path(cfg_path).read_text())
    allow = {k: set(v) for k, v in cfg["fields"].items()}
    deny_keys = [re.compile(p) for p in cfg["deny"]["key_patterns"]]
    deny_suffix = tuple(cfg["deny"]["file_suffixes"])
    deny_names = set(cfg["deny"]["file_names"])
    img = tuple(cfg["deny"]["data_image_suffixes"])

    files = sorted(p for p in site.rglob("*") if p.is_file())
    keys_by_kind = defaultdict(set)
    record_keys_by_kind = defaultdict(Counter)
    findings = []
    marker_hits = Counter()
    text_hits = []
    n_json = n_bin = n_other = 0
    total = 0
    for p in files:
        rel = p.relative_to(site).as_posix()
        raw = p.read_bytes()
        total += len(raw)
        if p.name.endswith(deny_suffix) or p.name in deny_names:
            findings.append({"file": rel, "issue": "denied file type"})
        if rel.startswith("data/") and p.name.lower().endswith(img):
            findings.append({"file": rel, "issue": "image under data/"})
        data = gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw
        parts = rel.split("/")
        kind = parts[2] if len(parts) > 3 and parts[0] == "data" and parts[1] == "v1" else ("manifest" if rel == "data/manifest.json" else "shell")
        obj = None
        if p.name.endswith((".json", ".json.gz")):
            try:
                obj = json.loads(data)
                n_json += 1
            except ValueError as e:
                findings.append({"file": rel, "issue": f"json parse error {e}"})
        elif p.name.endswith(".bin.gz") or p.name.endswith(".bin"):
            n_bin += 1
        else:
            n_other += 1
        if obj is not None:
            ks = set()
            walk_keys(obj, ks)
            keys_by_kind[kind] |= ks
            # Record-level keys for the two kinds on the allow-list.
            if kind == "films" and isinstance(obj, list):
                for rec in obj:
                    record_keys_by_kind["films"].update(rec.keys())
                    extra = set(rec) - allow["films"]
                    if extra:
                        findings.append({"file": rel, "issue": f"films record keys not allowed: {sorted(extra)}", "id": rec.get("id")})
            if kind == "cards" and isinstance(obj, dict):
                record_keys_by_kind["cards"].update(obj.keys())
                extra = set(obj) - allow["cards"]
                if extra:
                    findings.append({"file": rel, "issue": f"cards keys not allowed: {sorted(extra)}"})
            for k in ks:
                if kind in ("films", "cards"):
                    continue  # covered by the allow-list above
                for pat in deny_keys:
                    if pat.search(k):
                        findings.append({"file": rel, "issue": f"denied key {k!r} ({pat.pattern})"})
            for k in ks:
                for pat in deny_keys:
                    if kind in ("films", "cards") and pat.search(k):
                        findings.append({"file": rel, "issue": f"denied key {k!r} ({pat.pattern})"})
            # Markers inside string values (e.g. overview text) are reported, not failed.
            for s in walk_strings(obj):
                low = s.lower()
                for m in ("vote_count", "imdb", "popularity"):
                    if m in low:
                        text_hits.append({"file": rel, "marker": m, "context": s[max(0, low.find(m) - 50): low.find(m) + 40]})
        low_data = data.lower()
        for m in MARKERS:
            c = low_data.count(m)  # case-insensitive
            if c:
                marker_hits[(rel if kind == "shell" else kind, m.decode())] += c
        if TT.search(data):
            findings.append({"file": rel, "issue": "tt id string"})

    # Raw byte hits that are not explained by string values are suspicious (they would be keys or binary).
    report = {
        "site": str(site),
        "files": len(files), "bytes": total, "json": n_json, "binary": n_bin, "other": n_other,
        "keys_by_kind": {k: sorted(v) for k, v in sorted(keys_by_kind.items()) if k not in ("shell",)},
        "record_keys": {k: dict(v) for k, v in record_keys_by_kind.items()},
        "allow_list": {k: sorted(v) for k, v in allow.items()},
        "raw_marker_hits": [{"where": w, "marker": m, "count": c} for (w, m), c in sorted(marker_hits.items())],
        "string_value_hits": text_hits,
        "findings": findings,
    }
    print(json.dumps(report, indent=1, ensure_ascii=False))
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
