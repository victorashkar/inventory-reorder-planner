import unittest

from stockplan.discounts import best_option, options, yearly_cost
from stockplan.models import Item


def item(*breaks):
    return Item("E", "S", unit_cost=8, unit_price=12, order_cost=20, pack_size=12,
                price_breaks=breaks)


class YearlyCostTests(unittest.TestCase):
    def test_by_hand(self):
        # 3650 x 8 = 29,200 to buy; 3650 / 276 orders x 20 = 264.49; 138 held x 2 = 276.
        self.assertAlmostEqual(yearly_cost(3650, 276, 8, 20, 0.25), 29740.49, places=2)


class BreakTests(unittest.TestCase):
    """10 a day, 20 per order, 25% a year to hold; the list price gives 276 (EOQ 270.2)."""

    def test_without_breaks_the_eoq_in_packs(self):
        self.assertEqual(best_option(item(), 10, 0.25, 900).quantity, 276)

    def test_break_worth_taking(self):
        # EOQ at 7.80 is 273.6, below the break, so 500, in packs 504.
        # 3650 x 7.8 + 3650 / 504 x 20 + 252 x 1.95 = 28,470 + 144.84 + 491.40.
        found = options(item((500, 7.8)), 10, 0.25, 900)
        self.assertEqual([(o.quantity, o.unit_cost) for o in found], [(276, 8), (504, 7.8)])
        self.assertAlmostEqual(found[1].yearly_cost, 29106.24, places=2)
        self.assertEqual(best_option(item((500, 7.8)), 10, 0.25, 900).quantity, 504)

    def test_break_not_worth_taking(self):
        # 2,004 units save 0.01 each, 36.50 a year, but holding them costs about 2,000.
        self.assertEqual(best_option(item((2000, 7.99)), 10, 0.25, 3000).quantity, 276)

    def test_break_beyond_the_limit_is_ignored(self):
        self.assertEqual(len(options(item((500, 7.0)), 10, 0.25, 400)), 1)

    def test_rounding_to_packs_can_reach_a_break(self):
        found = options(item((270, 7.9)), 10, 0.25, 900)[0]
        self.assertEqual((found.quantity, found.unit_cost), (276, 7.9))

    def test_list_price_is_offered_even_for_tiny_demand(self):
        self.assertEqual(best_option(item((24, 7)), 0.001, 0.25, 0.09).quantity, 12)


class PriceListTests(unittest.TestCase):
    def test_price_of_the_biggest_break_reached(self):
        priced = item((100, 7.5), (50, 7.8))
        self.assertEqual([priced.price_for(q) for q in (1, 49, 50, 99, 100, 5000)],
                         [8, 8, 7.8, 7.8, 7.5, 7.5])

    def test_breaks_must_get_cheaper(self):
        for breaks in (((50, 8.0),), ((50, 7.5), (100, 7.8)), ((1, 7.0),), ((50, 0.0),)):
            with self.subTest(breaks), self.assertRaisesRegex(ValueError, "price break"):
                item(*breaks)


if __name__ == "__main__":
    unittest.main()
