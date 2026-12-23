"""Tests for infra/pages/check_site.py and assemble.sh on a synthetic tree (no TMDB data).

    python3 -m unittest infra/pages/test_check_site.py -v
"""
from __future__ import annotations

import gzip
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
import check_site  # noqa: E402

CFG = tomllib.loads((ROOT / "config" / "site.toml").read_text())


def h(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def make_build(root: Path, films=None, public=False, extra_key=None, schema=1, titles=None) -> Path:
    """Write a minimal ADR 0003-style export into root/<build_id>/ and return that dir.

    schema=2 writes under v2/ (ADR 0005, backend.md 2.8); titles = columnar dict for one v2/titles leaf."""
    bid = "2026-12-15-0000abcd-s3"
    d = root / bid
    films = films or [{"id": 11, "t": "Synthetic A", "y": 1990, "l": "en", "x": "A test overview."},
                      {"id": 12, "t": "Synthetic B", "y": 1991, "l": "hi"}]
    if extra_key:
        films[0][extra_key] = "x"
    files = {}

    def put(kind: str, stem: str, payload: bytes, suffix: str):
        name = f"v{schema}/{kind}/{stem}.{h(payload)[:16]}{suffix}"
        files[name] = payload
        return name

    cards = gzip.compress(json.dumps({"id": [f["id"] for f in films], "t": [f["t"] for f in films],
                                      "y": [f["y"] for f in films], "l": [f["l"] for f in films]}).encode(), mtime=0)
    cards_name = put("cards", "cards", cards, ".json.gz")
    shard = gzip.compress(json.dumps(films).encode(), mtime=0)
    shard_name = put("films", "011", shard, ".json.gz")
    idx = json.dumps({"kind": "films", "format_version": 1, "shards": 512, "key": "tmdb_id mod 512",
                      "hashes": [shard_name.split(".")[1]]}).encode()
    idx_name = put("films", "index", idx, ".json")
    nb = gzip.compress(b"SFD1" + bytes(12), mtime=0)
    put("neighbours", "011", nb, ".bin.gz")
    kinds = {"cards": {"file": cards_name}, "films": {"index": idx_name}}
    if titles is not None:
        leaf = put("titles", "00", gzip.compress(json.dumps(titles).encode(), mtime=0), ".json.gz")
        tix = json.dumps({"kind": "titles", "format_version": 1, "norm": "title_norm_v1",
                          "leaves": [["", leaf.split(".")[1], len(titles.get("id", []))]]}).encode()
        kinds["titles"] = {"index": put("titles", "index", tix, ".json")}
    listing = [{"path": n, "bytes": len(b), "sha256": h(b)} for n, b in sorted(files.items())]
    audit = json.dumps({"build_id": bid, "files": listing,
                        "totals": {"files": len(listing), "bytes": sum(e["bytes"] for e in listing)}}).encode()
    files[f"v{schema}/builds/{bid}.json"] = audit
    for n, b in files.items():
        (d / n).parent.mkdir(parents=True, exist_ok=True)
        (d / n).write_bytes(b)
    man = {"schema_version": schema, "build_id": bid, "public": public,
           "licence_review": {"doc": "docs/architecture/licensing.md", "accepted_by_owner": None},
           "fields_published": ["id", "t", "y", "l", "x"] + (["ot"] if titles is not None else []),
           "kinds": kinds,
           "audit": {"file": f"v{schema}/builds/{bid}.json", "sha256": h(audit)}}
    (d / "manifest.json").write_text(json.dumps(man))
    return d


GOOD_CSP = ("default-src 'self'; script-src 'self'; worker-src 'self'; connect-src 'self'; style-src 'self'; "
            "img-src 'self' https://image.tmdb.org; base-uri 'none'; form-action 'none'; object-src 'none'")


def make_web(root: Path, noindex=True, csp=GOOD_CSP, referrer=True) -> Path:
    w = root / "web"
    w.mkdir()
    meta = '<meta name="robots" content="noindex, nofollow">' if noindex else ""
    if csp is not None:
        meta += f'<meta http-equiv="Content-Security-Policy" content="{csp}">'
    if referrer:
        meta += '<meta name="referrer" content="no-referrer">'
    (w / "index.html").write_text(f"<!doctype html><html><head>{meta}</head><body>t</body></html>")
    (w / "app.js").write_text("console.log(1)")
    return w


class CheckSiteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def assemble(self, build: Path, web: Path) -> Path:
        out = self.tmp / "_site"
        r = subprocess.run(["bash", str(HERE / "assemble.sh"), str(web), str(build), str(out), "--noindex"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return out

    def run_check(self, site: Path, mode="test"):
        return check_site.check(site, CFG, mode)

    def test_clean_tree_passes(self):
        site = self.assemble(make_build(self.tmp / "b"), make_web(self.tmp))
        errors, stats = self.run_check(site)
        self.assertEqual(errors, [])
        self.assertEqual(stats["data_files"], 5)  # cards, films shard+index, neighbours, audit

    def test_empty_root_nojekyll_allowed_other_dotfiles_not(self):
        """publish_branch.sh adds an empty root .nojekyll before the gate (P2A-10 D1)."""
        site = self.assemble(make_build(self.tmp / "b"), make_web(self.tmp))
        (site / ".nojekyll").write_bytes(b"")
        self.assertEqual(self.run_check(site)[0], [])
        (site / ".nojekyll").write_bytes(b"x")
        self.assertTrue(any(".nojekyll must be empty" in e for e in self.run_check(site)[0]))
        (site / ".nojekyll").write_bytes(b"")
        (site / "data" / ".nojekyll").write_bytes(b"")
        self.assertTrue(any("dotfile" in e and "data/.nojekyll" in e for e in self.run_check(site)[0]))

    def test_public_mode_refuses_unaccepted_licence(self):
        site = self.assemble(make_build(self.tmp / "b"), make_web(self.tmp))
        errors, _ = self.run_check(site, mode="public")
        self.assertTrue(any("public deploy requires" in e for e in errors))
        self.assertTrue(any("sample build" in e for e in errors))

    def test_public_true_fails_test_mode(self):
        site = self.assemble(make_build(self.tmp / "b", public=True), make_web(self.tmp))
        errors, _ = self.run_check(site)
        self.assertTrue(any("public == false" in e for e in errors))
        self.assertTrue(any("without licence_review" in e for e in errors))

    def test_tampered_file_fails(self):
        site = self.assemble(make_build(self.tmp / "b"), make_web(self.tmp))
        nb = next((site / "data" / "v1" / "neighbours").iterdir())
        nb.write_bytes(nb.read_bytes() + b"x")
        errors, _ = self.run_check(site)
        self.assertTrue(any("sha256 mismatch" in e for e in errors))
        self.assertTrue(any("size mismatch" in e for e in errors))

    def test_unlisted_and_denied_files_fail(self):
        site = self.assemble(make_build(self.tmp / "b"), make_web(self.tmp))
        (site / "data" / "v1" / "extra.json").write_text("{}")
        (site / "dump.sqlite").write_bytes(b"x")
        (site / "data" / "poster.jpg").write_bytes(b"x")
        errors, _ = self.run_check(site)
        self.assertTrue(any("not in audit list: data/v1/extra.json" in e for e in errors))
        self.assertTrue(any("denied file type: dump.sqlite" in e for e in errors))
        self.assertTrue(any("image under data/" in e for e in errors))

    def test_imdb_key_and_id_fail(self):
        build = make_build(self.tmp / "b", extra_key="imdb_id")
        site = self.assemble(build, make_web(self.tmp))
        errors, _ = self.run_check(site)
        self.assertTrue(any("denied key 'imdb_id'" in e for e in errors))
        self.assertTrue(any("not on the films allow-list" in e for e in errors))

    def test_imdb_string_fails(self):
        films = [{"id": 1, "t": "tt0111161", "y": 1994, "l": "en"}]
        site = self.assemble(make_build(self.tmp / "b", films=films), make_web(self.tmp))
        errors, _ = self.run_check(site)
        self.assertTrue(any("IMDb-like id" in e for e in errors))

    def test_long_overview_fails(self):
        films = [{"id": 1, "t": "A", "y": 2000, "l": "en", "x": "w " * 301}]
        site = self.assemble(make_build(self.tmp / "b", films=films), make_web(self.tmp))
        errors, _ = self.run_check(site)
        self.assertTrue(any("overview over 600" in e for e in errors))

    def test_missing_noindex_fails_test_mode(self):
        site = self.assemble(make_build(self.tmp / "b"), make_web(self.tmp, noindex=False))
        errors, _ = self.run_check(site)
        self.assertTrue(any("noindex" in e for e in errors))

    def test_oversize_file_fails(self):
        site = self.assemble(make_build(self.tmp / "b"), make_web(self.tmp))
        cfg = json.loads(json.dumps(CFG))
        cfg["deploy"]["max_file_bytes"] = 50
        errors, _ = check_site.check(site, cfg, "test")
        self.assertTrue(any("file over 50 bytes" in e for e in errors))

    def test_assemble_refuses_web_data_dir(self):
        web = make_web(self.tmp)
        (web / "data").mkdir()
        r = subprocess.run(["bash", str(HERE / "assemble.sh"), str(web), str(make_build(self.tmp / "b")),
                            str(self.tmp / "_site")], capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)

    def test_assemble_strips_mac_metadata(self):
        build = make_build(self.tmp / "b")
        (build / "._manifest.json").write_bytes(b"x")
        (build / ".DS_Store").write_bytes(b"x")
        site = self.assemble(build, make_web(self.tmp))
        self.assertFalse((site / "data" / "._manifest.json").exists())
        self.assertEqual(self.run_check(site)[0], [])


class NonSiteFilesTest(unittest.TestCase):
    """P1S-09 N-1: tests, docs, tooling and dotfiles in web/ must not be published."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def junk_web(self) -> Path:
        web = make_web(self.tmp)
        for rel in ["test/run.mjs", "tests/a.js", "js/__tests__/b.js", "js/engine/bm25.test.js", "js/x.spec.js",
                    "README.md", "notes.md", ".eslintrc", ".github/x.yml", "js/.hidden.js", "app.js.map",
                    "package.json", "build.sh", "Makefile"]:
            (web / rel).parent.mkdir(parents=True, exist_ok=True)
            (web / rel).write_text("x")
        for rel in ["js/engine/bm25.js", "style.css", "favicon.svg", "LICENSES/fonts/OFL.txt", "fonts/a.woff2"]:
            (web / rel).parent.mkdir(parents=True, exist_ok=True)
            (web / rel).write_text("x")
        return web

    def test_assemble_copies_only_site_files(self):
        out = self.tmp / "_site"
        r = subprocess.run(["bash", str(HERE / "assemble.sh"), str(self.junk_web()), str(make_build(self.tmp / "b")),
                            str(out), "--noindex"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        got = sorted(p.relative_to(out).as_posix() for p in out.rglob("*")
                     if p.is_file() and not p.relative_to(out).as_posix().startswith("data/"))
        self.assertEqual(got, ["LICENSES/fonts/OFL.txt", "app.js", "favicon.svg", "fonts/a.woff2", "index.html",
                               "js/engine/bm25.js", "robots.txt", "style.css"])
        self.assertIn("skip web/test/run.mjs", r.stderr)
        self.assertIn("skip web/build.sh (type not on the include list)", r.stderr)
        self.assertEqual(check_site.check(out, CFG, "test")[0], [])

    def test_assemble_follows_symlinks(self):
        web = make_web(self.tmp)
        real = self.tmp / "real.css"
        real.write_text("body{}")
        (web / "linked.css").symlink_to(real)
        out = self.tmp / "_site"
        r = subprocess.run(["bash", str(HERE / "assemble.sh"), str(web), str(make_build(self.tmp / "b")), str(out),
                            "--noindex"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((out / "linked.css").is_symlink())
        self.assertEqual((out / "linked.css").read_text(), "body{}")

    def test_assemble_real_web_dir_excludes_web_test(self):
        web = ROOT / "web"
        if not (web / "index.html").is_file():
            self.skipTest("no web/index.html")
        out = self.tmp / "_site"
        r = subprocess.run(["bash", str(HERE / "assemble.sh"), str(web), str(make_build(self.tmp / "b")), str(out)],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((out / "test").exists())
        published = [p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()]
        self.assertEqual([x for x in published if check_site.non_site_reason(x, CFG["deny"])], [])

    def test_checker_fails_on_non_site_files(self):
        site = self.tmp / "_site"
        r = subprocess.run(["bash", str(HERE / "assemble.sh"), str(make_web(self.tmp)), str(make_build(self.tmp / "b")),
                            str(site), "--noindex"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        bad = ["test/run.mjs", "tests/a.js", "js/Tests/b.js", "js/bm25.test.js", "x.spec.js", "README", "Readme.md",
               ".eslintrc", ".git/config", "node_modules/a/index.js", "app.js.map"]
        for rel in bad:
            (site / rel).parent.mkdir(parents=True, exist_ok=True)
            (site / rel).write_text("x")
        errors, _ = check_site.check(site, CFG, "test")
        for rel in bad:
            self.assertTrue(any(e.startswith("non-site file") and e.endswith(f": {rel}") for e in errors), rel)

    def test_non_site_reason_allows_site_paths(self):
        for rel in ["index.html", "js/engine/test_vectors.js", "js/latest.js", "LICENSES/fonts/OFL.txt",
                    "data/v1/films/011.0123456789abcdef.json.gz", "data/manifest.json", "robots.txt"]:
            self.assertEqual(check_site.non_site_reason(rel, CFG["deny"]), "", rel)


class PreviewSidecarTest(unittest.TestCase):
    """06 P1S_UI_WORDING_REVIEW M7: the dev-only UI preview sidecar (pilot Story DNA) must never be published."""

    SIDECAR = json.dumps({"kind": "ui-preview-sidecar", "dna": {"1": {"premise": "x" * 900}}})

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def assembled(self, web: Path) -> tuple[Path, subprocess.CompletedProcess]:
        out = self.tmp / "_site"
        r = subprocess.run(["bash", str(HERE / "assemble.sh"), str(web), str(make_build(self.tmp / "b")), str(out),
                            "--noindex"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return out, r

    def test_assemble_skips_preview_and_tools(self):
        web = make_web(self.tmp)
        for rel in ["ui-preview/sidecar.json", "ui/ui-preview/sidecar.json", "tools/ui_preview_sidecar.py",
                    "tools/helper.js", "js/build.py", "preview-sidecar.json", "UI-Preview/x.json"]:
            (web / rel).parent.mkdir(parents=True, exist_ok=True)
            (web / rel).write_text(self.SIDECAR)
        out, r = self.assembled(web)
        got = sorted(p.relative_to(out).as_posix() for p in out.rglob("*")
                     if p.is_file() and not p.relative_to(out).as_posix().startswith("data/"))
        self.assertEqual(got, ["app.js", "index.html", "robots.txt"])
        self.assertIn("skip web/ui-preview/sidecar.json (dev-only preview or tooling dir)", r.stderr)
        self.assertIn("skip web/tools/ui_preview_sidecar.py (dev-only preview or tooling dir)", r.stderr)
        self.assertIn("skip web/js/build.py (python tooling)", r.stderr)
        self.assertIn("skip web/preview-sidecar.json (dev-only preview sidecar)", r.stderr)
        self.assertEqual(check_site.check(out, CFG, "test")[0], [])

    def test_checker_fails_on_preview_paths(self):
        out, _ = self.assembled(make_web(self.tmp))
        bad = ["ui-preview/sidecar.json", "ui/UI-Preview/a.json", "tools/x.js", "web/tools/ui_preview_sidecar.py",
               "x.py", "sidecar.json", "Preview.Sidecar.json.gz", "data/sidecar.json"]
        for rel in bad:
            (out / rel).parent.mkdir(parents=True, exist_ok=True)
            (out / rel).write_text("{}")
        errors, _ = check_site.check(out, CFG, "test")
        for rel in bad:
            self.assertTrue(any(e.startswith("non-site file") and e.endswith(f": {rel}") for e in errors), rel)

    def test_checker_fails_on_renamed_sidecar_by_kind(self):
        out, _ = self.assembled(make_web(self.tmp))
        (out / "story.json").write_text(self.SIDECAR)
        (out / "js").mkdir(exist_ok=True)
        (out / "js" / "d.json.gz").write_bytes(gzip.compress(self.SIDECAR.encode()))
        (out / "other.json").write_text(json.dumps({"kind": "site-config"}))
        (out / "broken.json").write_text("{not json")
        (out / "list.json").write_text("[1, 2]")
        errors, _ = check_site.check(out, CFG, "test")
        kind_errors = sorted(e for e in errors if e.startswith("dev-only JSON"))
        self.assertEqual(kind_errors, ["dev-only JSON (kind 'ui-preview-sidecar'; 06 M7): js/d.json.gz",
                                       "dev-only JSON (kind 'ui-preview-sidecar'; 06 M7): story.json"])

    def test_preview_rules_allow_site_paths(self):
        for rel in ["ui/data.js", "ui/views/compare.js", "js/engine/tooltip.js", "toolsbar.css", "preview.js",
                    "data/v1/films/011.0123456789abcdef.json.gz"]:
            self.assertEqual(check_site.non_site_reason(rel, CFG["deny"]), "", rel)

    def test_real_web_dir_ships_no_preview(self):
        web = ROOT / "web"
        if not (web / "index.html").is_file():
            self.skipTest("no web/index.html")
        out, _ = self.assembled(web)
        self.assertFalse((out / "tools").exists())
        self.assertFalse((out / "ui-preview").exists())
        self.assertEqual([p for p in out.rglob("*.py")], [])
        self.assertEqual([p for p in out.rglob("*") if "sidecar" in p.name.lower()], [])


class PosterAndCspTest(unittest.TestCase):
    """Owner decision 2026-12-22: posters hot-linked from image.tmdb.org, never rehosted."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def site(self, films=None, fields=None, **web):
        build = make_build(self.tmp / "b", films=films)
        if fields:
            man = json.loads((build / "manifest.json").read_text())
            man["fields_published"] = fields
            (build / "manifest.json").write_text(json.dumps(man))
        out = self.tmp / "_site"
        r = subprocess.run(["bash", str(HERE / "assemble.sh"), str(make_web(self.tmp, **web)), str(build), str(out),
                            "--noindex"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return check_site.check(out, CFG, "test")

    def test_valid_poster_passes(self):
        films = [{"id": 11, "t": "A", "y": 1990, "l": "en", "p": "/kXfqcdQKsToO0OUXHcrrNCHDBzO.jpg"},
                 {"id": 12, "t": "B", "y": 1991, "l": "hi"}]  # key optional
        errors, stats = self.site(films, ["id", "t", "y", "l", "p"])
        self.assertEqual(errors, [])
        self.assertEqual(stats["warnings"], [])

    def test_poster_must_be_declared(self):
        films = [{"id": 11, "t": "A", "y": 1990, "l": "en", "p": "/abc.jpg"}]
        errors, _ = self.site(films)
        self.assertTrue(any("fields_published misses ['p']" in e for e in errors))

    def test_bad_poster_values_fail(self):
        bad = ["https://evil.example/x.jpg", "//evil.example/x.jpg", "/../../x.jpg", "/a/b.jpg", "/x.jpg?q=1",
               "/x.svg", "abc.jpg", "/x.jpg\n", "/", "/%2e.jpg", 123, ""]
        for v in bad:
            with self.subTest(v=v):
                shutil.rmtree(self.tmp)
                self.tmp.mkdir()
                films = [{"id": 11, "t": "A", "y": 1990, "l": "en", "p": v}]
                errors, _ = self.site(films, ["id", "t", "y", "l", "p"])
                self.assertTrue(any("poster path 'p'" in e for e in errors), errors)

    def test_poster_null_tolerated(self):
        films = [{"id": 11, "t": "A", "y": 1990, "l": "en", "p": None}]
        errors, _ = self.site(films, ["id", "t", "y", "l", "p"])
        self.assertEqual(errors, [])

    def test_poster_key_still_denied_in_other_spellings(self):
        films = [{"id": 11, "t": "A", "y": 1990, "l": "en", "poster_path": "/abc.jpg"}]
        errors, _ = self.site(films)
        self.assertTrue(any("denied key 'poster_path'" in e for e in errors))

    def test_csp_missing_fails(self):
        errors, _ = self.site(csp=None)
        self.assertTrue(any("no Content-Security-Policy" in e for e in errors))

    def test_csp_current_08_policy_without_tmdb_passes(self):
        # web/index.html before 08's poster change: img-src 'self' data: (subset of the allowed list).
        errors, _ = self.site(csp=GOOD_CSP.replace("https://image.tmdb.org", "data:"))
        self.assertEqual(errors, [])

    def test_csp_broader_img_src_fails(self):
        for src in ["*", "https:", "https://*.tmdb.org", "http://image.tmdb.org", "image.tmdb.org",
                    "https://evil.example", "https://image.tmdb.org.evil.example"]:
            with self.subTest(src=src):
                shutil.rmtree(self.tmp)
                self.tmp.mkdir()
                errors, _ = self.site(csp=GOOD_CSP.replace("https://image.tmdb.org", f"https://image.tmdb.org {src}"))
                self.assertTrue(errors, src)

    def test_csp_owner_policy_passes_and_wsrv_fails_by_default(self):
        # Owner decision 2026-12-23 (second): poster proxy off; img-src 'self' https://image.tmdb.org (data: tolerated).
        errors, stats = self.site(csp=GOOD_CSP.replace("https://image.tmdb.org", "https://image.tmdb.org data:"))
        self.assertEqual(errors, [])
        self.assertEqual(stats["warnings"], [])
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        errors, _ = self.site(csp=GOOD_CSP.replace("https://image.tmdb.org", "https://image.tmdb.org https://wsrv.nl"))
        self.assertTrue(any("names image proxy 'https://wsrv.nl'" in e for e in errors), errors)
        self.assertTrue(any("not in [csp].img_src_allowed" in e for e in errors), errors)

    def test_csp_wsrv_lookalikes_fail(self):
        for src in ["http://wsrv.nl", "wsrv.nl", "https://*.wsrv.nl", "https://images.weserv.nl",
                    "https://wsrv.nl.evil.example", "https://evil.wsrv.nl", "https://wsrv.nl:8443"]:
            with self.subTest(src=src):
                shutil.rmtree(self.tmp)
                self.tmp.mkdir()
                errors, _ = self.site(csp=GOOD_CSP.replace("https://image.tmdb.org",
                                                           f"https://image.tmdb.org https://wsrv.nl {src}"))
                self.assertTrue(errors, src)

    def test_csp_wsrv_outside_img_src_fails(self):
        for d in ["connect-src 'self'", "script-src 'self'", "default-src 'self'"]:
            with self.subTest(d=d):
                shutil.rmtree(self.tmp)
                self.tmp.mkdir()
                errors, _ = self.site(csp=GOOD_CSP.replace(d, d + " https://wsrv.nl"))
                self.assertTrue(any("allows third-party origin 'https://wsrv.nl'" in e for e in errors), errors)

    def test_csp_tmdb_outside_img_src_fails(self):
        errors, _ = self.site(csp=GOOD_CSP.replace("connect-src 'self'", "connect-src 'self' https://image.tmdb.org"))
        self.assertTrue(any("connect-src allows third-party origin" in e for e in errors))

    def test_csp_needs_explicit_img_src_and_self(self):
        errors, _ = self.site(csp="default-src 'self'")
        self.assertTrue(any("no explicit img-src" in e for e in errors))
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        errors, _ = self.site(csp=GOOD_CSP.replace("img-src 'self' ", "img-src "))
        self.assertTrue(any("img-src lacks 'self'" in e for e in errors))

    def test_csp_narrower_tmdb_path_passes(self):
        errors, _ = self.site(csp=GOOD_CSP.replace("https://image.tmdb.org", "https://image.tmdb.org/t/p/"))
        self.assertEqual(errors, [])

    def test_two_csp_tags_fail_and_referrer_warns(self):
        errors, stats = self.site(csp=GOOD_CSP + '"><meta http-equiv="Content-Security-Policy" content="img-src *',
                                  referrer=False)
        self.assertTrue(any("2 CSP meta tags" in e for e in errors))
        self.assertTrue(any("no-referrer" in w for w in stats["warnings"]))

    def test_real_web_index_csp(self):
        """Run the CSP rule on the real web/index.html (08's file; read only). Skipped if absent."""
        page = ROOT / "web" / "index.html"
        if not page.is_file():
            self.skipTest("web/index.html not present")
        errors, warnings = check_site.check_csp(page.read_text(), check_site.effective_csp(CFG), "web/index.html",
                                                required=True, proxy_hosts=CFG["poster_proxy"]["proxy_hosts"])
        self.assertEqual(errors, [], warnings)


def cfg_with(proxy: bool, approved: str = "") -> dict:
    cfg = json.loads(json.dumps(CFG))
    cfg["features"]["poster_proxy"] = proxy
    cfg["features"]["poster_proxy_owner_approved"] = approved
    return cfg


WSRV_CSP = GOOD_CSP.replace("https://image.tmdb.org", "https://image.tmdb.org https://wsrv.nl")
UTIL_OFF = ('// Set POSTER_PROXY_ENABLED = true only after owner approval.\n'
            'export const POSTER_PROXY_ENABLED = false; // owner 2026-12-23\n'
            'export const POSTER_FALLBACK_BASE = "https://wsrv.nl/?url=";\n'
            'if (POSTER_PROXY_ENABLED === true) { load(); }\n')


class PosterProxyTest(unittest.TestCase):
    """[features] poster_proxy (owner 2026-12-23: wsrv.nl fallback off by default; on only after licensing + owner)."""
    setUp, tearDown = CheckSiteTest.setUp, CheckSiteTest.tearDown

    def run_site(self, cfg, csp=GOOD_CSP, files=None, mode="test"):
        shutil.rmtree(self.tmp)
        self.tmp.mkdir()
        web = make_web(self.tmp, csp=csp)
        for rel, text in (files or {}).items():
            (web / rel).parent.mkdir(parents=True, exist_ok=True)
            (web / rel).write_text(text)
        out = self.tmp / "_site"
        r = subprocess.run(["bash", str(HERE / "assemble.sh"), str(web), str(make_build(self.tmp / "b")), str(out),
                            "--noindex"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return check_site.check(out, cfg, mode)

    def test_repo_config_defaults_off(self):
        self.assertIs(CFG["features"]["poster_proxy"], False)
        self.assertNotIn("https://wsrv.nl", CFG["csp"]["img_src_allowed"])
        self.assertEqual(CFG["csp"]["third_party_origins"]["img-src"], ["https://image.tmdb.org"])

    def test_off_clean_site_with_flag_false_passes(self):
        errors, _ = self.run_site(cfg_with(False), files={"js/util.js": UTIL_OFF})
        self.assertEqual(errors, [])

    def test_off_proxy_hosts_in_csp_fail_in_any_directive(self):
        for src in ["https://wsrv.nl", "https://WSRV.NL/", "wsrv.nl", "https://wsrv.nl:443", "https://*.wsrv.nl",
                    "https://evil.wsrv.nl", "https://images.weserv.nl", "https://i0.wp.com", "https://res.cloudinary.com"]:
            for d in ["img-src 'self'", "connect-src 'self'", "default-src 'self'"]:
                with self.subTest(src=src, d=d):
                    errors, _ = self.run_site(cfg_with(False), csp=GOOD_CSP.replace(d, f"{d} {src}"))
                    self.assertTrue(any("names image proxy" in e for e in errors), errors)

    def test_off_lookalike_non_proxy_hosts_still_fail(self):
        for src in ["https://wsrv.nl.evil.example", "https://notwsrv.nl", "https://wsrv.net"]:
            with self.subTest(src=src):
                errors, _ = self.run_site(cfg_with(False), csp=GOOD_CSP.replace("img-src 'self'", f"img-src 'self' {src}"))
                self.assertTrue(any("not in [csp].img_src_allowed" in e for e in errors), errors)

    def test_off_truthy_source_flag_fails(self):
        cases = ["export const POSTER_PROXY_ENABLED = true;", "const POSTER_PROXY_ENABLED=!0;",
                 "export let POSTER_PROXY_ENABLED = false;\nPOSTER_PROXY_ENABLED = 1;",
                 "var POSTER_PROXY_ENABLED; POSTER_PROXY_ENABLED ||= true;", "const c = {POSTER_PROXY_ENABLED: true};",
                 'window["POSTER_PROXY_ENABLED"] = "yes";', "const POSTER_PROXY_ENABLED = Boolean(1);",
                 "const {POSTER_PROXY_ENABLED = true} = cfg;"]
        for src in cases:
            with self.subTest(src=src):
                errors, _ = self.run_site(cfg_with(False), files={"js/util.js": src})
                self.assertTrue(any("POSTER_PROXY_ENABLED set to" in e for e in errors), errors)

    def test_off_truthy_flag_in_html_and_json_fails(self):
        for rel, text in [("extra.html", "<script>window.POSTER_PROXY_ENABLED = true</script>"),
                          ("config.json", '{"POSTER_PROXY_ENABLED": true}')]:
            with self.subTest(rel=rel):
                errors, _ = self.run_site(cfg_with(False), files={rel: text, "js/util.js": UTIL_OFF})
                self.assertTrue(any(e.startswith(rel) and "POSTER_PROXY_ENABLED set to" in e for e in errors), errors)

    def test_off_comments_and_comparisons_ignored(self):
        src = ("/* POSTER_PROXY_ENABLED = true needs approval\n * POSTER_PROXY_ENABLED = true */\n"
               "export const POSTER_PROXY_ENABLED = false;\nif (POSTER_PROXY_ENABLED == true) {}\n"
               "if (POSTER_PROXY_ENABLED !== false) {}\n")
        errors, _ = self.run_site(cfg_with(False), files={"js/util.js": src,
                                                          "x.html": "<!-- POSTER_PROXY_ENABLED = true -->"})
        self.assertEqual(errors, [])

    def test_off_proxy_url_without_flag_fails(self):
        errors, _ = self.run_site(cfg_with(False), files={"js/util.js": 'const B = "https://wsrv.nl/?url=";'})
        self.assertTrue(any("no POSTER_PROXY_ENABLED = false found" in e for e in errors), errors)

    def test_on_allows_wsrv_in_img_src_only(self):
        files = {"js/util.js": "export const POSTER_PROXY_ENABLED = true;"}
        errors, stats = self.run_site(cfg_with(True), csp=WSRV_CSP, files=files)
        self.assertEqual(errors, [])
        self.assertTrue(any("needs owner approval" in w for w in stats["warnings"]))
        errors, _ = self.run_site(cfg_with(True), csp=WSRV_CSP.replace("connect-src 'self'",
                                                                       "connect-src 'self' https://wsrv.nl"))
        self.assertTrue(any("connect-src allows third-party origin 'https://wsrv.nl'" in e for e in errors), errors)

    def test_on_lookalikes_fail(self):
        for src in ["http://wsrv.nl", "wsrv.nl", "https://*.wsrv.nl", "https://images.weserv.nl",
                    "https://wsrv.nl.evil.example", "https://evil.wsrv.nl", "https://wsrv.nl:8443"]:
            with self.subTest(src=src):
                errors, _ = self.run_site(cfg_with(True), csp=WSRV_CSP.replace("https://wsrv.nl", f"https://wsrv.nl {src}"))
                self.assertTrue(errors, src)

    def test_on_public_needs_owner_approval_date(self):
        errors, _ = self.run_site(cfg_with(True), csp=WSRV_CSP, mode="public")
        self.assertTrue(any("poster_proxy_owner_approved" in e for e in errors), errors)
        errors, _ = self.run_site(cfg_with(True, "2027-01-15"), csp=WSRV_CSP, mode="public")
        self.assertFalse(any("poster_proxy_owner_approved" in e for e in errors), errors)

    def test_effective_csp_does_not_mutate_config(self):
        cfg = cfg_with(True)
        check_site.effective_csp(cfg)
        self.assertEqual(cfg["csp"]["img_src_allowed"], CFG["csp"]["img_src_allowed"])


class Schema2Test(unittest.TestCase):
    """Schema 2 (ADR 0005 families under v2/; P2A-07 "What 10 must change")."""
    setUp, tearDown = CheckSiteTest.setUp, CheckSiteTest.tearDown
    assemble, run_check = CheckSiteTest.assemble, CheckSiteTest.run_check
    TITLES = {"id": [11, 12], "t": ["Synthetic A", "Synthetic B"], "ot": [None, "Original B"], "y": [1990, 1991]}

    def test_schema2_with_titles_passes(self):
        site = self.assemble(make_build(self.tmp / "b", schema=2, titles=self.TITLES), make_web(self.tmp))
        errors, stats = self.run_check(site)
        self.assertEqual(errors, [])
        self.assertEqual(stats["data_files"], 7)  # + titles leaf and index
        self.assertTrue((site / "data" / "v2" / "builds").is_dir())

    def test_config_schema_and_titles_allow_list(self):
        self.assertEqual(CFG["deploy"]["supported_schema"], [1, 2])
        self.assertEqual(CFG["fields"]["titles"], ["id", "t", "ot", "y"])

    def test_unsupported_schema_fails(self):
        site = self.assemble(make_build(self.tmp / "b", schema=3), make_web(self.tmp))
        self.assertTrue(any("schema_version 3 not in [1, 2]" in e for e in self.run_check(site)[0]))

    def test_titles_leaf_extra_key_fails(self):
        bad = dict(self.TITLES, x=["overview a", "overview b"])
        site = self.assemble(make_build(self.tmp / "b", schema=2, titles=bad), make_web(self.tmp))
        errors = self.run_check(site)[0]
        self.assertTrue(any("keys not on the titles allow-list in data/v2/titles/00." in e and "'x'" in e
                            for e in errors), errors)

    def test_titles_leaf_denied_key_and_imdb_string_fail(self):
        bad = dict(self.TITLES, poster_path=["/a.jpg", "/b.jpg"], ot=["tt1234567", None])
        site = self.assemble(make_build(self.tmp / "b", schema=2, titles=bad), make_web(self.tmp))
        errors = self.run_check(site)[0]
        self.assertTrue(any("denied key 'poster_path' in data/v2/titles/" in e for e in errors), errors)
        self.assertTrue(any("IMDb-like id in data/v2/titles/" in e for e in errors), errors)

    def test_is_meta_any_version_builds_dir(self):
        for rel in ["v1/builds/x.json", "v2/builds/x.json", "v10/builds/x.json", "v2/titles/index.0123456789abcdef.json"]:
            self.assertTrue(check_site.is_meta_path(rel), rel)
        for rel in ["v2/titles/00.0123456789abcdef.json.gz", "builds/x.json", "vx/builds/x.json",
                    "v2/films/builds/x.json", "v2/films/reindex.json", "xv2/builds/x.json"]:
            self.assertFalse(check_site.is_meta_path(rel), rel)


GOOD_LABELS = {"id": [12, 96], "t": ["Synthetic B", "Synthetic C"], "y": [1991, None], "l": ["hi", "en"],
               "p": ["/abcDEF123.jpg", None], "tr": ["dense", "none"]}
GOOD_POOLLABELS = {"id": [12], "t": ["Synthetic B"], "y": [1991], "l": ["hi"]}
REAL_P2B = ROOT / "data" / "site" / "2026-12-22-1ab339b2-s50000-dirty"   # 07's 50K build, snapshot 2026-12-22
REAL_B2 = ROOT / "data" / "site" / "2026-12-15-8f9d318f-s50000-dirty"    # 07's 50K build with poollabels (B2)


def make_p2b_build(root: Path, labels=None, poollabels=None, bm25_fmt=2, bm25_docs_file=False, bm25_ix_extra=None,
                   cards=False, kinds_drop=(), drop_hash_file=None, synthetic=False, ids_base=0) -> Path:
    """Schema 2, P2B layout (backend.md 2.9): films (mod 84), labels (mod 84), poollabels (mod 21), bm25 format 2
    term shard (no docs file), no cards. Arguments break one rule at a time. Generated data only."""
    bid = "2026-12-22-0000abcd-s3"
    d = root / bid
    labels = GOOD_LABELS if labels is None else labels
    poollabels = GOOD_POOLLABELS if poollabels is None else poollabels
    files: dict[str, bytes] = {}

    def put(kind, stem, payload, suffix):
        name = f"v2/{kind}/{stem}.{h(payload)[:16]}{suffix}"
        files[name] = payload
        return name

    def gzj(obj):
        return gzip.compress(json.dumps(obj).encode(), mtime=0)

    def index(kind, mod, width, sfx, shard_hashes, **extra):
        hs = [None] * mod
        for n, name in shard_hashes.items():
            hs[n] = name.split(".")[1]
        obj = {"kind": kind, "format_version": extra.pop("format_version", 1), "shards": mod,
               "pattern": f"v2/{kind}/{{{'s' * width}}}.{{h16}}{sfx}", **extra, "hashes": hs}
        return put(kind, "index", json.dumps(obj).encode(), ".json")

    films = [{"id": 12 + ids_base, "t": "Synthetic B", "y": 1991, "l": "hi", "tr": "dense", "x": "A test overview."}]
    kinds = {"films": {"format_version": 3, "index": index("films", 84, 2, ".json.gz",
                                                          {12: put("films", "12", gzj(films), ".json.gz")},
                                                          format_version=3, pool_tiers=["dense"])}}
    kinds["labels"] = {"format_version": 1, "index": index(
        "labels", 84, 2, ".json.gz", {12: put("labels", "12", gzj(labels), ".json.gz")},
        columns=["id", "t", "y", "l", "p", "tr"], pool_tiers=["dense"])}
    kinds["poollabels"] = {"format_version": 1, "index": index(
        "poollabels", 21, 2, ".json.gz", {12: put("poollabels", "12", gzj(poollabels), ".json.gz")},
        columns=["id", "t", "y", "l"])}
    shard = put("bm25", "07", gzip.compress(b"SFD1" + bytes(12), mtime=0), ".bin.gz")
    bix = {"format_version": bm25_fmt, "N": 1, "total_dl": 3}
    if bm25_fmt == 2:
        bix["doc_key"] = "tmdb_id"
    if bm25_docs_file or bm25_fmt == 1:
        bix["docs"] = put("bm25", "docs", gzip.compress(b"SFD1" + bytes(12), mtime=0), ".bin.gz")
    bix.update(bm25_ix_extra or {})
    kinds["bm25"] = {"format_version": bm25_fmt, "index": index("bm25", 80, 2, ".bin.gz", {7: shard}, **bix)}
    if cards:
        kinds["cards"] = {"format_version": 1, "file": put("cards", "cards", gzj(GOOD_POOLLABELS), ".json.gz")}
    for k in kinds_drop:
        kinds.pop(k)
    if drop_hash_file:
        files.pop(next(n for n in files if n.startswith(drop_hash_file)))
    listing = [{"path": n, "bytes": len(b), "sha256": h(b)} for n, b in sorted(files.items())]
    audit = json.dumps({"build_id": bid, "files": listing,
                        "totals": {"files": len(listing), "bytes": sum(e["bytes"] for e in listing)}}).encode()
    files[f"v2/builds/{bid}.json"] = audit
    for n, b in files.items():
        (d / n).parent.mkdir(parents=True, exist_ok=True)
        (d / n).write_bytes(b)
    man = {"schema_version": 2, "build_id": bid, "public": False, "synthetic": synthetic,
           "licence_review": {"doc": "docs/architecture/licensing.md", "accepted_by_owner": None},
           "fields_published": ["id", "t", "y", "l", "x", "tr", "p"], "kinds": kinds,
           "audit": {"file": f"v2/builds/{bid}.json", "sha256": h(audit)}}
    (d / "manifest.json").write_text(json.dumps(man))
    return d


class P2BKindsTest(unittest.TestCase):
    """Schema 2, P2B (backend.md 2.9; P2B-07 "What 10 must change" + addendum): labels, poollabels, bm25 format 2,
    no cards. Each negative test breaks one rule of an otherwise passing build."""
    setUp, tearDown = CheckSiteTest.setUp, CheckSiteTest.tearDown
    assemble, run_check = CheckSiteTest.assemble, CheckSiteTest.run_check

    def errs(self, **kw):
        """Build, assemble and check in a fresh sub-directory (several calls per test)."""
        self.n = getattr(self, "n", 0) + 1
        sub = self.tmp / f"c{self.n}"
        sub.mkdir()
        out = sub / "_site"
        r = subprocess.run(["bash", str(HERE / "assemble.sh"), str(make_web(sub)),
                            str(make_p2b_build(sub / "b", **kw)), str(out), "--noindex"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return self.run_check(out)[0]

    def assertErr(self, errors, *parts):
        self.assertTrue(any(all(p in e for p in parts) for e in errors), errors)

    def test_config_allow_lists(self):
        self.assertEqual(CFG["fields"]["labels"], ["id", "t", "y", "l", "p", "tr"])
        self.assertEqual(CFG["fields"]["poollabels"], ["id", "t", "y", "l"])
        self.assertIn("cards", CFG["fields"])  # schema 1 builds stay checkable

    def test_valid_p2b_build_passes(self):
        self.assertEqual(self.errs(), [])

    def test_labels_extra_key_fails(self):
        self.assertErr(self.errs(labels=dict(GOOD_LABELS, ot=["a", "b"])), "keys not on the labels allow-list", "'ot'")

    def test_labels_missing_key_fails(self):
        bad = {k: v for k, v in GOOD_LABELS.items() if k != "tr"}
        self.assertErr(self.errs(labels=bad), "labels shard lacks allow-listed keys ['tr']")

    def test_poollabels_p_or_tr_fails_allow_list(self):
        self.assertErr(self.errs(poollabels=dict(GOOD_POOLLABELS, p=[None])), "keys not on the poollabels allow-list",
                       "'p'")
        self.assertErr(self.errs(poollabels=dict(GOOD_POOLLABELS, tr=["dense"])),
                       "keys not on the poollabels allow-list", "'tr'")

    def test_poollabels_missing_key_fails(self):
        bad = {k: v for k, v in GOOD_POOLLABELS.items() if k != "l"}
        self.assertErr(self.errs(poollabels=bad), "poollabels shard lacks allow-listed keys ['l']")

    def test_unaligned_arrays_fail(self):
        self.assertErr(self.errs(labels=dict(GOOD_LABELS, t=["only one"])), "labels arrays differ in length")
        self.assertErr(self.errs(poollabels=dict(GOOD_POOLLABELS, y=[1991, 1992])), "poollabels arrays differ")

    def test_y_must_be_int_or_null(self):
        self.assertErr(self.errs(labels=dict(GOOD_LABELS, y=["1991", None])), "labels y values must be int or null")
        self.assertErr(self.errs(poollabels=dict(GOOD_POOLLABELS, y=[1991.0])), "poollabels y values")
        self.assertErr(self.errs(poollabels=dict(GOOD_POOLLABELS, y=[True])), "poollabels y values")
        self.assertEqual(self.errs(poollabels=dict(GOOD_POOLLABELS, y=[None])), [])

    def test_labels_bad_poster_paths_fail(self):
        for bad in ["https://evil.example/a.jpg", "/../a.jpg", "/a/b.jpg", "/a.gif", 5, ""]:
            with self.subTest(bad=bad):
                self.assertErr(self.errs(labels=dict(GOOD_LABELS, p=[bad, None])),
                               "poster path 'p' fails [validate].film_p_pattern: id 12")

    def test_labels_ids_types_and_order(self):
        self.assertErr(self.errs(labels=dict(GOOD_LABELS, id=[96, 12])), "labels ids not strictly ascending")
        self.assertErr(self.errs(labels=dict(GOOD_LABELS, id=[12, "96"])), "labels id values must be integers")
        self.assertErr(self.errs(labels=dict(GOOD_LABELS, t=["a", None])), "labels t values must be strings")

    def test_labels_shard_must_be_object_of_arrays(self):
        self.assertErr(self.errs(labels=[{"id": 12, "t": "a", "y": 1, "l": "x", "p": None, "tr": "dense"}]),
                       "labels shard is not a columnar JSON object")
        self.assertErr(self.errs(labels=dict(GOOD_LABELS, t="Synthetic")), "labels columns ['t'] are not arrays")

    def test_bm25_format2_rejects_docs(self):
        self.assertErr(self.errs(bm25_docs_file=True), "bm25 format 2 has no docs file")
        self.assertErr(self.errs(bm25_ix_extra={"doc_key": "doc"}), "bm25 format 2 index needs doc_key = tmdb_id")

    def test_bm25_format1_needs_docs_and_unknown_format_fails(self):
        self.assertEqual(self.errs(bm25_fmt=1, kinds_drop=()), [])  # format 1 with its docs file is valid (2.8)
        self.assertErr(self.errs(bm25_fmt=1, bm25_ix_extra={"docs": "v2/bm25/docs.0000000000000000.bin.gz"}),
                       "bm25 format 1 needs its docs file")
        self.assertErr(self.errs(bm25_fmt=3), "bm25 format_version 3 unknown")

    def test_cards_absent_with_labels(self):
        self.assertErr(self.errs(cards=True), "cards must be absent", "kinds.cards")

    def test_poollabels_needs_labels_and_files_need_kind(self):
        errors = self.errs(kinds_drop=("labels",))
        self.assertErr(errors, "kinds.poollabels without kinds.labels")
        self.assertErr(errors, "labels files present but no manifest.kinds.labels")

    def test_index_hash_without_file_fails(self):
        errors = self.errs(drop_hash_file="v2/poollabels/12.")
        self.assertErr(errors, "poollabels index references 1 missing file(s)", "data/v2/poollabels/12.")

    def test_index_paths_pattern_and_titles_leaves(self):
        self.assertEqual(check_site.index_paths({"pattern": "v2/x/{sss}.{h16}.bin.gz", "hashes": [None, "ab"]}),
                         ["v2/x/001.ab.bin.gz"])
        self.assertEqual(check_site.index_paths({"pattern": "v2/titles/{nn}.{h16}.json.gz",
                                                 "leaves": [["", "cd", 3], ["m", "ef", 2]]}),
                         ["v2/titles/00.cd.json.gz", "v2/titles/01.ef.json.gz"])
        self.assertIsNone(check_site.index_paths({"hashes": ["ab"]}))  # no pattern: not derivable, skipped

    def test_synthetic_labels_null_p_ok_real_p_fails(self):
        nullp = dict(GOOD_LABELS, id=[10**9 + 12, 10**9 + 96], p=[None, None])
        pl = dict(GOOD_POOLLABELS, id=[10**9 + 12])
        errors = self.errs(labels=nullp, poollabels=pl, synthetic=True, ids_base=10**9)
        self.assertEqual([e for e in errors if "synthetic" in e], [])
        errors = self.errs(labels=dict(nullp, p=["/abc.jpg", None]), poollabels=pl, synthetic=True, ids_base=10**9)
        self.assertErr(errors, "synthetic manifest but poster path 'p' present in data/v2/labels/")

    @unittest.skipUnless((REAL_P2B / "manifest.json").is_file(), "local 2026-12-22 50K build not present")
    def test_real_p2b_build_only_dirty_id_fails(self):
        for real in (REAL_P2B, REAL_B2):
            if not (real / "manifest.json").is_file():
                continue
            with self.subTest(build=real.name):
                site = self.tmp / ("site-" + real.name)
                (self.tmp / real.name).mkdir()
                r = subprocess.run(["bash", str(HERE / "assemble.sh"), str(make_web(self.tmp / real.name)), str(real),
                                    str(site), "--noindex"], capture_output=True, text=True)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual(self.run_check(site)[0], [f"build_id missing or dirty: '{real.name}'"])


if __name__ == "__main__":
    unittest.main()
