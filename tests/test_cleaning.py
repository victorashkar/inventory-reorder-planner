import unittest

from stockplan.cleaning import fill_stockout_days


class CleaningTests(unittest.TestCase):
    def test_in_stock_days_are_never_changed(self):
        units = [3, 0, 5, 9]
        self.assertEqual(fill_stockout_days(units, [True] * 4), units)

    def test_stockout_filled_from_same_weekday(self):
        week = [1, 1, 1, 1, 1, 10, 1]
        units, in_stock = week * 8, [True] * 56
        for day in (26, 27):  # a Saturday and the Sunday after it
            units[day], in_stock[day] = 0, False
        cleaned = fill_stockout_days(units, in_stock)
        self.assertEqual((cleaned[26], cleaned[27]), (10, 1))

    def test_short_history_uses_all_nearby_days(self):
        self.assertEqual(fill_stockout_days([2, 0, 4], [True, False, True])[1], 3)

    def test_distant_days_do_not_count(self):
        units = [100] + [0] * 9 + [4]
        in_stock = [True] + [False] * 9 + [True]
        self.assertEqual(fill_stockout_days(units, in_stock, window=2)[9], 4)
        self.assertEqual(fill_stockout_days(units, in_stock, window=2)[5], 0)

    def test_length_mismatch(self):
        with self.assertRaises(ValueError):
            fill_stockout_days([1, 2], [True])

    def test_units_sold_before_the_shelf_was_empty_are_kept(self):
        # A normal day sells 4. On day 10 nine were sold, then the shelf was empty.
        units, in_stock = [4] * 21, [True] * 21
        units[10], in_stock[10] = 9, False
        self.assertEqual(fill_stockout_days(units, in_stock)[10], 9)
        units[10] = 1
        self.assertEqual(fill_stockout_days(units, in_stock)[10], 4)
