"""Unit tests for the snapshot helpers in pipelines/corpus/p1s/select_sample.py (02).
The snapshot must come from the source's _meta table, the flag work db must be keyed by it, and a work db built from
another snapshot must be detected. Uses throwaway sqlite files in a temp dir (never the real source).
Run: PYTHONDONTWRITEBYTECODE=1 python -I pipelines/corpus/p2a/test_snapshot.py"""
import hashlib, json, sqlite3, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "p1s"))
from select_sample import FLAGS_SQL, ROOT, check_flags_fp, default_work, source_fp, source_meta  # noqa: E402


def fake_source(path, snapshot, films):
    con = sqlite3.connect(path)
    con.execute("create table _meta(key text primary key, value text)")
    con.executemany("insert into _meta values (?, ?)", [("snapshot", snapshot), ("built_utc", snapshot + "T00:00:00Z"),
                                                       ("films", str(films))])
    con.commit()
    con.close()


def fake_work(path, fp):
    con = sqlite3.connect(path)
    con.execute("create table p1s_meta(k text primary key, v text)")
    con.execute("insert into p1s_meta values('fp', ?)", (json.dumps(fp, sort_keys=True),))
    con.commit()
    con.close()


class T(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        self.old, self.new = self.d / "old.sqlite", self.d / "new.sqlite"
        fake_source(self.old, "2026-12-15", 10)
        fake_source(self.new, "2026-12-22", 12)

    def test_snapshot_read_from_meta(self):
        self.assertEqual(source_meta(self.new)["snapshot"], "2026-12-22")
        self.assertEqual(source_fp(self.old)["snapshot"], "2026-12-15")
        self.assertEqual(source_fp(self.new)["films"], 12)

    def test_fp_keys_frozen(self):
        # build ids and flag-db reuse depend on this exact key set; the path is recorded separately
        self.assertEqual(sorted(source_fp(self.new)), ["built_utc", "films", "mtime", "size", "snapshot"])

    def test_work_db_keyed_by_snapshot(self):
        self.assertEqual(default_work(self.old), ROOT / "data/work/pool_flags-2026-12-15.db")
        self.assertEqual(default_work(self.new), ROOT / "data/work/pool_flags-2026-12-22.db")

    def test_mixed_snapshot_detected(self):
        sql = hashlib.sha256(FLAGS_SQL.read_text().encode()).hexdigest()
        w = self.d / "work.db"
        fake_work(w, dict(source_fp(self.old), sql_sha256=sql))
        self.assertTrue(check_flags_fp(w, self.old)[0])
        self.assertFalse(check_flags_fp(w, self.new)[0])

    def test_changed_sql_detected(self):
        w = self.d / "work2.db"
        fake_work(w, dict(source_fp(self.old), sql_sha256="0" * 64))
        self.assertFalse(check_flags_fp(w, self.old)[0])


if __name__ == "__main__":
    unittest.main()
