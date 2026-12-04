"""The real-sales extract: reading the workbook, cleaning by hand-checked rules, and the
packaged files. Runs offline; the download is never needed."""

import contextlib
import csv
import io
import tempfile
import unittest
import zipfile
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from stockplan import database as dbm
from stockplan import loading
from stockplan import online_retail as ret
from stockplan.cli import main
from stockplan.portfolio import situations
from stockplan.settings import Settings

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"


def tiny_workbook(path: Path) -> None:
    """An .xlsx file with the first rows of the real file, written by hand.

    Row 3 has an empty Customer ID cell, row 4 an inline string and a cancellation.
    """
    strings = ["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price",
               "Customer ID", "Country", "United Kingdom", "15CM CHRISTMAS GLASS BALL 20 LIGHTS",
               "POSTAGE", "POST"]
    shared = "".join(f"<si><t>{text}</t></si>" for text in strings)
    header = "".join(f'<c r="{col}1" t="s"><v>{n}</v></c>' for n, col in enumerate("ABCDEFGH"))
    rows = (
        f'<row r="1">{header}</row>'
        '<row r="2"><c r="A2"><v>489434</v></c><c r="B2"><v>85048</v></c>'
        '<c r="C2" t="s"><v>9</v></c><c r="D2"><v>12</v></c>'
        '<c r="E2"><v>40148.322916666664</v></c><c r="F2"><v>6.95</v></c>'
        '<c r="G2"><v>13085</v></c><c r="H2" t="s"><v>8</v></c></row>'
        '<row r="3"><c r="A3"><v>489435</v></c><c r="B3" t="s"><v>11</v></c>'
        '<c r="C3" t="s"><v>10</v></c><c r="D3"><v>1</v></c>'
        '<c r="E3"><v>40148.5</v></c><c r="F3"><v>18</v></c>'
        '<c r="H3" t="s"><v>8</v></c></row>'
        '<row r="4"><c r="A4" t="inlineStr"><is><t>C489436</t></is></c>'
        '<c r="B4"><v>85048</v></c><c r="C4" t="s"><v>9</v></c><c r="D4"><v>-12</v></c>'
        '<c r="E4"><v>40149.25</v></c><c r="F4"><v>6.95</v></c>'
        '<c r="G4"><v>13085</v></c><c r="H4" t="s"><v>8</v></c></row>'
    )
    with zipfile.ZipFile(path, "w") as book:
        book.writestr("xl/sharedStrings.xml", f'<sst xmlns="{MAIN}">{shared}</sst>')
        book.writestr("xl/worksheets/sheet1.xml",
                      f'<worksheet xmlns="{MAIN}"><sheetData>{rows}</sheetData></worksheet>')
        # The second sheet repeats the header, as the real file does.
        book.writestr("xl/worksheets/sheet2.xml",
                      f'<worksheet xmlns="{MAIN}"><sheetData><row r="1">{header}</row>'
                      '</sheetData></worksheet>')


def line(invoice, code, quantity, day, hour=10, customer="1", price=2.0):
    return ret.Line(invoice, code, f"item {code}", quantity, datetime(2011, 3, day, hour),
                    price, customer)


class ReadWorkbookTests(unittest.TestCase):
    def test_excel_serial_numbers(self):
        # The first line of the real file: 2009-12-01 07:45. 0.3229 of a day is 7.75 hours.
        self.assertEqual(ret.excel_time(40148.322916666664).replace(microsecond=0),
                         datetime(2009, 12, 1, 7, 45))
        self.assertEqual(ret.excel_time(1), datetime(1899, 12, 31))
        self.assertEqual(ret.excel_time(61), datetime(1900, 3, 1))

    def test_column_letters(self):
        self.assertEqual([ret._column(ref) for ref in ("A1", "H5", "Z9", "AA3", "AB10")],
                         [0, 7, 25, 26, 27])

    def test_rows_of_a_hand_made_workbook(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "book.xlsx"
            tiny_workbook(path)
            rows = list(ret.read_rows(path))
        self.assertEqual(len(rows), 5)  # two headers and three lines
        self.assertEqual(rows[1], [489434, 85048, "15CM CHRISTMAS GLASS BALL 20 LIGHTS", 12,
                                   40148.322916666664, 6.95, 13085, "United Kingdom"])
        self.assertEqual(rows[2][6], "")  # the empty customer cell keeps its place
        self.assertEqual(rows[3][0], "C489436")
        lines = ret.read_lines(rows)
        self.assertEqual([(l.invoice, l.code, l.quantity, l.customer) for l in lines],
                         [("489434", "85048", 12, "13085"), ("489435", "POST", 1, ""),
                          ("C489436", "85048", -12, "13085")])
        cleaned = ret.clean(lines)
        # The sale is cancelled the next morning and postage is not a product: nothing is left.
        self.assertEqual(cleaned.units, {})
        self.assertEqual(cleaned.dropped, Counter({"cancelled order and its cancellation": 2,
                                                   "not a product": 1}))


class CleanTests(unittest.TestCase):
    """Eight lines; every number below is counted by hand."""

    def setUp(self):
        self.cleaned = ret.clean([
            line("1", "85123A", 12, day=1),                  # cancelled below
            line("2", "85123A", 12, day=2),                  # same order again, kept
            line("C3", "85123A", -12, day=2, hour=15),       # cancels invoice 1, the earliest
            line("4", "85123A", 6, day=2, customer="2"),     # another customer
            line("C5", "85123A", -5, day=3, customer="3"),   # a return: matches no sale
            line("6", "POST", 1, day=2),                     # postage
            line("7", "22197", 100, day=2, price=0.0),       # free: no price
            line("C8", "22197", -4, day=1),                  # before its sale: not a match
            line("9", "22197", 4, day=2, price=0.85),
        ])

    def test_daily_units(self):
        # 85123A: invoice 1 is gone, day 2 has 12 + 6. 22197: only invoice 9 counts.
        self.assertEqual(self.cleaned.units, {"85123A": {date(2011, 3, 2): 18},
                                              "22197": {date(2011, 3, 2): 4}})

    def test_what_was_left_out(self):
        self.assertEqual(self.cleaned.dropped, Counter({
            "cancelled order and its cancellation": 2, "return or unmatched cancellation": 2,
            "not a product": 1, "no price or no units": 1}))

    def test_prices_only_of_kept_lines(self):
        self.assertEqual(self.cleaned.prices, {"85123A": [2.0, 2.0], "22197": [0.85]})

    def test_a_cancellation_without_customer_matches_nothing(self):
        cleaned = ret.clean([line("1", "21137", 3, day=1, customer=""),
                             line("C2", "21137", -3, day=1, hour=12, customer="")])
        self.assertEqual(cleaned.units, {"21137": {date(2011, 3, 1): 3}})

    def test_product_codes(self):
        for code in ("85123A", "22197", "15056N", "15056BL"):
            self.assertTrue(ret.PRODUCT_CODE.match(code), code)
        for code in ("POST", "DOT", "M", "BANK CHARGES", "AMAZONFEE", "C2", "ADJUST"):
            self.assertFalse(ret.PRODUCT_CODE.match(code), code)


class ChooseAndWriteTests(unittest.TestCase):
    def setUp(self):
        days = [date(2010, 1, 1), date(2010, 6, 1), date(2011, 1, 1)]
        self.cleaned = ret.Cleaned(
            units={"AAAAA": {days[0]: 10, days[2]: 10},     # revenue 20 x 1.00 = 20
                   "BBBBB": {days[0]: 1, days[2]: 2},       # 3 x 9.00 = 27
                   "CCCCC": {days[1]: 100, days[2]: 100}},  # starts late: never chosen
            prices={"AAAAA": [1.0], "BBBBB": [8.0, 9.0, 10.0], "CCCCC": [5.0]},
            descriptions={"AAAAA": "A", "BBBBB": "B", "CCCCC": "C"}, dropped=Counter())

    def test_highest_revenue_with_the_whole_history(self):
        self.assertEqual(ret.choose_products(self.cleaned, 1), ["BBBBB"])
        self.assertEqual(ret.choose_products(self.cleaned, 5), ["AAAAA", "BBBBB"])

    def test_written_files_load_and_label_the_assumptions(self):
        with tempfile.TemporaryDirectory() as folder:
            counts = ret.write_folder(self.cleaned, ["AAAAA", "BBBBB"], folder)
            self.assertEqual(counts, {"items": 2, "sales": 4, "deliveries": 60, "products": 2})
            with open(Path(folder) / "items.csv", newline="") as handle:
                items = {row["sku"]: row for row in csv.DictReader(handle)}
            # Median price 9.00; the assumed cost is 60% of it.
            self.assertEqual((items["BBBBB"]["unit_price"], items["BBBBB"]["unit_cost"]),
                             ("9.0", "5.4"))
            self.assertEqual(items["AAAAA"]["supplier"], ret.ASSUMED_SUPPLIER)
            db = dbm.connect()
            self.assertEqual(loading.load_folder(db, folder)["sales"], 4)
            self.assertEqual(dbm.daily_sales(db, "BBBBB")[0][0], 1)


class PackagedSampleTests(unittest.TestCase):
    """The extract in stockplan/sample_data, as written by scripts/fetch_online_retail.py."""

    @classmethod
    def setUpClass(cls):
        cls.db = dbm.connect()
        cls.counts = loading.load_folder(cls.db, ret.SAMPLE_FOLDER)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def test_size_and_dates(self):
        self.assertEqual(self.counts, {"items": 20, "sales": 9971, "deliveries": 60})
        self.assertEqual(self.db.execute("SELECT MIN(date), MAX(date) FROM sales").fetchone(),
                         ("2009-12-01", "2011-12-09"))

    def test_stockouts_are_unknown_and_the_purchase_side_is_assumed(self):
        self.assertEqual(self.db.execute("SELECT MIN(in_stock) FROM sales").fetchone()[0], 1)
        for item in dbm.get_items(self.db):
            self.assertEqual(item.supplier, ret.ASSUMED_SUPPLIER)
            self.assertAlmostEqual(item.unit_cost, item.unit_price * ret.ASSUMED_COST_SHARE,
                                   delta=0.006)

    def test_a_day_checked_against_the_source(self):
        # 2011-12-09 has two lines of 85123A in the workbook: 3 units (invoice 581492)
        # and 1 unit (invoice 581538).
        units = self.db.execute("SELECT units FROM sales WHERE sku = '85123A' "
                                "AND date = '2011-12-09'").fetchone()[0]
        self.assertEqual(units, 4)
        self.assertEqual(ret.product_names()["85123A"], "WHITE HANGING HEART T-LIGHT HOLDER")

    def test_the_shop_sold_on_one_saturday_only(self):
        saturdays = [day for (day,) in self.db.execute("SELECT DISTINCT date FROM sales")
                     if date.fromisoformat(day).weekday() == 5]
        self.assertEqual(saturdays, ["2009-12-05"])

    def test_every_item_can_be_planned_from_its_first_sale(self):
        found = {now.item.sku: now for now in situations(self.db, Settings())}
        self.assertEqual(len(found), 20)
        # 2009-12-01 to 2011-12-09 is 739 days; 48138 first sold on 2009-12-15, 14 days later.
        self.assertEqual(len(found["85123A"].demand), 739)
        self.assertEqual(len(found["48138"].demand), 725)



class RetailCommandTests(unittest.TestCase):
    def test_retail_writes_files_that_load(self):
        with tempfile.TemporaryDirectory() as temp:
            folder, db = Path(temp) / "real", Path(temp) / "stock.db"
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(main(["retail", str(folder)]), 0)
                self.assertEqual(main(["load", str(folder), "--db", str(db)]), 0)
                self.assertEqual(main(["plan", "--db", str(db)]), 0)
            self.assertIn("assumed", out.getvalue())
            self.assertIn("sales: 9971 rows", out.getvalue())
            self.assertIn("85123A", out.getvalue())
