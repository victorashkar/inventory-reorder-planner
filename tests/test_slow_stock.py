import unittest
from dataclasses import replace

from stockplan.models import Item
from stockplan.planner import Plan
from stockplan.policy import FixedQuantity, OrderUpTo
from stockplan.slow_stock import health, most_held, worst_first

ITEM = Item("A", "S", unit_cost=4, unit_price=6, order_cost=20)
# 2 a day, reorder at 30, 60 at a time: the position never goes above 90.
PLAN = Plan("smoothing", 2.0, 6.0, FixedQuantity(30, 60))


class HealthTests(unittest.TestCase):
    def test_most_the_rule_holds(self):
        self.assertEqual(most_held(PLAN), 90)
        self.assertEqual(most_held(Plan("smoothing", 2.0, 6.0, OrderUpTo(70, 7))), 70)
        self.assertEqual(most_held(Plan("none", 0.0, 0.0, FixedQuantity(-1.0, 1))), 1)

    def test_fine(self):
        found = health(ITEM, PLAN, 80, 10, 1)
        self.assertEqual((found.label, found.excess, found.cover, found.value),
                         ("fine", 0, 40, 320))

    def test_excess_above_the_rule(self):
        # 400 on hand and 50 on order: 360 above 90, worth 1,440; 200 days of cover.
        found = health(ITEM, PLAN, 400, 50, 1)
        self.assertEqual((found.label, found.excess, found.excess_value, found.cover),
                         ("slow", 360, 1440, 200))

    def test_dead_when_nothing_sold_for_90_days(self):
        self.assertEqual(health(ITEM, PLAN, 5, 0, 90).label, "dead")
        self.assertEqual(health(ITEM, PLAN, 5, 0, 89).label, "fine")
        self.assertEqual(health(ITEM, PLAN, 5, 0, None).label, "dead")
        self.assertEqual(health(ITEM, PLAN, 0, 0, None).label, "fine")

    def test_spoiling_beyond_the_shelf_life(self):
        # 2 a day for 30 days sells 60 of the 80.
        found = health(replace(ITEM, shelf_life=30), PLAN, 80, 0, 1)
        self.assertEqual((found.label, found.spoiling), ("spoiling", 20))

    def test_worst_first(self):
        found = worst_first([health(ITEM, PLAN, 80, 0, 1), health(ITEM, PLAN, 400, 0, 1),
                             health(ITEM, PLAN, 5, 0, 100), health(ITEM, PLAN, 900, 0, 1)])
        self.assertEqual([(h.label, h.on_hand) for h in found],
                         [("dead", 5), ("slow", 900), ("slow", 400), ("fine", 80)])


if __name__ == "__main__":
    unittest.main()
