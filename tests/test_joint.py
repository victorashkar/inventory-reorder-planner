import unittest

from stockplan.joint import add_to_joint_orders, extra_holding
from stockplan.models import Item
from stockplan.orders import Proposal
from stockplan.planner import Plan
from stockplan.policy import FixedQuantity, OrderUpTo

DUE = Proposal(Item("DUE", "S", 10, 15, 20), 0, 0, 40.0, 60, 0.0, "late")
# 5 a day, reorder at 50, 100 at a time, 10.00 a unit.
PLAN = Plan("smoothing", 5.0, 10.0, FixedQuantity(50, 100))


def waiting(position, supplier="S"):
    return Proposal(Item("SOON", supplier, 10, 15, 20), position, 0, 50.0, 0,
                    position / 5, "wait")


def joint(soon, delivery_cost, plan=PLAN):
    found = add_to_joint_orders([DUE, soon], {"DUE": PLAN, "SOON": plan},
                                {"S": delivery_cost, "T": delivery_cost}, 0.25)
    return found[1].status, found[1].quantity


class JointOrderTests(unittest.TestCase):
    def test_extra_holding_by_hand(self):
        # 80 is 30 units, 6 days, above the reorder level: 100 x 10 x 0.25 x 6 / 365.
        self.assertAlmostEqual(extra_holding(waiting(80), PLAN, 0.25), 4.11, places=2)

    def test_added_when_cheaper_than_a_delivery(self):
        self.assertEqual(joint(waiting(80), 5), ("add", 100))
        self.assertEqual(joint(waiting(80), 4), ("wait", 0))

    def test_not_more_than_two_weeks_ahead(self):
        self.assertEqual(joint(waiting(50 + 5 * 14), 1000), ("add", 100))
        self.assertEqual(joint(waiting(50 + 5 * 14.2), 1000), ("wait", 0))

    def test_only_for_a_supplier_with_an_order_today(self):
        self.assertEqual(joint(waiting(80, supplier="T"), 1000), ("wait", 0))

    def test_supplier_without_a_delivery_cost(self):
        found = add_to_joint_orders([DUE, waiting(80)], {"DUE": PLAN, "SOON": PLAN}, {}, 0.25)
        self.assertEqual(found[1].status, "wait")

    def test_order_up_to_rule_is_left_alone(self):
        self.assertEqual(joint(waiting(80), 1000, Plan("smoothing", 5.0, 10.0, OrderUpTo(90, 7))),
                         ("wait", 0))


if __name__ == "__main__":
    unittest.main()
