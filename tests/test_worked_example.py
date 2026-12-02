"""The numbers of docs/WORKED_EXAMPLE.md."""

import unittest
from dataclasses import replace
from statistics import mean, stdev

from stockplan import safety_stock as ss
from stockplan.discounts import options
from stockplan.models import Item
from stockplan.orders import propose
from stockplan.planner import Plan
from stockplan.policy import FixedQuantity, economic_order_quantity, orderable

ITEM = Item("EXAMPLE", "S", unit_cost=8, unit_price=12, order_cost=20, pack_size=12)
DELIVERIES = [7, 8, 9, 10, 11]


class WorkedExample(unittest.TestCase):
    spread = ss.add_lead_time_risk(24, 10, stdev(DELIVERIES))

    def test_lead_time_and_risk(self):
        self.assertEqual(mean(DELIVERIES), 9)
        self.assertAlmostEqual(stdev(DELIVERIES), 1.58, places=2)
        self.assertAlmostEqual(self.spread, 28.74, places=2)

    def test_order_size(self):
        eoq = economic_order_quantity(10, 20, 8, 0.25)
        self.assertAlmostEqual(eoq, 270.2, places=1)
        self.assertEqual(orderable(eoq, 12), 276)

    def test_three_safety_stocks(self):
        self.assertAlmostEqual(ss.for_cycle_service(self.spread, 0.95), 47.3, places=1)
        self.assertAlmostEqual(ss.normal_loss(0) * self.spread, 11.5, places=1)
        self.assertEqual(ss.for_fill_rate(self.spread, 276, 0.95), 0)
        service = ss.service_from_costs(276, 3650, ITEM.unit_margin, 2)
        self.assertAlmostEqual(service, 0.964, places=3)
        self.assertAlmostEqual(ss.for_cycle_service(self.spread, service), 51.6, places=1)

    def test_quantity_discount(self):
        cheaper = replace(ITEM, price_breaks=((500, 7.8),))
        found = options(cheaper, 10, 0.25, 900)
        self.assertEqual([(o.quantity, round(o.yearly_cost, 2)) for o in found],
                         [(276, 29740.49), (504, 29106.24)])
        self.assertAlmostEqual(economic_order_quantity(10, 20, 7.8, 0.25), 273.6, places=1)

    def test_what_to_do_today(self):
        safety = ss.for_cycle_service(self.spread, 0.95)
        plan = Plan("smoothing", 10.0, safety, FixedQuantity(100 + safety, 276))
        self.assertAlmostEqual(plan.rule.reorder_point, 147.3, places=1)
        for on_hand, on_order, status, quantity in (
                (160, 0, "wait", 0), (90, 100, "wait", 0), (120, 0, "order", 276),
                (80, 0, "late", 276)):
            found = propose(ITEM, plan, 9, on_hand, on_order)
            self.assertEqual((found.status, found.quantity), (status, quantity))


if __name__ == "__main__":
    unittest.main()
