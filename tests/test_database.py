"""The queries the planning code reads. Rows are put in with loading.load_csv;
the checks on them are tested in test_loading.py."""

import tempfile
import unittest
from pathlib import Path
from datetime import date
from statistics import mean, stdev

from stockplan import database as dbm
from stockplan import loading

ITEMS = "sku,supplier,unit_cost,unit_price,order_cost,pack_size,min_order\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp.name)
        self.db = dbm.connect()

    def tearDown(self):
        self.db.close()
        self.temp.cleanup()

    def load(self, table, text):
        path = self.folder / f"{table}.csv"
        path.write_text(text)
        return loading.load_csv(self.db, table, path)


class DailySalesTests(Base):
    def test_missing_days_become_zero_from_the_launch_to_the_last_day(self):
        self.load("items", ITEMS + "A,S,1,2,5,1,1\nB,S,1,2,5,1,1\n")
        self.load("sales", "date,sku,units,in_stock\n"
                           "2024-02-28,A,5,1\n2024-03-01,A,0,0\n2024-03-02,B,7,1\n")
        # 2024 is a leap year, so 29 February must appear.
        self.assertEqual(dbm.daily_sales(self.db, "A"),
                         ([5, 0, 0, 0], [True, True, False, True]))
        # B was launched on 2 March; the days before are not zero demand.
        self.assertEqual(dbm.daily_sales(self.db, "B")[0], [7])

    def test_item_without_a_row_has_no_history(self):
        self.load("items", ITEMS + "A,S,1,2,5,1,1\nB,S,1,2,5,1,1\n")
        self.load("sales", "date,sku,units,in_stock\n2024-02-28,A,5,1\n")
        self.assertEqual(dbm.daily_sales(self.db, "B"), ([], []))

    def test_no_sales_at_all(self):
        self.assertEqual(dbm.daily_sales(self.db, "A"), ([], []))


class LeadTimeTests(Base):
    def test_mean_and_sample_std_per_supplier(self):
        self.load("deliveries", "supplier,ordered,received\n"
                                "S,2024-01-01,2024-01-05\nS,2024-01-01,2024-01-07\n"
                                "S,2024-02-27,2024-03-06\nT,2024-01-01,2024-01-10\n")
        found = dbm.lead_times(self.db)
        waits = [4, 6, 8]  # the third crosses 29 February
        self.assertAlmostEqual(found["S"].mean, mean(waits))
        self.assertAlmostEqual(found["S"].std, stdev(waits))
        self.assertEqual((found["T"].mean, found["T"].std, found["T"].samples), (9, 0, 1))


class DaysSinceSaleTests(Base):
    def test_counted_to_the_last_day_of_the_file(self):
        self.load("items", ITEMS + "A,S,1,2,5,1,1\nB,S,1,2,5,1,1\nC,S,1,2,5,1,1\n")
        self.load("sales", "date,sku,units,in_stock\n2024-01-01,A,3,1\n2024-01-05,A,0,1\n"
                  "2024-01-10,B,1,1\n2024-01-10,C,0,1\n")
        self.assertEqual(dbm.days_since_sale(self.db), {"A": 9, "B": 0})


class StoredRowTests(Base):
    def test_stock_levels_per_sku(self):
        self.load("items", ITEMS + "A,S,1,2,5,1,1\nB,S,1,2,5,1,1\n")
        self.load("stock", "sku,on_hand,on_order\nA,12,30\n")
        self.assertEqual(dbm.stock_levels(self.db), {"A": (12, 30)})

    def test_open_orders_by_due_date(self):
        self.load("items", ITEMS + "A,S,1,2,5,1,1\n")
        self.load("open_orders", "sku,quantity,due\nA,20,2024-02-03\nA,10,2024-01-30\n")
        self.assertEqual(dbm.open_orders(self.db), {"A": [
            (date(2024, 1, 30), 10), (date(2024, 2, 3), 20)]})

    def test_price_breaks_belong_to_their_item(self):
        self.load("items", ITEMS + "A,S,8,12,20,1,1\nB,S,8,12,20,1,1\n")
        self.load("price_breaks", "sku,min_quantity,unit_cost\nA,500,7.5\nA,100,7.8\n")
        a, b = dbm.get_items(self.db)
        self.assertEqual((a.price_breaks, b.price_breaks), (((100, 7.8), (500, 7.5)), ()))


if __name__ == "__main__":
    unittest.main()
