import unittest

from stockplan import database as dbm
from stockplan.classify import abc_classes, xyz_class


class AbcTests(unittest.TestCase):
    def classes(self, units):
        db = dbm.connect()
        for sku, count in units.items():
            db.execute("INSERT INTO items VALUES (?, 'S', 1, 1, 5, 1, 1)", (sku,))
            if count:
                db.execute("INSERT INTO sales VALUES (?, '2024-01-01', ?, 1)", (sku, count))
        result = {sku: label for sku, _, label in abc_classes(db)}
        db.close()
        return result

    def test_cut_at_80_and_95_percent(self):
        self.assertEqual(self.classes({"P": 80, "Q": 15, "R": 5}),
                         {"P": "A", "Q": "B", "R": "C"})

    def test_single_dominant_item_is_still_a(self):
        self.assertEqual(self.classes({"P": 99, "Q": 1}), {"P": "A", "Q": "C"})

    def test_item_that_never_sold_is_c(self):
        self.assertEqual(self.classes({"P": 10, "Q": 0})["Q"], "C")

    def test_ties_are_cut_the_same_way_every_time(self):
        labels = self.classes({name: 10 for name in "PQRST"})
        self.assertEqual("".join(labels[n] for n in "PQRST"), "AAAAB")


class XyzTests(unittest.TestCase):
    def test_weekend_peak_is_not_erratic(self):
        self.assertEqual(xyz_class([0, 0, 0, 0, 0, 20, 20] * 10), "X")

    def test_one_busy_week_in_ten_is_erratic(self):
        self.assertEqual(xyz_class(([0] * 63 + [5] * 7) * 3), "Z")

    def test_no_demand_or_under_a_week(self):
        self.assertEqual(xyz_class([0] * 70), "Z")
        self.assertEqual(xyz_class([5, 5]), "Z")

    def test_newest_days_count_and_the_oldest_part_week_is_left_out(self):
        # Three leftover days at the start sell 500; the whole weeks sell 7 each.
        self.assertEqual(xyz_class([500] * 3 + [1] * 70), "X")
        # The newest week sells a hundred times the usual.
        self.assertEqual(xyz_class([1] * 72 + [100] * 7), "Z")


if __name__ == "__main__":
    unittest.main()
