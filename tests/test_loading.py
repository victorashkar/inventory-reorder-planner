"""Loading CSV files: each value converted, each row checked, and every refusal
named by file, line and column."""

import unittest

from stockplan import database as dbm
from stockplan import loading
from stockplan.synthetic import write_dataset
from tests.test_database import ITEMS, Base


class LoadTests(Base):
    def test_loads_a_whole_generated_folder(self):
        write_dataset(self.folder, skus=3, days=30)
        self.assertEqual(loading.load_folder(self.db, self.folder),
                         {"items": 3, "sales": 90, "deliveries": 240, "stock": 3,
                          "open_orders": 0, "price_breaks": 1, "suppliers": 4})
        self.assertEqual([i.sku for i in dbm.get_items(self.db)],
                         ["SKU001", "SKU002", "SKU003"])

    def test_missing_column_is_named(self):
        with self.assertRaisesRegex(loading.DataError, "min_order"):
            self.load("items", "sku,supplier,unit_cost,unit_price,order_cost,pack_size\n")

    def test_error_gives_file_and_line(self):
        with self.assertRaisesRegex(loading.DataError, "items.csv line 3"):
            self.load("items", ITEMS + "A,S,1,2,5,1,1\nB,S,abc,2,5,1,1\n")

    def test_bad_row_undoes_the_whole_file(self):
        with self.assertRaises(loading.DataError):
            self.load("items", ITEMS + "A,S,1,2,5,1,1\nB,S,3,2,5,1,1\n")
        self.assertEqual(dbm.get_items(self.db), [])

    def test_sales_for_unknown_sku_rejected(self):
        with self.assertRaisesRegex(loading.DataError, "not in items.csv"):
            self.load("sales", "date,sku,units,in_stock\n2024-01-01,GHOST,1,1\n")

    def test_duplicate_day_negative_units_and_bad_date_rejected(self):
        self.load("items", ITEMS + "A,S,1,2,5,1,1\n")
        head = "date,sku,units,in_stock\n2024-01-01,A,1,1\n"
        for bad in ("2024-01-01,A,4,1", "2024-01-02,A,-4,1", "01/02/2024,A,4,1",
                    "2024-01-02,A"):
            with self.subTest(bad), self.assertRaises(loading.DataError):
                self.load("sales", head + bad + "\n")

    def test_delivery_cannot_arrive_before_it_was_ordered(self):
        with self.assertRaises(loading.DataError):
            self.load("deliveries", "supplier,ordered,received\nS,2024-02-02,2024-02-01\n")


class FileFormatTests(Base):
    def test_file_saved_by_excel_is_read(self):
        path = self.folder / "items.csv"
        path.write_bytes(b"\xef\xbb\xbf" + (ITEMS + "A,S,1,2,5,1,1\n").replace(
            "\n", "\r\n").encode())
        self.assertEqual(loading.load_csv(self.db, "items", path), 1)

    def test_infinite_and_missing_numbers_rejected(self):
        for bad in ("inf", "nan", ""):
            with self.subTest(bad), self.assertRaisesRegex(loading.DataError, "line 2"):
                self.load("items", ITEMS + f"A,S,1,{bad},5,1,1\n")

    def test_empty_name_rejected(self):
        with self.assertRaisesRegex(loading.DataError, "a name is empty"):
            self.load("items", ITEMS + " ,S,1,2,5,1,1\n")

    def test_file_with_only_a_header_rejected(self):
        with self.assertRaisesRegex(loading.DataError, "no rows"):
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
                with self.subTest(row), self.assertRaisesRegex(loading.DataError, words):
                    self.load(table, heads[table] + row + "\n")


class ShelfLifeTests(Base):
    def test_column_may_be_left_out_or_empty(self):
        self.load("items", ITEMS + "A,S,1,2,5,1,1\n")
        self.load("items", ITEMS.strip() + ",shelf_life\nB,S,1,2,5,1,1,\nC,S,1,2,5,1,1,30\n")
        self.assertEqual([item.shelf_life for item in dbm.get_items(self.db)], [None, None, 30])

    def test_bad_shelf_life(self):
        for value, words in (("0", "at least 1 day"), ("ten", "not a whole number")):
            with self.subTest(value), self.assertRaisesRegex(loading.DataError, words):
                self.load("items", ITEMS.strip() + f",shelf_life\nA,S,1,2,5,1,1,{value}\n")


class StockTests(Base):
    def test_stock_file_is_optional(self):
        write_dataset(self.folder, skus=2, days=30)
        (self.folder / "stock.csv").unlink()
        (self.folder / "open_orders.csv").unlink()
        self.assertNotIn("stock", loading.load_folder(self.db, self.folder))
        self.assertEqual(dbm.stock_levels(self.db), {})

    def test_bad_stock_rows_are_explained(self):
        self.load("items", ITEMS + "A,S,1,2,5,1,1\n")
        for row, words in (("A,-1,0", "on_hand cannot"), ("A,1,-2", "on_order cannot"),
                           ("B,1,0", "not in items.csv"), ("A,1,0\nA,1,0", "listed twice")):
            with self.subTest(row), self.assertRaisesRegex(loading.DataError, words):
                self.load("stock", "sku,on_hand,on_order\n" + row + "\n")


class OpenOrderTests(Base):
    def setUp(self):
        super().setUp()
        write_dataset(self.folder, skus=2, days=30)
        (self.folder / "stock.csv").write_text("sku,on_hand,on_order\nSKU001,5,30\nSKU002,8,0\n")

    def orders(self, text):
        (self.folder / "open_orders.csv").write_text("sku,quantity,due\n" + text)
        return loading.load_folder(self.db, self.folder)

    def test_file_is_optional(self):
        (self.folder / "open_orders.csv").unlink()
        self.assertNotIn("open_orders", loading.load_folder(self.db, self.folder))
        self.assertEqual(dbm.open_orders(self.db), {})

    def test_file_without_rows_means_nothing_on_order(self):
        (self.folder / "stock.csv").write_text("sku,on_hand,on_order\nSKU001,5,0\n")
        self.assertEqual(self.orders("")["open_orders"], 0)

    def test_open_orders_need_the_stock_file(self):
        (self.folder / "stock.csv").unlink()
        with self.assertRaisesRegex(loading.DataError, "stock.csv says 0"):
            self.orders("SKU001,20,2024-02-03\n")

    def test_must_add_up_to_on_order(self):
        for rows, words in (("SKU001,20,2024-02-03\n", "SKU001 has 20 units on order, "
                             "stock.csv says 30"),
                            ("SKU001,30,2024-02-03\nSKU002,4,2024-02-03\n", "SKU002 has 4"),
                            ("SKU001,30,2024-02-03\nSKU001,0,2024-02-03\n",
                             "quantity must be above zero")):
            self.db.close()
            self.db = dbm.connect()
            with self.subTest(rows), self.assertRaisesRegex(loading.DataError, words):
                self.orders(rows)


class PriceBreakTests(Base):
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
            with self.subTest(rows), self.assertRaisesRegex(loading.DataError, words):
                loading.load_folder(self.db, self.folder)


class UnreadableFileTests(Base):
    def test_missing_file_is_named(self):
        with self.assertRaisesRegex(loading.DataError, "items.csv: the file is missing"):
            loading.load_folder(self.db, self.folder)

    def test_file_that_is_not_text(self):
        for content in (b"\xff\xfe\x00items", ITEMS.encode() + b"caf\xe9,S,1,2,5,1,1\n"):
            (self.folder / "items.csv").write_bytes(content)
            with self.subTest(content), self.assertRaisesRegex(loading.DataError, "UTF-8"):
                loading.load_csv(self.db, "items", self.folder / "items.csv")

    def test_mistyped_year(self):
        write_dataset(self.folder, skus=1, days=30)
        with (self.folder / "sales.csv").open("a") as handle:
            handle.write("0204-01-31,SKU001,3,1\n")
        with self.assertRaisesRegex(loading.DataError, "mistyped"):
            loading.load_folder(self.db, self.folder)


class ConvertRowTests(unittest.TestCase):
    """One row at a time, without a database; values worked out by hand."""

    def test_values_come_in_table_order_whatever_the_file_order(self):
        row = {"in_stock": "0", "units": "4", "sku": " A ", "date": "2024-02-29"}
        self.assertEqual(loading.convert_row("sales", row, "sales.csv line 2"),
                         ["2024-02-29", "A", 4, 0])

    def test_left_out_shelf_life_is_empty(self):
        row = {"sku": "A", "supplier": "S", "unit_cost": "1.5", "unit_price": "2",
               "order_cost": "5", "pack_size": "6", "min_order": "12"}
        self.assertEqual(loading.convert_row("items", row, "items.csv line 2"),
                         ["A", "S", 1.5, 2.0, 5.0, 6, 12, None])

    def test_short_row_and_bad_value_name_the_place_and_column(self):
        short = {"supplier": "S", "ordered": "2024-01-01", "received": None}
        with self.assertRaisesRegex(loading.DataError,
                                    r"^deliveries.csv line 7: received is missing$"):
            loading.convert_row("deliveries", short, "deliveries.csv line 7")
        bad = {"sku": "A", "on_hand": "3.0", "on_order": "0"}
        with self.assertRaisesRegex(loading.DataError,
                                    r"^stock.csv line 4, on_hand: '3.0' is not a whole number$"):
            loading.convert_row("stock", bad, "stock.csv line 4")


if __name__ == "__main__":
    unittest.main()
