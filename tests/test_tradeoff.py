import unittest
from dataclasses import replace

from stockplan.planner import POLICIES
from stockplan.safety_stock import normal_loss
from stockplan.tradeoff import LEVELS, cheapest, exchange_curve
from tests.test_planner import ITEM, noisy, situation


class ExchangeCurveTests(unittest.TestCase):
    def test_one_item_by_formula(self):
        now = situation(noisy(), holding_rate=0.5)
        plan = POLICIES["forecast_error"](now)
        (point,) = exchange_curve([now], [0.975])
        safety = 1.95996 * plan.spread
        self.assertAlmostEqual(point.stock_value, safety * 5, places=2)
        self.assertAlmostEqual(point.holding_cost, safety * 5 * 0.5, places=2)
        cycles = plan.daily_demand * 365 / plan.rule.quantity
        short = plan.spread * normal_loss(1.95996)
        self.assertAlmostEqual(point.lost_margin, short * 4 * cycles, places=2)
        self.assertEqual(point.cost, point.holding_cost + point.lost_margin)

    def test_two_equal_items_cost_twice_as_much(self):
        now = situation(noisy())
        one, two = exchange_curve([now], [0.95])[0], exchange_curve([now, now], [0.95])[0]
        self.assertAlmostEqual(two.stock_value, 2 * one.stock_value)
        self.assertAlmostEqual(two.lost_margin, 2 * one.lost_margin)

    def test_more_service_needs_more_stock_and_each_step_costs_more(self):
        points = exchange_curve([situation(noisy())], [0.90, 0.92, 0.94, 0.96, 0.98])
        values = [point.stock_value for point in points]
        steps = [after - before for before, after in zip(values, values[1:])]
        self.assertGreater(min(steps), 0)
        self.assertEqual(steps, sorted(steps))
        lost = [point.lost_margin for point in points]
        self.assertEqual(lost, sorted(lost, reverse=True))

    def test_cheapest_point_agrees_with_the_cost_formula(self):
        now = situation(noisy(), item=replace(ITEM, unit_cost=20, unit_price=24))
        levels = [level / 1000 for level in range(700, 999)]
        best = cheapest(exchange_curve([now], levels))
        # The curve leaves out leftover stock, so it is close to the formula, not equal.
        self.assertAlmostEqual(best.service, POLICIES["cost_balance"](now).service, delta=0.02)

    def test_certain_or_unsold_items_need_nothing(self):
        for now in (situation([10] * 400, lead_days=(9, 9)), situation([0] * 400)):
            (point,) = exchange_curve([now], [0.95])
            self.assertEqual((point.stock_value, point.lost_margin), (0, 0))

    def test_default_levels_are_evenly_spaced(self):
        steps = {round(after - before, 9) for before, after in zip(LEVELS, LEVELS[1:])}
        self.assertEqual(steps, {0.01})


if __name__ == "__main__":
    unittest.main()
