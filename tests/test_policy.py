import unittest

from stockplan.policy import economic_order_quantity, orderable


class OrderSizeTests(unittest.TestCase):
    def test_textbook_eoq(self):
        # 3650 a year, 20 per order, 2 a year to hold one unit.
        self.assertAlmostEqual(economic_order_quantity(10, 20, 8, 0.25), 270.185, places=3)

    def test_eoq_balances_both_costs(self):
        size = economic_order_quantity(7, 30, 12, 0.2)
        self.assertAlmostEqual(7 * 365 / size * 30, size / 2 * 12 * 0.2)

    def test_zero_holding_cost_rejected(self):
        with self.assertRaises(ValueError):
            economic_order_quantity(7, 30, 12, 0)

    def test_rounds_up_to_packs_and_minimum(self):
        self.assertEqual(orderable(13, 12), 24)
        self.assertEqual(orderable(2, 6, 12), 12)
        self.assertEqual(orderable(2.1), 3)
        self.assertEqual(orderable(12.0000000001, 12), 12)

    def test_nothing_needed_means_no_order(self):
        self.assertEqual(orderable(0, 12, 24), 0)
        self.assertEqual(orderable(-5, 12, 24), 0)


if __name__ == "__main__":
    unittest.main()
