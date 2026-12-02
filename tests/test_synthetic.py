import csv
import random
import tempfile
import unittest
from pathlib import Path
from statistics import mean, pstdev

from stockplan.synthetic import (PATTERNS, SUPPLIERS, WEEKDAY_SHAPE, expected_demand,
                                 make_demand, make_lead_time, poisson, write_dataset)


class DrawTests(unittest.TestCase):
    def test_poisson_mean_matches_in_both_branches(self):
        rng = random.Random(1)
        for target in (0.5, 8, 120):
            draws = [poisson(rng, target) for _ in range(5000)]
            self.assertAlmostEqual(mean(draws) / target, 1, delta=0.06)

    def test_weekday_shape_keeps_the_average(self):
        self.assertAlmostEqual(mean(WEEKDAY_SHAPE), 1.0)

    def test_steady_demand_is_bumpier_than_poisson(self):
        demand = make_demand(random.Random(2), "steady", 20, 4000)
        self.assertGreater(pstdev(demand) ** 2, 1.5 * mean(demand))

    def test_intermittent_demand_is_mostly_zero(self):
        demand = make_demand(random.Random(3), "intermittent", 2, 2000)
        self.assertGreater(demand.count(0) / len(demand), 0.75)

    def test_fading_demand_halves_every_60_days_in_the_second_year(self):
        self.assertEqual(expected_demand("fading", 2, 300, 0.5), 2)
        self.assertEqual(expected_demand("fading", 2, 455, 0.5), 2)
        self.assertAlmostEqual(expected_demand("fading", 2, 575, 0.5), 0.5)
        demand = make_demand(random.Random(6), "fading", 2, 900)
        self.assertGreater(sum(demand[:365]), 10 * sum(demand[-200:]))

    def test_unknown_pattern_is_rejected(self):
        with self.assertRaises(ValueError):
            make_demand(random.Random(1), "nonsense", 2, 5)

    def test_lead_times_match_supplier_average(self):
        rng = random.Random(4)
        for supplier, (average, _) in SUPPLIERS.items():
            draws = [make_lead_time(rng, supplier) for _ in range(3000)]
            self.assertAlmostEqual(mean(draws) / average, 1, delta=0.05)
            self.assertGreaterEqual(min(draws), 1)


class DatasetTests(unittest.TestCase):
    def test_same_seed_gives_identical_files(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            write_dataset(a, skus=5, days=90, seed=11)
            write_dataset(b, skus=5, days=90, seed=11)
            for name in ("items", "sales", "true_demand", "deliveries"):
                self.assertEqual((Path(a) / f"{name}.csv").read_bytes(),
                                 (Path(b) / f"{name}.csv").read_bytes())

    def test_sales_equal_true_demand_unless_out_of_stock(self):
        with tempfile.TemporaryDirectory() as folder:
            write_dataset(folder, skus=len(PATTERNS) * 2, days=200, seed=5)
            with open(Path(folder) / "sales.csv") as handle:
                sales = list(csv.DictReader(handle))
            with open(Path(folder) / "true_demand.csv") as handle:
                truth = list(csv.DictReader(handle))
        self.assertEqual(len(sales), len(truth))
        self.assertTrue(any(row["in_stock"] == "0" for row in sales))
        for seen, wanted in zip(sales, truth):
            expected = wanted["units"] if seen["in_stock"] == "1" else "0"
            self.assertEqual(seen["units"], expected)


if __name__ == "__main__":
    unittest.main()
