"""The web pages, through Flask's test client."""

import io
import tempfile
import unittest
from pathlib import Path

from stockplan import database as dbm
from stockplan import settings as st
from stockplan.synthetic import write_dataset

try:
    from stockplan.web import create_app
except ImportError:
    raise unittest.SkipTest("Flask is not installed") from None


class EmptyApp(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / "stock.db"
        self.client = create_app(self.path).test_client()

    def tearDown(self):
        self.temp.cleanup()

    def page(self, address, status=200):
        answer = self.client.get(address)
        self.assertEqual(answer.status_code, status, answer.text)
        return answer.text


class LoadedApp(EmptyApp):
    """Five items with 400 days of sales; the database is made only once."""

    @classmethod
    def setUpClass(cls):
        cls.ready = dbm.connect()
        with tempfile.TemporaryDirectory() as folder:
            write_dataset(folder, skus=5, days=400)
            dbm.load_folder(cls.ready, folder)
        st.save_source(cls.ready, st.SYNTHETIC)

    @classmethod
    def tearDownClass(cls):
        cls.ready.close()

    def setUp(self):
        super().setUp()
        target = dbm.connect(self.path)
        self.ready.backup(target)
        target.close()

    def change(self, sql):
        db = dbm.connect(self.path)
        with db:
            db.execute(sql)
        db.close()


class StartTests(EmptyApp):
    def test_without_data_the_sample_is_offered(self):
        text = self.page("/")
        self.assertIn("No data loaded yet", text)
        self.assertIn("Load the synthetic sample", text)

    def test_sample_can_be_loaded(self):
        self.assertEqual(self.client.post("/sample").status_code, 302)
        text = self.page("/")
        self.assertIn("SKU040", text)
        self.assertIn("Data: synthetic sample data", text)

    def test_unknown_page(self):
        self.assertIn("There is no such page", self.page("/nothing", 404))

    def test_request_from_another_site_is_refused(self):
        answer = self.client.post("/sample", headers={"Origin": "http://elsewhere.example"})
        self.assertEqual(answer.status_code, 403)
        same = self.client.post("/sample", headers={"Origin": "http://localhost"})
        self.assertEqual(same.status_code, 302)


class OverviewTests(LoadedApp):
    def test_lists_every_item_and_says_the_data_is_synthetic(self):
        text = self.page("/")
        for number in range(1, 6):
            self.assertIn(f"SKU00{number}", text)
        self.assertIn("The sample data is synthetic", text)

    def test_supplier_without_deliveries_is_a_clear_message(self):
        self.change("DELETE FROM deliveries")
        self.assertIn("no deliveries recorded for", self.page("/", 400))

    def test_item_that_never_sold(self):
        self.change("UPDATE sales SET units = 0 WHERE sku = 'SKU002'")
        self.assertIn("never", self.page("/"))


class DataPageTests(LoadedApp):
    ITEMS = "sku,supplier,unit_cost,unit_price,order_cost,pack_size,min_order\nMINE,S,1,2,5,1,1\n"
    SALES = "date,sku,units,in_stock\n" + "".join(
        f"2024-01-{day:02d},MINE,{day % 3},1\n" for day in range(1, 31))
    DELIVERIES = "supplier,ordered,received\nS,2024-01-01,2024-01-05\n"

    def upload(self, **files):
        return self.client.post("/data", data={
            table: (io.BytesIO(text.encode()), f"{table}.csv") for table, text in files.items()})

    def test_own_files_replace_the_data_and_keep_the_settings(self):
        self.change("INSERT INTO settings VALUES ('service_b', '0.9')")
        answer = self.upload(items=self.ITEMS, sales=self.SALES, deliveries=self.DELIVERIES)
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertIn("30 rows of\n  sales", answer.text)
        text = self.page("/")
        self.assertIn("MINE", text)
        self.assertNotIn("SKU001", text)
        self.assertIn("Data: uploaded files", text)
        db = dbm.connect(self.path)
        self.assertEqual(st.load(db).service_b, 0.9)
        db.close()

    def test_wrong_files_change_nothing_and_say_why(self):
        good = {"items": self.ITEMS, "sales": self.SALES, "deliveries": self.DELIVERIES}
        for change, words in (
                ({"sales": self.SALES + "2024-02-01,GHOST,1,1\n"}, "sales.csv line 32"),
                ({"items": "sku\nA\n"}, "missing columns"),
                ({"deliveries": self.DELIVERIES.replace("S,", "T,")}, "no deliveries recorded"),
                ({"sales": ""}, "sales.csv: missing columns")):
            answer = self.upload(**{**good, **change})
            with self.subTest(words):
                self.assertEqual(answer.status_code, 400)
                self.assertIn("Nothing was changed.", answer.text)
                self.assertIn(words, answer.text)
        self.assertIn("SKU001", self.page("/"))

    def test_no_file_chosen(self):
        answer = self.client.post("/data", data={"items": (io.BytesIO(b""), "")})
        self.assertEqual(answer.status_code, 400)
        self.assertIn("items.csv: the file is missing", answer.text)

    def test_empty_files_to_fill_in(self):
        self.assertEqual(self.page("/template/stock.csv"), "sku,on_hand,on_order\n")
        self.page("/template/secrets.csv", 404)

    def test_too_large(self):
        answer = self.upload(sales="x" * (21 * 1024 * 1024))
        self.assertEqual(answer.status_code, 413)
        self.assertIn("larger than 20 MB", answer.text)


if __name__ == "__main__":
    unittest.main()
