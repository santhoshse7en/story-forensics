#!/usr/bin/env python3
"""Pre-deploy gate for an assembled GitHub Pages tree (_site/). Owner: 10 devops-security.

Repeats backend.md checks E6, E7, E10 and the licence checks E1-E4, E11 on the tree that would be uploaded.
Schema 2 P2B kinds (backend.md 2.9): labels/poollabels shards have exactly the [fields] keys, aligned arrays, y int
or null, labels p on film_p_pattern; bm25 format 2 has no docs file; a labels build has no cards; every hash in a
kind index names an existing file. Schema 1 and P2A schema 2 builds stay checkable.
Also checks the poster field `p` against [validate], the page CSP against [csp], the poster image proxy switch
([features] poster_proxy, default off: no proxy host in any CSP, source flag POSTER_PROXY_ENABLED only ever false),
and that no test, doc, tooling or
dot file is published ([deny] dir_names/file_globs; P1S-09 N-1), and no dev-only UI preview sidecar
(ui-preview/, tools/, *.py, *sidecar*, [deny] json_kinds; 06 M7) (config/site.toml).
Stdlib only (Python >= 3.11 for tomllib). Exit 0 = pass, 1 = fail, 2 = usage error.

    python3 infra/pages/check_site.py _site --config config/site.toml --mode test
"""
from __future__ import annotations

import argparse
import fnmatch
import gzip
import hashlib
import json
import re
import sys
import tomllib
from html.parser import HTMLParser
from pathlib import Path

BUILDS_DIR = re.compile(r"v\d+/builds/")  # audit files of any schema version (v1/, v2/, ...)
HASHED_NAME = re.compile(r"\.([0-9a-f]{16})\.(json|json\.gz|bin|bin\.gz)$")


def is_meta_path(rel: str) -> bool:
    """Build metadata under data/: an audit file in v<N>/builds/ or a kind index (index.<h16>.json). Metadata gets the
    deny checks but not the per-kind record allow-list (it names fields, e.g. fields_published)."""
    return bool(BUILDS_DIR.match(rel)) or rel.rsplit("/", 1)[-1].startswith("index.")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def load_json(path: Path):
    raw = path.read_bytes()
    if path.name.endswith(".gz"):
        raw = gzip.decompress(raw)
    return json.loads(raw)


def walk(obj, keys: set, strings: list):
    """Collect every key at every depth and every string value."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(k)
            walk(v, keys, strings)
    elif isinstance(obj, list):
        for v in obj:
            walk(v, keys, strings)
    elif isinstance(obj, str):
        strings.append(obj)


class _MetaScan(HTMLParser):
    """Collect CSP and referrer <meta> values (attributes unescaped by the stdlib parser)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.csp: list[str] = []
        self.referrer: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag != "meta":
            return
        a = {k.lower(): (v or "") for k, v in attrs}
        if a.get("http-equiv", "").lower() == "content-security-policy":
            self.csp.append(a.get("content", ""))
        if a.get("name", "").lower() == "referrer":
            self.referrer.append(a.get("content", "").strip().lower())


BROAD_SCHEMES = {"http:", "https:", "ws:", "wss:", "ftp:"}
SOURCE_LIST_DIRECTIVES = {"base-uri", "form-action", "frame-ancestors"}


def _within(tok: str, origins) -> bool:
    """tok equals an allowed origin or is a narrower path on it (e.g. https://image.tmdb.org/t/p/)."""
    return any(tok == o or tok.startswith(o + "/") for o in origins)


def parse_csp(policy: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for part in policy.split(";"):
        toks = part.split()
        if toks and toks[0].lower() not in out:  # browsers ignore a repeated directive
            out[toks[0].lower()] = toks[1:]
    return out


def csp_host(tok: str) -> str:
    """Host named by a CSP source token ("" for keywords, nonces, hashes and bare schemes)."""
    t = tok.strip().lower()
    if not t or t.startswith("'") or re.fullmatch(r"[a-z][a-z0-9+.-]*:", t):
        return ""
    t = re.sub(r"^[a-z][a-z0-9+.-]*://", "", t)
    t = re.split(r"[/?#]", t, maxsplit=1)[0]
    t = re.sub(r":(\d+|\*)$", "", t)
    return t.lstrip("*.").rstrip(".")


def is_proxy_host(host: str, proxy_hosts) -> bool:
    return bool(host) and any(host == p or host.endswith("." + p) for p in (h.lower() for h in proxy_hosts))


def proxy_enabled(cfg: dict) -> bool:
    return (cfg.get("features") or {}).get("poster_proxy") is True


def effective_csp(cfg: dict) -> dict:
    """[csp] plus [poster_proxy].img_src_extra in img-src when [features] poster_proxy = true."""
    csp = {k: (dict(v) if isinstance(v, dict) else list(v)) for k, v in cfg["csp"].items()}
    if proxy_enabled(cfg):
        extra = list((cfg.get("poster_proxy") or {}).get("img_src_extra", []))
        csp["img_src_allowed"] = csp["img_src_allowed"] + extra
        csp["third_party_origins"]["img-src"] = list(csp["third_party_origins"].get("img-src", [])) + extra
    return csp


def check_csp(html: str, csp_cfg: dict, name: str, required: bool,
              proxy_hosts=()) -> tuple[list[str], list[str]]:
    """Return (errors, warnings) for the CSP and referrer meta tags of one HTML page.

    proxy_hosts: with the poster proxy off, a source naming one of these hosts (or a subdomain) in any directive
    fails with its own message (on top of the allow-list errors)."""
    errors: list[str] = []
    warnings: list[str] = []
    scan = _MetaScan()
    scan.feed(html)
    if not scan.csp:
        (errors if required else warnings).append(f"{name}: no Content-Security-Policy meta tag")
    elif len(scan.csp) > 1:
        errors.append(f"{name}: {len(scan.csp)} CSP meta tags; use exactly one")
    else:
        d = parse_csp(scan.csp[0])
        for directive, toks in d.items():
            for t in toks:
                if is_proxy_host(csp_host(t), proxy_hosts):
                    errors.append(f"{name}: CSP {directive} names image proxy {t!r} but [features] poster_proxy is "
                                  "false (owner 2026-12-23; enabling needs owner approval after licensing)")
        third = {k: {o.lower().rstrip("/") for o in v} for k, v in csp_cfg["third_party_origins"].items()}
        for directive, toks in d.items():
            if not (directive.endswith("-src") or directive in SOURCE_LIST_DIRECTIVES):
                continue  # e.g. trusted-types names, sandbox flags: not source lists
            for t in toks:
                tl = t.lower().rstrip("/")
                if "*" in tl or tl in BROAD_SCHEMES:
                    errors.append(f"{name}: CSP {directive} allows a broad source {t!r}")
                # Anything that is not a keyword/nonce/hash ('...') or a scheme source (data:, blob:) is a host.
                elif not tl.startswith("'") and not tl.endswith(":") and not _within(tl, third.get(directive, ())):
                    errors.append(f"{name}: CSP {directive} allows third-party origin {t!r}")
        if "img-src" not in d:
            errors.append(f"{name}: CSP has no explicit img-src")
        else:
            img = [t.lower().rstrip("/") for t in d["img-src"]]
            allowed = {t.lower().rstrip("/") for t in csp_cfg["img_src_allowed"]}
            for t in csp_cfg["img_src_required"]:
                if t.lower() not in img:
                    errors.append(f"{name}: CSP img-src lacks {t}")
            for t in img:
                if not (t in allowed or _within(t, {a for a in allowed if "://" in a})):
                    errors.append(f"{name}: CSP img-src source {t!r} not in [csp].img_src_allowed")
    if "no-referrer" not in scan.referrer:
        warnings.append(f"{name}: no <meta name=\"referrer\" content=\"no-referrer\">; poster requests would carry "
                        "the page URL unless every <img> sets referrerpolicy=\"no-referrer\"")
    return errors, warnings


SOURCE_SUFFIXES = (".js", ".mjs", ".cjs", ".html", ".htm", ".json")
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
_LINE_COMMENT = re.compile(r"^\s*(//|/\*|\*)")


def flag_assignments(text: str, flag: str) -> list[str]:
    """Right-hand sides of every assignment-like use of `flag`: `flag = v`, `flag ||= v`, `flag: v`, `"flag": v`,
    `x["flag"] = v`. Comparisons (==, ===) and arrows (=>) are not assignments. HTML comments and whole-line JS
    comments are ignored; a trailing // comment is cut from the value. Anything else (e.g. a ternary using the flag
    after ':') is reported and fails closed."""
    text = _HTML_COMMENT.sub("", text)
    text = "\n".join(ln for ln in text.splitlines() if not _LINE_COMMENT.match(ln))
    pat = re.compile(r"\b" + re.escape(flag) + r"\b[\"'`]?\]?\s*(?:\|\||&&|\?\?)?(?:=(?![=>])|:)\s*([^;,\n\r})\]]*)")
    return [re.split(r"//|/\*", m.group(1), maxsplit=1)[0].strip() for m in pat.finditer(text)]


def source_flag_errors(site: Path, cfg: dict) -> list[str]:
    """Poster proxy off: every shipped .js/.html/.json outside data/ may assign the source flag only the literal
    false, and a file that names a proxy host needs the flag set to false somewhere in the site."""
    pp = cfg.get("poster_proxy") or {}
    flag = pp.get("source_flag", "POSTER_PROXY_ENABLED")
    hosts = [h.lower() for h in pp.get("proxy_hosts", [])]
    errors: list[str] = []
    off_seen = False
    naming: list[str] = []
    for p in sorted(site.rglob("*")):
        rel = p.relative_to(site).as_posix()
        if rel.startswith("data/") or not p.is_file() or p.is_symlink() or not p.name.lower().endswith(SOURCE_SUFFIXES):
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        for v in flag_assignments(text, flag):
            if v == "false":
                off_seen = True
            else:
                errors.append(f"{rel}: {flag} set to {v[:40]!r} but [features] poster_proxy is false "
                              "(only the literal false is allowed; owner 2026-12-23)")
        low = text.lower()
        if any(h in low for h in hosts):
            naming.append(rel)
    if naming and not off_seen:
        errors.append(f"image proxy host named in {naming[:5]} but no {flag} = false found in the shipped source")
    return errors


def non_site_reason(rel: str, deny: dict) -> str:
    """Why a published path is a test, doc, tooling or dot file (P1S-09 N-1), or "" if it is a site file."""
    if rel == ".nojekyll":
        return ""  # Pages branch builds need it (deployment.md section 3); must be empty, checked in check()
    parts = rel.lower().split("/")
    dirs = {d.lower() for d in deny.get("dir_names", [])}
    for d in parts[:-1]:
        if d in dirs:
            return f"under {d}/"
    if any(part.startswith(".") for part in parts):
        return "dotfile or dot-directory"
    for g in deny.get("file_globs", []):
        if fnmatch.fnmatchcase(parts[-1], g.lower()):
            return f"matches {g}"
    return ""


def dev_json_kind(path: Path, rel: str, deny: dict) -> str:
    """Top-level "kind" of a .json/.json.gz file outside data/ if it is in [deny] json_kinds (06 M7), else "".

    Catches the UI preview sidecar whatever it is named. Unparsable files are left to the other checks."""
    kinds = {k.lower() for k in deny.get("json_kinds", [])}
    name = path.name.lower()
    if not kinds or rel.startswith("data/") or not (name.endswith(".json") or name.endswith(".json.gz")):
        return ""
    try:
        doc = load_json(path)
    except Exception:  # noqa: BLE001 (bad gzip, zlib.error, bad JSON, bad UTF-8)
        return ""
    kind = doc.get("kind") if isinstance(doc, dict) else None
    return kind if isinstance(kind, str) and kind.lower() in kinds else ""


SYNTH_ID_MIN = 1_000_000_000  # synth_site.py ids; above every TMDB id today


def synthetic_id_errors(obj, rel: str) -> list[str]:
    """For a manifest that says synthetic: every "id" value (scalar or list, any depth) must be >= SYNTH_ID_MIN and
    no record may carry a poster path "p". A real build relabelled synthetic fails here (P2A-10, 00 review).
    A "p" key whose value is null, or a list of nulls (schema 2 labels column, backend.md 2.9), carries no path."""
    bad_ids, has_p = 0, False
    stack = [obj]
    while stack:
        o = stack.pop()
        if isinstance(o, dict):
            for k, v in o.items():
                if k == "p" and any(x is not None for x in (v if isinstance(v, list) else [v])):
                    has_p = True
                if k == "id":
                    for i in (v if isinstance(v, list) else [v]):
                        if not (isinstance(i, int) and not isinstance(i, bool) and i >= SYNTH_ID_MIN):
                            bad_ids += 1
                stack.append(v)
        elif isinstance(o, list):
            stack.extend(o)
    out = []
    if bad_ids:
        out.append(f"synthetic manifest but {bad_ids} id(s) below {SYNTH_ID_MIN} in data/{rel}")
    if has_p:
        out.append(f"synthetic manifest but poster path 'p' present in data/{rel}")
    return out


COLUMNAR_EXACT = ("labels", "poollabels")  # schema 2, P2B (backend.md 2.9): keys must equal [fields].<kind>


def _is_int(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def columnar_errors(obj, kind: str, allowed: list[str], poster_re: re.Pattern, rel: str) -> list[str]:
    """labels / poollabels shard (backend.md 2.9): a JSON object whose keys are exactly the allow-list, every value a
    list, all lists the same length, ids ints strictly ascending, t and l strings, y int or null, and (labels) every
    non-null p a string matching [validate] film_p_pattern. Extra keys (e.g. p in poollabels) are reported by the
    allow-list check in check(); missing keys here."""
    where = f"data/{rel}"
    if not isinstance(obj, dict):
        return [f"{kind} shard is not a columnar JSON object: {where}"]
    errors: list[str] = []
    missing = [k for k in allowed if k not in obj]
    if missing:
        errors.append(f"{kind} shard lacks allow-listed keys {missing} (keys must be exactly {allowed}): {where}")
    cols = {k: v for k, v in obj.items() if k in allowed}
    bad = sorted(k for k, v in cols.items() if not isinstance(v, list))
    if bad:
        return errors + [f"{kind} columns {bad} are not arrays: {where}"]
    lens = {k: len(v) for k, v in cols.items()}
    if len(set(lens.values())) > 1:
        errors.append(f"{kind} arrays differ in length {lens}: {where}")
    ids = cols.get("id", [])
    if not all(_is_int(i) for i in ids):
        errors.append(f"{kind} id values must be integers: {where}")
    elif any(b <= a for a, b in zip(ids, ids[1:])):
        errors.append(f"{kind} ids not strictly ascending: {where}")
    if not all(isinstance(x, str) for x in cols.get("t", [])):
        errors.append(f"{kind} t values must be strings: {where}")
    if not all(isinstance(x, str) for x in cols.get("l", [])):
        errors.append(f"{kind} l values must be strings: {where}")
    bad_y = [y for y in cols.get("y", []) if y is not None and not _is_int(y)]
    if bad_y:
        errors.append(f"{kind} y values must be int or null, got {str(bad_y[0])[:40]!r} ({len(bad_y)} bad): {where}")
    if "p" in allowed:
        for i, pv in enumerate(cols.get("p", [])):
            if pv is not None and not (isinstance(pv, str) and poster_re.fullmatch(pv)):
                fid = ids[i] if i < len(ids) else "?"
                errors.append(f"poster path 'p' fails [validate].film_p_pattern: id {fid} value {str(pv)[:80]!r} "
                              f"in {where}")
    return errors


_PATTERN_FIELD = re.compile(r"\{([a-z])\1*\}")


def index_paths(ix: dict) -> list[str] | None:
    """Data paths an index references: pattern ("v2/labels/{ss}.{h16}.json.gz") filled with each non-null hash and
    its shard number (zero-padded to the placeholder width), or the titles index's leaves. None = not derivable."""
    pat = ix.get("pattern")
    if not isinstance(pat, str) or "{h16}" not in pat:
        return None
    fields = [m for m in _PATTERN_FIELD.finditer(pat) if m.group(0) != "{h16}"]
    if len(fields) != 1:
        return None
    width = len(fields[0].group(0)) - 2
    if isinstance(ix.get("hashes"), list):
        pairs = [(i, hh) for i, hh in enumerate(ix["hashes"]) if hh]
    elif isinstance(ix.get("leaves"), list):  # titles: [low key, h16, entries]
        pairs = [(i, row[1]) for i, row in enumerate(ix["leaves"]) if isinstance(row, list) and len(row) > 1 and row[1]]
    else:
        return None
    return [pat.replace(fields[0].group(0), f"{i:0{width}d}").replace("{h16}", str(hh)) for i, hh in pairs]


def kind_errors(man: dict, data: Path, on_disk: dict) -> list[str]:
    """Manifest kinds against the files (backend.md 2.8, 2.9; E7 'every hash referenced by an index exists'):
    every referenced file exists; every hash in a patterned kind index names an existing file; bm25 format 1 has a
    docs file and format 2 has none (no docs key, no v<N>/bm25/docs.* file); a build with the labels kind (P2B) has
    no cards kind and no cards files; poollabels needs labels. Schema 1 and P2A schema 2 builds (cards, bm25
    format 1) stay valid."""
    errors: list[str] = []
    kinds = man.get("kinds")
    if not isinstance(kinds, dict):
        return ["manifest.kinds missing or not an object"]
    for kind, entry in sorted(kinds.items()):
        if not isinstance(entry, dict):
            errors.append(f"manifest.kinds.{kind} is not an object")
            continue
        for key in ("index", "file", "genres"):
            ref = entry.get(key)
            if ref is not None and str(ref) not in on_disk:
                errors.append(f"manifest.kinds.{kind}.{key} names a missing file: {ref}")
        ref = entry.get("index")
        if ref is None or str(ref) not in on_disk:
            continue
        try:
            ix = load_json(on_disk[str(ref)])
        except Exception as e:  # noqa: BLE001
            errors.append(f"unreadable {kind} index: {e}")
            continue
        if not isinstance(ix, dict):
            errors.append(f"{kind} index is not an object: data/{ref}")
            continue
        if "format_version" in entry and ix.get("format_version") not in (None, entry["format_version"]):
            errors.append(f"{kind} index format_version {ix.get('format_version')} != manifest "
                          f"{entry['format_version']}")
        missing = [p for p in (index_paths(ix) or []) if p not in on_disk]
        if missing:
            errors.append(f"{kind} index references {len(missing)} missing file(s), e.g. data/{missing[0]}")
        if kind == "bm25":
            fv = ix.get("format_version", entry.get("format_version"))
            docs_files = [r for r in on_disk if re.fullmatch(r"v\d+/bm25/docs\.[0-9a-f]{16}\.bin(\.gz)?", r)]
            if fv == 1:
                if not ix.get("docs") or str(ix["docs"]) not in on_disk:
                    errors.append(f"bm25 format 1 needs its docs file (index docs = {ix.get('docs')!r})")
            elif fv == 2:
                if "docs" in ix or docs_files:
                    errors.append(f"bm25 format 2 has no docs file (backend.md 2.9) but found "
                                  f"{ix.get('docs') or docs_files[0]}")
                if ix.get("doc_key") != "tmdb_id":
                    errors.append("bm25 format 2 index needs doc_key = tmdb_id")
            else:
                errors.append(f"bm25 format_version {fv!r} unknown (1 or 2)")
    if "labels" in kinds:
        cards_files = [r for r in on_disk if re.match(r"v\d+/cards/", r)]
        if "cards" in kinds or cards_files:
            errors.append("build has the labels kind, so cards must be absent (backend.md 2.9) but found "
                          f"{'kinds.cards' if 'cards' in kinds else 'data/' + cards_files[0]}")
    if "poollabels" in kinds and "labels" not in kinds:
        errors.append("kinds.poollabels without kinds.labels (backend.md 2.9)")
    for kind in COLUMNAR_EXACT:
        if kind not in kinds and any(re.match(rf"v\d+/{kind}/", r) for r in on_disk):
            errors.append(f"{kind} files present but no manifest.kinds.{kind}")
    return errors


def _is_synthetic(man_path: Path) -> bool:
    try:
        return load_json(man_path).get("synthetic") is True
    except Exception:  # noqa: BLE001 (reported by the manifest checks below)
        return False


def check(site: Path, cfg: dict, mode: str) -> tuple[list[str], dict]:
    errors: list[str] = []
    dep, fields, deny = cfg["deploy"], cfg["fields"], cfg["deny"]
    data = site / "data"
    stats = {"files": 0, "bytes": 0, "data_files": 0, "largest": ["", 0], "warnings": []}

    # --- Shell must exist; noindex for a test deploy -------------------------------------------
    index = site / "index.html"
    if not index.is_file():
        errors.append("missing index.html")
    elif mode == "test":
        html = index.read_text(encoding="utf-8", errors="replace").lower()
        if not re.search(r'<meta[^>]+name=["\']robots["\'][^>]+noindex', html):
            errors.append("test deploy: index.html lacks <meta name=\"robots\" content=\"noindex\">")
    # --- CSP: img-src 'self' + image.tmdb.org (+ data:); wsrv.nl only with [features] poster_proxy = true ---
    proxy_on = proxy_enabled(cfg)
    csp_cfg = effective_csp(cfg)
    proxy_hosts = () if proxy_on else (cfg.get("poster_proxy") or {}).get("proxy_hosts", [])
    for page in sorted(site.glob("*.html")):
        e, w = check_csp(page.read_text(encoding="utf-8", errors="replace"), csp_cfg, page.name,
                         required=page.name == "index.html", proxy_hosts=proxy_hosts)
        errors += e
        stats["warnings"] += w
    if proxy_on:
        approved = str((cfg.get("features") or {}).get("poster_proxy_owner_approved", "")).strip()
        stats["warnings"].append("[features] poster_proxy = true: needs owner approval after the licensing "
                                 "assessment (licensing.md 8.3 item 9)")
        if mode == "public" and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", approved):
            errors.append("public deploy with poster_proxy = true needs [features] poster_proxy_owner_approved date")
    else:
        errors += source_flag_errors(site, cfg)
    robots = site / "robots.txt"
    if mode == "test" and (not robots.is_file() or "disallow: /" not in robots.read_text().lower()):
        errors.append("test deploy: robots.txt missing or not 'Disallow: /'")

    # --- Every file: denylist, size ------------------------------------------------------------
    all_files = sorted(p for p in site.rglob("*") if p.is_file() or p.is_symlink())
    for p in all_files:
        rel = p.relative_to(site).as_posix()
        if p.is_symlink():
            errors.append(f"symlink not allowed: {rel}")
            continue
        size = p.stat().st_size
        stats["files"] += 1
        stats["bytes"] += size
        if size > stats["largest"][1]:
            stats["largest"] = [rel, size]
        name = p.name
        lower = name.lower()
        if name in deny["file_names"] or name.startswith(".env") or name.startswith("._"):
            errors.append(f"denied file: {rel}")
        if any(lower.endswith(s) or f"{s}." in lower for s in deny["file_suffixes"]):
            errors.append(f"denied file type: {rel}")
        if rel == ".nojekyll" and size:
            errors.append(".nojekyll must be empty")
        why = non_site_reason(rel, deny)
        if why:
            errors.append(f"non-site file ({why}): {rel}")
        kind = dev_json_kind(p, rel, deny)
        if kind:
            errors.append(f"dev-only JSON (kind {kind!r}; 06 M7): {rel}")
        if rel.startswith("data/") and any(lower.endswith(s) for s in deny["data_image_suffixes"]):
            errors.append(f"image under data/: {rel}")
        if size > dep["max_file_bytes"]:
            errors.append(f"file over {dep['max_file_bytes']} bytes: {rel} ({size})")
    ceiling = dep["max_total_bytes_test"] if mode == "test" else dep["max_total_bytes"]
    synthetic = _is_synthetic(data / "manifest.json")
    if mode == "test" and synthetic:
        # synth_site.py output (generated data only) may be sized like the full catalogue; same cap as public.
        ceiling = dep.get("max_total_bytes_synthetic", ceiling)
    if stats["bytes"] > ceiling:
        errors.append(f"site total {stats['bytes']} bytes over ceiling {ceiling}")
    if stats["bytes"] > 1_000_000_000:
        errors.append("site total over the 1 GB Pages limit")
    if stats["files"] > dep["max_files"]:
        errors.append(f"{stats['files']} files over guard {dep['max_files']}")

    # --- Manifest and audit file (backend.md 2.5, E7, E11) ------------------------------------
    man_path = data / "manifest.json"
    if not man_path.is_file():
        errors.append("missing data/manifest.json")
        return errors, stats
    try:
        man = load_json(man_path)
    except Exception as e:  # noqa: BLE001
        errors.append(f"manifest.json unreadable: {e}")
        return errors, stats
    if man.get("schema_version") not in dep["supported_schema"]:
        errors.append(f"schema_version {man.get('schema_version')} not in {dep['supported_schema']}")
    bid = str(man.get("build_id", ""))
    if not bid or bid.endswith("-dirty"):
        errors.append(f"build_id missing or dirty: {bid!r}")
    if mode == "public" and re.search(r"-s\d+$", bid):
        errors.append(f"sample build {bid!r} may only be test-deployed (backend.md 1.3)")
    accepted = (man.get("licence_review") or {}).get("accepted_by_owner")
    if mode == "test" and man.get("public") is not False:
        errors.append("test deploy requires manifest public == false")
    if man.get("public") is True and not accepted:
        errors.append("public == true without licence_review.accepted_by_owner")
    if mode == "public" and (man.get("public") is not True or not accepted):
        errors.append("public deploy requires public == true and an owner acceptance date")

    audit_ref = man.get("audit") or {}
    audit_path = data / str(audit_ref.get("file", "<none>"))
    if not audit_path.is_file():
        errors.append(f"audit file missing: {audit_ref.get('file')}")
        return errors, stats
    if sha256(audit_path) != audit_ref.get("sha256"):
        errors.append("audit file sha256 does not match manifest.audit.sha256")
    audit = load_json(audit_path)
    listed = {}
    for entry in audit.get("files", []):
        listed[entry["path"]] = entry
    on_disk = {p.relative_to(data).as_posix(): p for p in data.rglob("*") if p.is_file()}
    on_disk.pop("manifest.json", None)
    stats["data_files"] = len(on_disk)
    # The audit file cannot list its own hash; it is covered by manifest.audit.sha256 instead.
    audit_rel = audit_path.relative_to(data).as_posix()
    for rel in sorted(set(on_disk) - set(listed) - {audit_rel}):
        errors.append(f"file not in audit list: data/{rel}")
    for rel in sorted(set(listed) - set(on_disk)):
        errors.append(f"audit lists missing file: data/{rel}")
    for rel, entry in listed.items():
        p = on_disk.get(rel)
        if p is None:
            continue
        if p.stat().st_size != entry.get("bytes"):
            errors.append(f"size mismatch: data/{rel}")
        digest = sha256(p)
        if digest != entry.get("sha256"):
            errors.append(f"sha256 mismatch: data/{rel}")
        m = HASHED_NAME.search(p.name)
        if m and m.group(1) != digest[:16]:
            errors.append(f"name hash != content hash: data/{rel}")
    tot = audit.get("totals") or {}
    if tot and (tot.get("files") != len(listed) or tot.get("bytes") != sum(e.get("bytes", 0) for e in listed.values())):
        errors.append("audit totals do not match its file list")
    errors += kind_errors(man, data, on_disk)

    # --- Field checks on every JSON file under data/ (E1-E4) ----------------------------------
    poster_re = re.compile(cfg["validate"]["film_p_pattern"])
    key_res = [re.compile(x, re.I) for x in deny["key_patterns"]]
    str_res = [re.compile(x) for x in deny["string_patterns"]]
    published: set[str] = set()
    for rel, p in sorted(on_disk.items()):
        if not (p.name.endswith(".json") or p.name.endswith(".json.gz")):
            continue
        try:
            obj = load_json(p)
        except Exception as e:  # noqa: BLE001
            errors.append(f"unreadable JSON: data/{rel}: {e}")
            continue
        keys: set[str] = set()
        strings: list[str] = []
        walk(obj, keys, strings)
        if synthetic:
            errors += synthetic_id_errors(obj, rel)
        is_meta = is_meta_path(rel)
        for k in keys:
            if any(r.search(k) for r in key_res) and not (is_meta and k == "fields_published"):
                errors.append(f"denied key {k!r} in data/{rel}")
        for s in strings:
            if any(r.search(s) for r in str_res):
                errors.append(f"IMDb-like id in data/{rel}")
                break
        kind = rel.split("/")[1] if rel.count("/") >= 2 else ""
        if kind in fields and not is_meta:
            extra = keys - set(fields[kind])
            if extra:
                errors.append(f"keys not on the {kind} allow-list in data/{rel}: {sorted(extra)}")
            published |= keys
            if kind in COLUMNAR_EXACT:
                errors += columnar_errors(obj, kind, list(fields[kind]), poster_re, rel)
            if kind == "films":
                records = obj if isinstance(obj, list) else []
                for r in records:
                    x = r.get("x") if isinstance(r, dict) else None
                    if isinstance(x, str) and len(x) > dep["max_overview_chars"]:
                        errors.append(f"overview over {dep['max_overview_chars']} chars: id {r.get('id')} in data/{rel}")
                    pv = r.get("p") if isinstance(r, dict) else None
                    if pv is not None and not (isinstance(pv, str) and poster_re.fullmatch(pv)):
                        errors.append(f"poster path 'p' fails [validate].film_p_pattern: id {r.get('id')} "
                                      f"value {str(pv)[:80]!r} in data/{rel}")
    declared = set(man.get("fields_published") or [])
    film_keys = published & set(fields["films"])
    if film_keys - declared:
        errors.append(f"manifest.fields_published misses {sorted(film_keys - declared)}")
    unknown = declared - set().union(*(set(fields.get(k, [])) for k in ("films", "cards", *COLUMNAR_EXACT)))
    if unknown:
        errors.append(f"manifest.fields_published has fields not on the allow-list: {sorted(unknown)}")
    return errors, stats


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("site", type=Path)
    ap.add_argument("--config", type=Path, default=Path("config/site.toml"))
    ap.add_argument("--mode", choices=["test", "public"], default="test")
    a = ap.parse_args(argv)
    if not a.site.is_dir():
        print(f"not a directory: {a.site}", file=sys.stderr)
        return 2
    cfg = tomllib.loads(a.config.read_text())
    errors, stats = check(a.site, cfg, a.mode)
    print(json.dumps({"mode": a.mode, "ok": not errors, "stats": stats, "errors": errors[:200],
                      "warning_count": len(stats["warnings"]),
                      "error_count": len(errors)}, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
