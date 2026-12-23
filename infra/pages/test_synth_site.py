"""Tests for infra/pages/synth_site.py. Owner: 10 devops-security.

    python3 -m unittest infra/pages/test_synth_site.py -v

Uses test_check_site.make_build (generated data) as the reference shape; the real-build test reads the local
proof-slice build only if present and only compares, never copies, its content.
"""
from __future__ import annotations

import gzip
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
import synth_site  # noqa: E402
from test_check_site import make_build, make_web  # noqa: E402

CFG = tomllib.loads((ROOT / "config" / "site.toml").read_text())
REAL = ROOT / "data" / "site" / "2026-12-15-8150f71e-s5000"
REAL50 = ROOT / "data" / "site" / "2026-12-15-d19561ee-s50000-dirty"  # 07's local 50K schema-2 build (P2A-07)
TITLES = {"id": [11, 12], "t": ["Synthetic A", "Synthetic B"], "ot": [None, "Original B"], "y": [1990, 1991]}


def data_files(site: Path) -> dict[str, int]:
    return {p.relative_to(site).as_posix(): p.stat().st_size for p in (site / "data").rglob("*") if p.is_file()}


def build_files(build: Path) -> dict[str, int]:
    """Files of an export dir (data/site/<build_id>), keyed like a site: data/<rel>."""
    return {"data/" + p.relative_to(build).as_posix(): p.stat().st_size for p in build.rglob("*") if p.is_file()}


def per_kind(files: dict[str, int]) -> dict[str, list[int]]:
    out: dict[str, list[int]] = {}
    for rel, size in files.items():
        parts = rel.split("/")
        if len(parts) == 4 and parts[2] != "builds":
            c = out.setdefault(parts[2], [0, 0])
            c[0] += 1
            c[1] += size
    return out


def strings_and_keys(root: Path) -> tuple[set[str], set[str]]:
    strings, keys = [], set()
    for p in root.rglob("*"):
        if p.name.endswith(".json") or p.name.endswith(".json.gz"):
            check_site.walk(check_site.load_json(p), keys, strings)
    return set(strings), keys


def relabel(site: Path) -> None:
    man_p = site / "data" / "manifest.json"
    man = json.loads(man_p.read_text())
    man["synthetic"] = True
    man_p.write_text(json.dumps(man))


class SynthSiteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def synth(self, real: Path, name="out", seed=1, overrides=None) -> Path:
        out = self.tmp / name
        synth_site.build(real, out, overrides or {}, seed, 600)
        return out

    def test_mirror_passes_check_and_keeps_shape(self):
        ref = make_build(self.tmp / "b")
        out = self.synth(ref)
        errors, _ = check_site.check(out, CFG, "test")
        self.assertEqual(errors, [])
        real_k = per_kind(build_files(ref))
        syn_k = per_kind(data_files(out))
        self.assertEqual({k: v[0] for k, v in real_k.items()}, {k: v[0] for k, v in syn_k.items()})

    def test_overrides_scale_counts_and_bytes(self):
        out = self.synth(make_build(self.tmp / "b"), overrides={"films": (40, 400_000), "titles": (5, 50_000)})
        errors, _ = check_site.check(out, CFG, "test")
        self.assertEqual(errors, [])
        k = per_kind(data_files(out))
        self.assertEqual(k["films"][0], 41)  # 40 shards + index
        self.assertEqual(k["titles"][0], 6)
        self.assertAlmostEqual(k["films"][1] / 400_000, 1, delta=0.03)
        self.assertAlmostEqual(k["titles"][1] / 50_000, 1, delta=0.03)

    def test_deterministic_per_seed(self):
        ref = make_build(self.tmp / "b")
        a, b, c = self.synth(ref, "s1a"), self.synth(ref, "s1b"), self.synth(ref, "s2", seed=2)
        self.assertEqual(data_files(a), data_files(b))
        self.assertNotEqual(set(data_files(a)), set(data_files(c)))

    def test_no_poster_paths_ids_outside_tmdb_range(self):
        out = self.synth(make_build(self.tmp / "b"))
        _, keys = strings_and_keys(out)
        self.assertNotIn("p", keys)
        for p in (out / "data" / "v1" / "films").glob("0*.json.gz"):
            for r in json.loads(gzip.decompress(p.read_bytes())):
                self.assertGreaterEqual(r["id"], synth_site.ID_BASE)
                self.assertLessEqual(len(r["x"]), 600)
        man = json.loads((out / "data" / "manifest.json").read_text())
        self.assertIs(man["synthetic"], True)
        self.assertIs(man["public"], False)
        self.assertNotIn("p", man["fields_published"])

    def test_synthetic_ceiling_only_for_synthetic_manifest(self):
        cfg = json.loads(json.dumps(CFG))
        cfg["deploy"]["max_total_bytes_test"] = 1_000
        cfg["deploy"]["max_total_bytes_synthetic"] = 10_000_000
        ref = make_build(self.tmp / "b")
        self.assertEqual(check_site.check(self.synth(ref), cfg, "test")[0], [])
        # The real-shaped build (no synthetic flag) still gets the small test ceiling.
        site = self.tmp / "plain"
        shutil.copytree(self.synth(ref, "again"), site)
        man_p = site / "data" / "manifest.json"
        man = json.loads(man_p.read_text())
        del man["synthetic"]
        man_p.write_text(json.dumps(man))
        self.assertTrue(any("over ceiling 1000" in e for e in check_site.check(site, cfg, "test")[0]))

    def test_relabelled_build_rejected(self):
        """A non-synthetic build (TMDB-range ids, poster paths) marked synthetic fails check_site (00 review)."""
        films = [{"id": 11, "t": "A", "y": 1990, "l": "en", "p": "/abc.jpg"}]
        site = self.tmp / "relabel"
        r = subprocess.run(["bash", str(HERE / "assemble.sh"), str(make_web(self.tmp)),
                            str(make_build(self.tmp / "b", films=films)), str(site), "--noindex"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        before = check_site.check(site, CFG, "test")[0]
        self.assertFalse([e for e in before if "synthetic manifest" in e])  # rule applies only when labelled
        relabel(site)
        errors = check_site.check(site, CFG, "test")[0]
        self.assertTrue(any("below 1000000000" in e for e in errors), errors)
        self.assertTrue(any("poster path 'p'" in e for e in errors), errors)

    @unittest.skipUnless((REAL / "manifest.json").is_file(), "local proof-slice build not present")
    def test_real_s5000_relabelled_synthetic_rejected(self):
        site = self.tmp / "real"
        shutil.copytree(REAL, site / "data")
        (site / "index.html").write_text(synth_site.SHELL_HTML.format(build_id="x"))
        (site / "robots.txt").write_text("User-agent: *\nDisallow: /\n")
        relabel(site)
        errors = check_site.check(site, CFG, "test")[0]
        self.assertTrue(any("below 1000000000" in e and "v1/films/" in e for e in errors))
        self.assertTrue(any("below 1000000000" in e and "v1/cards/" in e for e in errors))
        self.assertTrue(any("poster path 'p'" in e for e in errors))

    def test_refuses_existing_output(self):
        ref = make_build(self.tmp / "b")
        (self.tmp / "exists").mkdir()
        self.assertEqual(synth_site.main([str(ref), str(self.tmp / "exists")]), 2)

    @unittest.skipUnless((REAL / "manifest.json").is_file(), "local proof-slice build not present")
    def test_real_build_shape_without_real_content(self):
        out = self.synth(REAL)
        errors, _ = check_site.check(out, CFG, "test")
        self.assertEqual(errors, [])
        real_files = build_files(REAL)
        syn_files = data_files(out)
        rk, sk = per_kind(real_files), per_kind(syn_files)
        self.assertEqual({k: v[0] for k, v in rk.items()}, {k: v[0] for k, v in sk.items()})
        for k in rk:
            self.assertAlmostEqual(sk[k][1] / rk[k][1], 1, delta=0.03, msg=k)
        # No real shard name (content hash) reused, no real title or overview string present.
        hashed = lambda files: {n.rsplit("/", 1)[1] for n in files if not n.endswith("/manifest.json")}  # noqa: E731
        self.assertEqual(hashed(real_files) & hashed(syn_files), set())
        # TMDB-derived strings: titles, overviews, names in the real films and cards shards (not index metadata).
        real_strings = set()
        for kind in ("films", "cards"):
            for p in (REAL / "v1" / kind).glob("*.json.gz"):
                check_site.walk(check_site.load_json(p), set(), lst := [])
                real_strings |= set(lst)
        self.assertGreater(len(real_strings), 5000)
        syn_strings, keys = strings_and_keys(out)
        real_text = {s for s in real_strings if len(s) >= 4}
        self.assertEqual(real_text & syn_strings, set())
        self.assertNotIn("p", keys)


    # --- Schema 2 (v2/ prefix, titles family), --single, --web (P2A-10 wave 2) ---------------------------------
    def test_schema2_prefix_and_titles_columnar(self):
        out = self.synth(make_build(self.tmp / "b", schema=2, titles=TITLES))
        self.assertEqual(check_site.check(out, CFG, "test")[0], [])
        man = json.loads((out / "data" / "manifest.json").read_text())
        self.assertEqual(man["schema_version"], 2)
        self.assertTrue(man["audit"]["file"].startswith("v2/builds/"))
        self.assertEqual({r.split("/")[1] for r in data_files(out) if r != "data/manifest.json"}, {"v2"})
        leaf = next((out / "data" / "v2" / "titles").glob("00.*.json.gz"))
        cols = json.loads(gzip.decompress(leaf.read_bytes()))
        self.assertEqual(set(cols), {"id", "t", "ot", "y"})
        self.assertTrue(all(i >= synth_site.ID_BASE for i in cols["id"]))

    def test_single_sets_non_shard_size(self):
        out = self.synth(make_build(self.tmp / "b"), overrides={"films": (10, 100_000)})
        base = per_kind(data_files(out))["cards"][1]
        out2 = self.tmp / "big"
        synth_site.build(make_build(self.tmp / "b2"), out2, {}, 1, 600, {"cards/cards": 200_000})
        self.assertEqual(check_site.check(out2, CFG, "test")[0], [])
        self.assertLess(base, 2_000)
        self.assertAlmostEqual(per_kind(data_files(out2))["cards"][1] / 200_000, 1, delta=0.03)
        with self.assertRaises(SystemExit):
            synth_site.build(make_build(self.tmp / "b3"), self.tmp / "bad", {}, 1, 600, {"cards/nope": 10})

    def test_web_assembly_passes_check(self):
        web = make_web(self.tmp)
        out = self.tmp / "site_web"
        r = synth_site.main([str(make_build(self.tmp / "b", schema=2, titles=TITLES)), str(out),
                             "--web", str(web), "--check", str(ROOT / "config" / "site.toml")])
        self.assertEqual(r, 0)
        self.assertEqual((out / "app.js").read_text(), "console.log(1)")  # web/ copied by assemble.sh
        self.assertEqual((out / "index.html").read_bytes(), (web / "index.html").read_bytes())
        self.assertIn("Disallow: /", (out / "robots.txt").read_text())
        self.assertEqual([p.name for p in self.tmp.iterdir() if p.name.startswith(".synth-")], [])  # temp removed

    @unittest.skipUnless((REAL50 / "manifest.json").is_file(), "local 50K build not present")
    def test_real_50k_shape_without_real_content(self):
        out = self.synth(REAL50)
        self.assertEqual(check_site.check(out, CFG, "test")[0], [])
        rk, sk = per_kind(build_files(REAL50)), per_kind(data_files(out))
        self.assertEqual({k: v[0] for k, v in rk.items()}, {k: v[0] for k, v in sk.items()})
        for k in rk:
            self.assertAlmostEqual(sk[k][1] / rk[k][1], 1, delta=0.03, msg=k)
        real_strings = set()
        for kind in ("films", "cards", "titles"):
            for p in (REAL50 / "v2" / kind).glob("*.json.gz"):
                check_site.walk(check_site.load_json(p), set(), lst := [])
                real_strings |= {x for x in lst if len(x) >= 4}
        syn_strings, keys = strings_and_keys(out)
        self.assertGreater(len(real_strings), 50_000)
        self.assertEqual(real_strings & syn_strings, set())
        self.assertNotIn("p", keys)

    @unittest.skipUnless((REAL50 / "manifest.json").is_file(), "local 50K build absent")
    def test_faithful_reader_formats(self):
        """F6 (P2A-09): ids in their id mod N shard, format_version on every kind, real binary and title formats."""
        sys.path.insert(0, str(ROOT / "src"))
        from storyforensics.export import binfmt, titles as tix  # noqa: PLC0415
        out = self.tmp / "faithful"
        s = synth_site.build_faithful(REAL50, out, {}, 3, CFG["deploy"]["max_overview_chars"])
        self.assertEqual(check_site.check(out, CFG, "test")[0], [])
        data = out / "data"
        man = json.loads((data / "manifest.json").read_text())
        self.assertTrue(all("format_version" in v for v in man["kinds"].values()))
        fix = json.loads((data / man["kinds"]["films"]["index"]).read_text())
        pool = set()
        for i, h in enumerate(fix["hashes"]):
            recs = json.loads(gzip.decompress((data / f"v2/films/{i:02d}.{h}.json.gz").read_bytes()))
            self.assertTrue(recs and all(r["id"] % fix["shards"] == i and r["id"] >= 10**9 for r in recs))
            pool |= {r["id"] for r in recs if r["tr"] in fix["pool_tiers"]}
        self.assertEqual(len(pool), s["pool"])
        nix = json.loads((data / man["kinds"]["neighbours"]["index"]).read_text())
        lists = {}
        for i, h in enumerate(nix["hashes"]):
            if h:
                part = binfmt.read_neighbours(gzip.decompress((data / f"v2/neighbours/{i:02d}.{h}.bin.gz").read_bytes()))
                self.assertTrue(all(t % nix["shards"] == i for t in part))
                lists.update(part)
        self.assertEqual(set(lists), pool)
        self.assertTrue(all(len(v) == 50 and {n for n, _, _ in v} <= pool for v in lists.values()))
        bix = json.loads((data / man["kinds"]["bm25"]["index"]).read_text())
        docs = binfmt.read_bm25_docs(gzip.decompress((data / bix["docs"]).read_bytes()))
        self.assertEqual(len(docs), bix["N"])
        tix_obj = json.loads((data / man["kinds"]["titles"]["index"]).read_text())
        self.assertEqual((tix_obj["leaf_rule"], tix_obj["norm"]), (tix.LEAF_RULE, tix.NORM_VERSION))
        n = sum(r[2] for r in tix_obj["leaves"])  # a film with two keys in two leaves counts twice
        self.assertTrue(n == tix_obj["entries"] and n >= s["films"] == tix_obj["films"])


if __name__ == "__main__":
    unittest.main()
