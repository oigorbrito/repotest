"""Testes das estatísticas externas. Executar em evidence/: python3 -m unittest -v test_stats"""

import unittest

from stats import (
    cluster_bootstrap_rate_ci,
    exact_sign_test_p,
    naive_vs_clustered_ratio,
    paired_cluster_bootstrap_diff,
    tasks_needed_for_paired_difference,
    wilson_interval,
)


class WilsonTest(unittest.TestCase):
    def test_matches_published_values_of_dvagent_report(self):
        # Valores reportados em BENCHMARK-REPORT.md (seção 4.5 e 9).
        lo, hi = wilson_interval(6, 9)
        self.assertAlmostEqual(lo * 100, 35.4, places=1)
        self.assertAlmostEqual(hi * 100, 87.9, places=1)
        lo, hi = wilson_interval(25, 27)
        self.assertAlmostEqual(lo * 100, 76.6, places=1)
        self.assertAlmostEqual(hi * 100, 97.9, places=1)

    def test_no_degeneration_at_extremes(self):
        lo, hi = wilson_interval(27, 27)
        self.assertLess(lo, 1.0)
        self.assertEqual(hi, 1.0)
        lo, _ = wilson_interval(0, 5)
        self.assertAlmostEqual(lo, 0.0, places=12)

    def test_rejects_zero_n(self):
        with self.assertRaises(ValueError):
            wilson_interval(0, 0)


class ClusteredTest(unittest.TestCase):
    def test_cluster_bootstrap_is_deterministic_with_seed(self):
        data = [[1, 1, 0], [1, 1, 1], [1, 0, 0]]
        self.assertEqual(cluster_bootstrap_rate_ci(data, seed=1), cluster_bootstrap_rate_ci(data, seed=1))

    def test_all_ones_gives_degenerate_interval_at_one(self):
        lo, hi = cluster_bootstrap_rate_ci([[1, 1, 1]] * 5, resamples=200, seed=0)
        self.assertEqual((lo, hi), (1.0, 1.0))

    def test_paired_difference_sign_and_zero(self):
        a = [[1, 1, 1], [1, 1, 1]]
        b = [[1, 1, 1], [1, 1, 1]]
        d, lo, hi = paired_cluster_bootstrap_diff(a, b, resamples=200, seed=0)
        self.assertEqual((d, lo, hi), (0.0, 0.0, 0.0))

    def test_paired_requires_same_tasks(self):
        with self.assertRaises(ValueError):
            paired_cluster_bootstrap_diff([[1]], [[1], [0]])


class SignTestTest(unittest.TestCase):
    def test_one_task_cannot_be_significant(self):
        t = [[1, 1, 1], [1, 1, 1]]
        b = [[1, 1, 0], [1, 1, 1]]
        self.assertEqual(exact_sign_test_p(t, b), 1.0)  # 1 vitória, 0 derrotas: p = 2·(1/2)

    def test_eight_of_eight_wins_is_significant(self):
        t = [[1]] * 8
        b = [[0]] * 8
        self.assertLess(exact_sign_test_p(t, b), 0.01)


class PowerTest(unittest.TestCase):
    def test_power_formula_known_case(self):
        # Diferença 0.5 com dp 0.5: n = ((1.96+0.84)·1)^2 ≈ 7.85 → 8
        self.assertEqual(tasks_needed_for_paired_difference(0.5, 0.5), 8)

    def test_zero_effect_has_no_finite_power(self):
        with self.assertRaises(ValueError):
            tasks_needed_for_paired_difference(0.0, 0.1)


if __name__ == "__main__":
    unittest.main()
