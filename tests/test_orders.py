import io
import unittest

from stockplan.models import Item
from stockplan.orders import by_urgency, propose, write_csv
from stockplan.planner import Plan
from stockplan.policy import FixedQuantity, OrderUpTo

ITEM = Item("A", "S", unit_cost=5, unit_price=9, order_cost=20, pack_size=12)
# 10 a day, 8 days to deliver, reorder at 100, 48 at a time.
PLAN = Plan("smoothing", 10.0, 10.0, FixedQuantity(100, 48))


def at(on_hand, on_order=0, plan=PLAN):
    return propose(ITEM, plan, 8, on_hand, on_order)


class ProposalTests(unittest.TestCase):
    def test_nothing_to_order_above_the_reorder_point(self):
        found = at(101)
        self.assertEqual((found.status, found.quantity), ("wait", 0))
        self.assertAlmostEqual(found.days_left, 10.1)

    def test_order_at_the_reorder_point(self):
        found = at(100)
        self.assertEqual((found.status, found.quantity, found.value), ("order", 48, 240))

    def test_open_orders_count(self):
        self.assertEqual(at(41, 60).status, "wait")
        self.assertEqual(at(40, 60).status, "order")

    def test_late_when_the_shelf_is_empty_before_delivery(self):
        # 8 days * 10 = 80 units are needed until an order placed today arrives.
        self.assertEqual(at(80).status, "order")
        self.assertEqual(at(79).status, "late")
        self.assertEqual(at(0).quantity, 144)  # three lots of 48 to pass 100

    def test_more_than_a_year_of_stock_is_excess(self):
        self.assertEqual(at(3650).status, "wait")
        self.assertEqual(at(3651).status, "excess")

    def test_order_up_to_rule_fills_to_the_target_in_packs(self):
        found = at(50, plan=Plan("smoothing", 10.0, 10.0, OrderUpTo(140, 7)))
        self.assertEqual((found.level, found.quantity), (140, 96))

    def test_item_without_demand_is_not_ordered(self):
        found = at(0, plan=Plan("none", 0.0, 0.0, FixedQuantity(-1.0, 1)))
        self.assertEqual((found.status, found.quantity, found.level, found.days_left),
                         ("no demand", 0, 0, None))

    def test_most_urgent_first(self):
        found = by_urgency([at(5000), at(101), at(60), at(100), at(20)])
        self.assertEqual([(p.status, p.on_hand) for p in found],
                         [("late", 20), ("late", 60), ("order", 100), ("wait", 101),
                          ("excess", 5000)])

    def test_csv(self):
        out = io.StringIO()
        write_csv([at(100)], out)
        self.assertEqual(out.getvalue().splitlines()[1], "A,S,order,100,0,100,48,240")


if __name__ == "__main__":
    unittest.main()
