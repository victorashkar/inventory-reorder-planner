import math
import random
import unittest

from stockplan import safety_stock as ss


class CycleServiceTests(unittest.TestCase):
    def test_textbook_values(self):
        self.assertAlmostEqual(ss.for_cycle_service(10, 0.95), 16.449, places=3)
        self.assertAlmostEqual(ss.for_cycle_service(10, 0.99), 23.263, places=3)

    def test_half_service_needs_none(self):
        self.assertEqual(ss.for_cycle_service(10, 0.5), 0)

    def test_never_negative(self):
        self.assertEqual(ss.for_cycle_service(10, 0.2), 0)

    def test_impossible_service_rejected(self):
        for value in (0, 1, 1.2, -0.1):
            with self.subTest(value), self.assertRaises(ValueError):
                ss.for_cycle_service(10, value)


class SpreadTests(unittest.TestCase):
    def test_four_days_double_the_daily_spread(self):
        self.assertEqual(ss.spread_from_daily(5, 4), 10)

    def test_risks_combine_like_a_right_triangle(self):
        self.assertEqual(ss.add_lead_time_risk(3, 2, 2), 5)

    def test_formula_matches_random_lead_times(self):
        """Draw demand over a random lead time and compare with the formula."""
        rng = random.Random(8)
        totals = []
        for _ in range(8000):
            days = max(1, round(rng.gauss(10, 2)))
            totals.append(sum(rng.gauss(20, 6) for _ in range(days)))
        average = sum(totals) / len(totals)
        actual = math.sqrt(sum((t - average) ** 2 for t in totals) / len(totals))
        formula = ss.add_lead_time_risk(ss.spread_from_daily(6, 10), 20, 2)
        self.assertAlmostEqual(actual / formula, 1, delta=0.04)


class FillRateTests(unittest.TestCase):
    def test_loss_function_table_values(self):
        for z, expected in ((0, 0.3989), (1, 0.0833), (2, 0.0085)):
            self.assertAlmostEqual(ss.normal_loss(z), expected, places=4)

    def test_result_meets_the_target_exactly(self):
        safety = ss.for_fill_rate(30, 100, 0.98)
        self.assertAlmostEqual(30 * ss.normal_loss(safety / 30), 0.02 * 100, places=6)

    def test_bigger_orders_need_less_safety_stock(self):
        self.assertLess(ss.for_fill_rate(30, 200, 0.98), ss.for_fill_rate(30, 50, 0.98))

    def test_huge_order_or_no_uncertainty_needs_none(self):
        self.assertEqual(ss.for_fill_rate(30, 5000, 0.95), 0)
        self.assertEqual(ss.for_fill_rate(0, 10, 0.95), 0)

    def test_zero_order_rejected(self):
        with self.assertRaises(ValueError):
            ss.for_fill_rate(30, 0, 0.95)


if __name__ == "__main__":
    unittest.main()
