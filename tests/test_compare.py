import unittest
from dataclasses import replace

from stockplan.compare import biggest_changes, summarize
from stockplan.plan_table import PlanRow
from stockplan.planner import Plan
from stockplan.policy import FixedQuantity, OrderUpTo
from tests.test_planner import ITEM, situation

NOW = situation([10] * 100)  # unit cost 5, 20 per order


def row(safety, rule, sku="A", daily=10.0):
    now = replace(NOW, item=replace(ITEM, sku=sku))
    return PlanRow(now, Plan("smoothing", daily, safety, rule), "A", "X", "smooth", 0.0)


class SummaryTests(unittest.TestCase):
    def test_by_hand(self):
        # Safety 40 x 5 = 200; half of 365 units x 5 = 912.50; holding 25% of 1,112.50.
        # 3,650 a year / 365 = 10 orders of 20.
        found = summarize([row(40, FixedQuantity(140, 365))], 0.25)
        self.assertEqual((found.safety_value, found.cycle_value), (200, 912.5))
        self.assertAlmostEqual(found.holding_cost, 278.125)
        self.assertEqual((found.orders, found.ordering_cost), (10, 200))
        self.assertAlmostEqual(found.cost, 478.125)

    def test_order_up_to_orders_once_a_review(self):
        found = summarize([row(0, OrderUpTo(170, 7))], 0.25)
        self.assertAlmostEqual(found.orders, 365 / 7)

    def test_items_without_demand_cost_nothing(self):
        found = summarize([row(0, FixedQuantity(-1, 1), daily=0.0)], 0.25)
        self.assertEqual(found.cost, 0)


class ChangeTests(unittest.TestCase):
    def test_biggest_first_unchanged_left_out(self):
        before = [row(10, FixedQuantity(100, 50), "A"), row(10, FixedQuantity(100, 50), "B"),
                  row(10, FixedQuantity(100, 50), "C")]
        after = [row(30, FixedQuantity(120, 50), "A"), row(10, FixedQuantity(100, 50), "B"),
                 row(0, FixedQuantity(90, 50), "C")]
        found = biggest_changes(before, after)
        self.assertEqual([(c.sku, c.level_before, c.level_after, c.safety_value_change)
                          for c in found], [("A", 100, 120, 100), ("C", 100, 90, -50)])


if __name__ == "__main__":
    unittest.main()
