"""The web pages, through Flask's test client."""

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


if __name__ == "__main__":
    unittest.main()
