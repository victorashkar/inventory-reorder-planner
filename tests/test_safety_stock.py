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


class EmpiricalTests(unittest.TestCase):
    def test_constant_demand_and_lead_time(self):
        self.assertEqual(ss.empirical_reorder_point([3] * 50, [5], 1, 0.95), 18)

    def test_agrees_with_the_formula_when_demand_is_normal(self):
        rng = random.Random(3)
        demand = [rng.gauss(50, 10) for _ in range(4000)]
        formula = 50 * 9 + ss.for_cycle_service(ss.spread_from_daily(10, 9), 0.95)
        found = ss.empirical_reorder_point(demand, [8], 1, 0.95, draws=8000)
        self.assertAlmostEqual(found / formula, 1, delta=0.02)

    def test_rare_big_orders_are_seen(self):
        # One day in ten sells 40. Two such days never fall in a 5-day window, so
        # the true answer is 40.
        demand = ([0] * 9 + [40]) * 30
        self.assertEqual(ss.empirical_reorder_point(demand, [4], 1, 0.95), 40)

    def test_period_longer_than_history(self):
        self.assertEqual(ss.empirical_reorder_point([2] * 5, [30], 1, 0.9), 10)

    def test_same_seed_same_answer(self):
        rng = random.Random(1)
        demand = [rng.randrange(20) for _ in range(300)]
        args = (demand, [3, 5, 9], 1, 0.9)
        self.assertEqual(ss.empirical_reorder_point(*args), ss.empirical_reorder_point(*args))

    def test_no_history(self):
        with self.assertRaises(ValueError):
            ss.empirical_reorder_point([], [3], 1, 0.9)


class ServiceFromCostsTests(unittest.TestCase):
    def test_by_hand(self):
        # Holding 2 * 100 = 200 against 5 * 360 = 1800 of margin: 1 - 200 / 2000.
        self.assertAlmostEqual(ss.service_from_costs(100, 360, 5, 2), 0.9)

    def test_direction_of_every_input(self):
        base = ss.service_from_costs(100, 360, 5, 2)
        self.assertLess(ss.service_from_costs(200, 360, 5, 2), base)  # fewer chances
        self.assertGreater(ss.service_from_costs(100, 720, 5, 2), base)
        self.assertGreater(ss.service_from_costs(100, 360, 9, 2), base)
        self.assertLess(ss.service_from_costs(100, 360, 5, 4), base)

    def test_matches_the_cheapest_safety_stock_found_by_trying_all(self):
        """Yearly cost = holding the safety stock and what is left over in each
        cycle, plus margin lost in each cycle, with normal demand."""
        spread, size, yearly, margin, hold = 30, 200, 3650, 2.0, 5.0

        def cost(safety):
            short = spread * ss.normal_loss(safety / spread)
            return hold * (safety + short) + margin * short * yearly / size

        cheapest = min(range(0, 151), key=cost)
        service = ss.service_from_costs(size, yearly, margin, hold)
        self.assertAlmostEqual(ss.for_cycle_service(spread, service), cheapest, delta=0.5)

    def test_free_holding_and_no_demand_rejected(self):
        for bad in ((0, 1, 1, 1), (1, 0, 1, 1), (1, 1, -1, 1), (1, 1, 1, 0)):
            with self.subTest(bad), self.assertRaises(ValueError):
                ss.service_from_costs(*bad)


if __name__ == "__main__":
    unittest.main()
