import tempfile
import unittest
from pathlib import Path

from stockplan import database as dbm
from stockplan.synthetic import write_dataset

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
        return dbm.load_csv(self.db, table, path)


class LoadTests(Base):
    def test_loads_a_whole_generated_folder(self):
        write_dataset(self.folder, skus=3, days=30)
        self.assertEqual(dbm.load_folder(self.db, self.folder),
                         {"items": 3, "sales": 90, "deliveries": 240})
        self.assertEqual([i.sku for i in dbm.get_items(self.db)],
                         ["SKU001", "SKU002", "SKU003"])

    def test_missing_column_is_named(self):
        with self.assertRaisesRegex(dbm.DataError, "min_order"):
            self.load("items", "sku,supplier,unit_cost,unit_price,order_cost,pack_size\n")

    def test_error_gives_file_and_line(self):
        with self.assertRaisesRegex(dbm.DataError, "items.csv line 3"):
            self.load("items", ITEMS + "A,S,1,2,5,1,1\nB,S,abc,2,5,1,1\n")

    def test_bad_row_undoes_the_whole_file(self):
        with self.assertRaises(dbm.DataError):
            self.load("items", ITEMS + "A,S,1,2,5,1,1\nB,S,3,2,5,1,1\n")
        self.assertEqual(dbm.get_items(self.db), [])

    def test_sales_for_unknown_sku_rejected(self):
        with self.assertRaisesRegex(dbm.DataError, "FOREIGN KEY"):
            self.load("sales", "date,sku,units,in_stock\n2024-01-01,GHOST,1,1\n")

    def test_duplicate_day_negative_units_and_bad_date_rejected(self):
        self.load("items", ITEMS + "A,S,1,2,5,1,1\n")
        head = "date,sku,units,in_stock\n2024-01-01,A,1,1\n"
        for bad in ("2024-01-01,A,4,1", "2024-01-02,A,-4,1", "01/02/2024,A,4,1",
                    "2024-01-02,A"):
            with self.subTest(bad), self.assertRaises(dbm.DataError):
                self.load("sales", head + bad + "\n")

    def test_delivery_cannot_arrive_before_it_was_ordered(self):
        with self.assertRaises(dbm.DataError):
            self.load("deliveries", "supplier,ordered,received\nS,2024-02-02,2024-02-01\n")


class DailySalesTests(Base):
    def test_missing_days_become_zero_and_calendars_line_up(self):
        self.load("items", ITEMS + "A,S,1,2,5,1,1\nB,S,1,2,5,1,1\n")
        self.load("sales", "date,sku,units,in_stock\n"
                           "2024-02-28,A,5,1\n2024-03-01,A,0,0\n2024-03-02,B,7,1\n")
        # 2024 is a leap year, so 29 February must appear.
        self.assertEqual(dbm.daily_sales(self.db, "A"),
                         ([5, 0, 0, 0], [True, True, False, True]))
        self.assertEqual(dbm.daily_sales(self.db, "B")[0], [0, 0, 0, 7])

    def test_no_sales_at_all(self):
        self.assertEqual(dbm.daily_sales(self.db, "A"), ([], []))


if __name__ == "__main__":
    unittest.main()
