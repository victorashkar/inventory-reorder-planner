import unittest

from stockplan.budget import within_budget
from stockplan.models import Item
from stockplan.orders import Proposal


def proposal(quantity, unit_cost=10.0, pack_size=1, min_order=1, breaks=(), level=20.0):
    """Nothing on hand; `level` is the reorder level."""
    item = Item("A", "S", unit_cost, unit_cost * 2, 20, pack_size, min_order, breaks)
    return Proposal(item, 0, 0, level, quantity, 1.0, "order")


def funded(money, *proposals):
    return [f.quantity for f in within_budget(list(proposals), money)]


class BudgetTests(unittest.TestCase):
    def test_enough_money_pays_everything(self):
        self.assertEqual(funded(1000, proposal(40), proposal(60)), [40, 60])

    def test_most_urgent_first_and_the_last_is_cut(self):
        # 400 + 300 leaves 300 of the 1,000: 30 of the 50 units.
        self.assertEqual(funded(1000, proposal(40), proposal(30), proposal(50)), [40, 30, 30])

    def test_cut_to_whole_packs(self):
        # 250 pays for 25 units, two packs of 12 are 240.
        found = within_budget([proposal(48, pack_size=12)], 250)[0]
        self.assertEqual((found.quantity, found.value, found.cut), (24, 240, True))

    def test_postponed_when_the_minimum_does_not_fit(self):
        self.assertEqual(funded(250, proposal(48, pack_size=12, min_order=36)), [0])

    def test_cut_order_must_lift_the_position_above_the_reorder_level(self):
        # 300 pays for 30 units; 30 lifts a position of 0 above 29.5, not above 30.
        self.assertEqual(funded(300, proposal(50, level=29.5)), [30])
        self.assertEqual(funded(300, proposal(50, level=30)), [0])

    def test_later_smaller_order_can_still_fit(self):
        self.assertEqual(funded(100, proposal(48, pack_size=12, min_order=48), proposal(5)),
                         [0, 5])

    def test_a_break_can_make_more_units_fit(self):
        # 100 units at 9.00 = 900 fit, although 91 at the list price would not.
        self.assertEqual(funded(900, proposal(120, breaks=((100, 9.0),))), [100])

    def test_no_money(self):
        self.assertEqual(funded(0, proposal(40)), [0])
        with self.assertRaisesRegex(ValueError, "negative"):
            within_budget([], -1)

    def test_a_budget_that_is_not_a_number_is_refused(self):
        # float("nan") passes "money < 0" and then fails every "value <= money",
        # so every order was quietly postponed against a budget of nan.
        for money in (float("nan"), float("inf")):
            with self.assertRaisesRegex(ValueError, "budget must be a number"):
                within_budget([proposal(40)], money)


if __name__ == "__main__":
    unittest.main()
