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


def make_build(root: Path, films=None, public=False, extra_key=None) -> Path:
    """Write a minimal ADR 0003-style export into root/<build_id>/ and return that dir."""
    bid = "2026-12-15-0000abcd-s3"
    d = root / bid
    films = films or [{"id": 11, "t": "Synthetic A", "y": 1990, "l": "en", "x": "A test overview."},
                      {"id": 12, "t": "Synthetic B", "y": 1991, "l": "hi"}]
    if extra_key:
        films[0][extra_key] = "x"
    files = {}

    def put(kind: str, stem: str, payload: bytes, suffix: str):
        name = f"v1/{kind}/{stem}.{h(payload)[:16]}{suffix}"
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
    listing = [{"path": n, "bytes": len(b), "sha256": h(b)} for n, b in sorted(files.items())]
    audit = json.dumps({"build_id": bid, "files": listing,
                        "totals": {"files": len(listing), "bytes": sum(e["bytes"] for e in listing)}}).encode()
    files[f"v1/builds/{bid}.json"] = audit
    for n, b in files.items():
        (d / n).parent.mkdir(parents=True, exist_ok=True)
        (d / n).write_bytes(b)
    man = {"schema_version": 1, "build_id": bid, "public": public,
           "licence_review": {"doc": "docs/architecture/licensing.md", "accepted_by_owner": None},
           "fields_published": ["id", "t", "y", "l", "x"],
           "kinds": {"cards": {"file": cards_name}, "films": {"index": idx_name}},
           "audit": {"file": f"v1/builds/{bid}.json", "sha256": h(audit)}}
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
        errors, warnings = check_site.check_csp(page.read_text(), CFG["csp"], "web/index.html", required=True)
        self.assertEqual(errors, [], warnings)


if __name__ == "__main__":
    unittest.main()
