"""Unit tests for select_e1_sample.allocate and the stratum helpers (02).
Run: PYTHONDONTWRITEBYTECODE=1 python -I pipelines/corpus/p2a/test_allocate.py"""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from select_e1_sample import allocate, decade, ov_band  # noqa: E402


class T(unittest.TestCase):
    def test_sums_to_budget_and_proportional(self):
        cells = {("a",): 600, ("b",): 300, ("c",): 100}
        a = allocate(cells, {}, 100)
        self.assertEqual(a, {("a",): 60, ("b",): 30, ("c",): 10})

    def test_forced_reduces_fill(self):
        cells = {("a",): 600, ("b",): 300, ("c",): 100}
        a = allocate(cells, {("a",): 20}, 100)
        self.assertEqual(sum(a.values()), 80)
        self.assertEqual(a[("a",)], 40)

    def test_forced_over_target_clipped(self):
        cells = {("a",): 50, ("b",): 950}
        a = allocate(cells, {("a",): 20}, 100)  # target a = 5, already 20
        self.assertEqual(a[("a",)], 0)
        self.assertEqual(a[("b",)], 80)

    def test_largest_remainder_deterministic(self):
        cells = {("a",): 1, ("b",): 1, ("c",): 1}
        a = allocate(cells, {}, 2)
        self.assertEqual(sum(a.values()), 2)
        self.assertEqual(a, allocate(dict(reversed(list(cells.items()))), {}, 2))
        self.assertTrue(all(v <= 1 for v in a.values()))

    def test_never_exceeds_free(self):
        cells = {("a",): 3, ("b",): 3}
        a = allocate(cells, {("a",): 3}, 6)
        self.assertEqual(a, {("a",): 0, ("b",): 3})
        with self.assertRaises(SystemExit):
            allocate(cells, {}, 7)

    def test_bands(self):
        self.assertEqual([ov_band(n) for n in (0, 1, 39, 40, 149, 150, 299, 300)],
                         ["none", "lt40", "lt40", "40_149", "40_149", "150_299", "150_299", "300p"])
        self.assertEqual([decade(y) for y in (None, 1899, 1900, 2019, 2020, 2090)],
                         ["none", "lt1900", "1900s", "2010s", "2020s+", "2020s+"])


if __name__ == "__main__":
    unittest.main()
