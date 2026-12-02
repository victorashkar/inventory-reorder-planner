import tempfile
import unittest
from pathlib import Path
from datetime import date
from statistics import mean, stdev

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
                         {"items": 3, "sales": 90, "deliveries": 240, "stock": 3,
                          "open_orders": 0, "price_breaks": 1, "suppliers": 4})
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
        with self.assertRaisesRegex(dbm.DataError, "not in items.csv"):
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


class FileFormatTests(Base):
    def test_file_saved_by_excel_is_read(self):
        path = self.folder / "items.csv"
        path.write_bytes(b"\xef\xbb\xbf" + (ITEMS + "A,S,1,2,5,1,1\n").replace(
            "\n", "\r\n").encode())
        self.assertEqual(dbm.load_csv(self.db, "items", path), 1)

    def test_infinite_and_missing_numbers_rejected(self):
        for bad in ("inf", "nan", ""):
            with self.subTest(bad), self.assertRaisesRegex(dbm.DataError, "line 2"):
                self.load("items", ITEMS + f"A,S,1,{bad},5,1,1\n")

    def test_empty_name_rejected(self):
        with self.assertRaisesRegex(dbm.DataError, "a name is empty"):
            self.load("items", ITEMS + " ,S,1,2,5,1,1\n")

    def test_file_with_only_a_header_rejected(self):
        with self.assertRaisesRegex(dbm.DataError, "no rows"):
            self.load("items", ITEMS)


class PlainMessageTests(Base):
    def test_every_rule_is_explained(self):
        self.load("items", ITEMS + "A,S,1,2,5,1,1\n")
        items = {
            "A,S,1,2,5,1,1": "listed twice",
            "B,S,0,2,5,1,1": "unit_cost must be above zero",
            "B,S,3,2,5,1,1": "unit_price is below unit_cost",
            "B,S,1,2,-5,1,1": "order_cost cannot be negative",
            "B,S,1,2,5,0,1": "pack_size must be at least 1",
            "B,S,1,2,5,1,0": "min_order must be at least 1",
            "B,S,1,2,5,1.5,1": "pack_size: '1.5' is not a whole number",
            "B,S,1,2,5,1": "min_order is missing",
        }
        sales = {
            "2024-01-01,A,1,1\n2024-01-01,A,1,1": "already has a row for this date",
            "2024-01-01,A,-1,1": "units cannot be negative",
            "2024-01-01,A,1,2": "in_stock must be 0 or 1",
            "31.01.2024,A,1,1": "date: '31.01.2024' is not a date like 2024-01-31",
        }
        deliveries = {"S,2024-02-02,2024-02-01": "received is before ordered"}
        heads = {"items": ITEMS, "sales": "date,sku,units,in_stock\n",
                 "deliveries": "supplier,ordered,received\n"}
        for table, cases in (("items", items), ("sales", sales),
                             ("deliveries", deliveries)):
            for row, words in cases.items():
                with self.subTest(row), self.assertRaisesRegex(dbm.DataError, words):
                    self.load(table, heads[table] + row + "\n")


class DaysSinceSaleTests(Base):
    def test_counted_to_the_last_day_of_the_file(self):
        self.load("items", ITEMS + "A,S,1,2,5,1,1\nB,S,1,2,5,1,1\nC,S,1,2,5,1,1\n")
        self.load("sales", "date,sku,units,in_stock\n2024-01-01,A,3,1\n2024-01-05,A,0,1\n"
                  "2024-01-10,B,1,1\n2024-01-10,C,0,1\n")
        self.assertEqual(dbm.days_since_sale(self.db), {"A": 9, "B": 0})


class ShelfLifeTests(Base):
    def test_column_may_be_left_out_or_empty(self):
        self.load("items", ITEMS + "A,S,1,2,5,1,1\n")
        self.load("items", ITEMS.strip() + ",shelf_life\nB,S,1,2,5,1,1,\nC,S,1,2,5,1,1,30\n")
        self.assertEqual([item.shelf_life for item in dbm.get_items(self.db)], [None, None, 30])

    def test_bad_shelf_life(self):
        for value, words in (("0", "at least 1 day"), ("ten", "not a whole number")):
            with self.subTest(value), self.assertRaisesRegex(dbm.DataError, words):
                self.load("items", ITEMS.strip() + f",shelf_life\nA,S,1,2,5,1,1,{value}\n")


class StockTests(Base):
    def test_stock_file_is_optional(self):
        write_dataset(self.folder, skus=2, days=30)
        (self.folder / "stock.csv").unlink()
        (self.folder / "open_orders.csv").unlink()
        self.assertNotIn("stock", dbm.load_folder(self.db, self.folder))
        self.assertEqual(dbm.stock_levels(self.db), {})

    def test_levels_per_sku(self):
        self.load("items", ITEMS + "A,S,1,2,5,1,1\nB,S,1,2,5,1,1\n")
        self.load("stock", "sku,on_hand,on_order\nA,12,30\n")
        self.assertEqual(dbm.stock_levels(self.db), {"A": (12, 30)})

    def test_bad_stock_rows_are_explained(self):
        self.load("items", ITEMS + "A,S,1,2,5,1,1\n")
        for row, words in (("A,-1,0", "on_hand cannot"), ("A,1,-2", "on_order cannot"),
                           ("B,1,0", "not in items.csv"), ("A,1,0\nA,1,0", "listed twice")):
            with self.subTest(row), self.assertRaisesRegex(dbm.DataError, words):
                self.load("stock", "sku,on_hand,on_order\n" + row + "\n")


class OpenOrderTests(Base):
    def setUp(self):
        super().setUp()
        write_dataset(self.folder, skus=2, days=30)
        (self.folder / "stock.csv").write_text("sku,on_hand,on_order\nSKU001,5,30\nSKU002,8,0\n")

    def orders(self, text):
        (self.folder / "open_orders.csv").write_text("sku,quantity,due\n" + text)
        return dbm.load_folder(self.db, self.folder)

    def test_open_orders_by_due_date(self):
        self.orders("SKU001,20,2024-02-03\nSKU001,10,2024-01-30\n")
        self.assertEqual(dbm.open_orders(self.db), {"SKU001": [
            (date(2024, 1, 30), 10), (date(2024, 2, 3), 20)]})

    def test_file_is_optional(self):
        (self.folder / "open_orders.csv").unlink()
        self.assertNotIn("open_orders", dbm.load_folder(self.db, self.folder))
        self.assertEqual(dbm.open_orders(self.db), {})

    def test_file_without_rows_means_nothing_on_order(self):
        (self.folder / "stock.csv").write_text("sku,on_hand,on_order\nSKU001,5,0\n")
        self.assertEqual(self.orders("")["open_orders"], 0)

    def test_open_orders_need_the_stock_file(self):
        (self.folder / "stock.csv").unlink()
        with self.assertRaisesRegex(dbm.DataError, "stock.csv says 0"):
            self.orders("SKU001,20,2024-02-03\n")

    def test_must_add_up_to_on_order(self):
        for rows, words in (("SKU001,20,2024-02-03\n", "SKU001 has 20 units on order, "
                             "stock.csv says 30"),
                            ("SKU001,30,2024-02-03\nSKU002,4,2024-02-03\n", "SKU002 has 4"),
                            ("SKU001,30,2024-02-03\nSKU001,0,2024-02-03\n",
                             "quantity must be above zero")):
            self.db.close()
            self.db = dbm.connect()
            with self.subTest(rows), self.assertRaisesRegex(dbm.DataError, words):
                self.orders(rows)


class PriceBreakTests(Base):
    def test_breaks_belong_to_their_item(self):
        self.load("items", ITEMS + "A,S,8,12,20,1,1\nB,S,8,12,20,1,1\n")
        self.load("price_breaks", "sku,min_quantity,unit_cost\nA,500,7.5\nA,100,7.8\n")
        a, b = dbm.get_items(self.db)
        self.assertEqual((a.price_breaks, b.price_breaks), (((100, 7.8), (500, 7.5)), ()))

    def test_bad_breaks_are_explained(self):
        write_dataset(self.folder, skus=2, days=30)
        head = "sku,min_quantity,unit_cost\n"
        for rows, words in (("SKU001,1,1.0", "min_quantity must be above 1"),
                            ("SKU001,50,1.0\nSKU001,50,0.9", "already has a break"),
                            ("SKU001,50,9999", "price break must"),
                            ("GHOST,50,1.0", "not in items.csv")):
            (self.folder / "price_breaks.csv").write_text(head + rows + "\n")
            self.db.close()
            self.db = dbm.connect()
            with self.subTest(rows), self.assertRaisesRegex(dbm.DataError, words):
                dbm.load_folder(self.db, self.folder)


class UnreadableFileTests(Base):
    def test_missing_file_is_named(self):
        with self.assertRaisesRegex(dbm.DataError, "items.csv: the file is missing"):
            dbm.load_folder(self.db, self.folder)

    def test_file_that_is_not_text(self):
        for content in (b"\xff\xfe\x00items", ITEMS.encode() + b"caf\xe9,S,1,2,5,1,1\n"):
            (self.folder / "items.csv").write_bytes(content)
            with self.subTest(content), self.assertRaisesRegex(dbm.DataError, "UTF-8"):
                dbm.load_csv(self.db, "items", self.folder / "items.csv")

    def test_mistyped_year(self):
        write_dataset(self.folder, skus=1, days=30)
        with (self.folder / "sales.csv").open("a") as handle:
            handle.write("0204-01-31,SKU001,3,1\n")
        with self.assertRaisesRegex(dbm.DataError, "mistyped"):
            dbm.load_folder(self.db, self.folder)


if __name__ == "__main__":
    unittest.main()
