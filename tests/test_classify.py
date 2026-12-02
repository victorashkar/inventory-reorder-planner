import unittest

from stockplan import database as dbm
from stockplan.classify import abc_classes, demand_pattern, xyz_class


class AbcTests(unittest.TestCase):
    def classes(self, units):
        db = dbm.connect()
        for sku, count in units.items():
            db.execute("INSERT INTO items VALUES (?, 'S', 1, 1, 5, 1, 1, NULL)", (sku,))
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


class PatternTests(unittest.TestCase):
    def test_interval_and_size_variation_by_hand(self):
        # 8 days, 4 sales: one sale every 2 days. Sizes 2, 2, 4, 4: mean 3,
        # standard deviation 1, so CV squared = 1/9.
        found = demand_pattern([2, 0, 2, 0, 4, 0, 4, 0])
        self.assertAlmostEqual(found.interval, 2)
        self.assertAlmostEqual(found.size_variation, 1 / 9)
        self.assertEqual(found.name, "intermittent")

    def test_the_four_patterns(self):
        self.assertEqual(demand_pattern([5, 6, 5, 4] * 10).name, "smooth")
        self.assertEqual(demand_pattern([1, 1, 1, 30] * 10).name, "erratic")
        self.assertEqual(demand_pattern([0, 0, 5] * 10).name, "intermittent")
        self.assertEqual(demand_pattern([0, 0, 1, 0, 0, 30] * 10).name, "lumpy")

    def test_limits_are_1_32_days_and_0_49(self):
        # 25 sales in 33 days is an interval of exactly 1.32, already infrequent.
        self.assertEqual(demand_pattern([5] * 25 + [0] * 8).name, "intermittent")
        self.assertEqual(demand_pattern([5] * 26 + [0] * 8).name, "smooth")
        # Sizes 3 and 17: mean 10, deviation 7, CV squared exactly 0.49.
        self.assertEqual(demand_pattern([3, 17] * 10).name, "erratic")
        self.assertEqual(demand_pattern([4, 16] * 10).name, "smooth")

    def test_no_sales(self):
        self.assertEqual(demand_pattern([0, 0]).name, "no demand")
        self.assertEqual(demand_pattern([]).name, "no demand")


if __name__ == "__main__":
    unittest.main()
