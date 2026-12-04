"""The web pages, through Flask's test client."""

import contextlib
import csv
import io
import re
import tempfile
import unittest
from pathlib import Path

from stockplan import database as dbm
from stockplan import loading
from stockplan import settings as st
from stockplan.cli import main
from stockplan.evaluate import replay, replay_all
from stockplan.explain import METHOD_WORDS
from stockplan.compare import summarize
from stockplan.plan_table import plan_rows
from stockplan.planner import POLICIES
from stockplan.portfolio import find, situations, split_for_replay
from stockplan.synthetic import write_dataset
from stockplan.tradeoff import exchange_curve

try:
    from stockplan.web import create_app, jobs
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
            loading.load_folder(cls.ready, folder)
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

    def test_real_sales_sample_can_be_loaded(self):
        self.assertIn("Load the real sales sample", self.page("/"))
        self.assertEqual(self.client.post("/sample/real").status_code, 302)
        text = self.page("/")
        self.assertIn("85123A", text)
        self.assertIn("Data: real sales of a UK online shop", text)
        self.assertIn("costs, supplier and delivery times are assumed", text)
        self.assertIn("85123A: White Hanging Heart T-Light Holder", self.page("/item/85123A"))

    def test_unknown_page(self):
        self.assertIn("That did not work", self.page("/nothing", 404))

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
        self.assertIn("The synthetic sample is made up", text)

    def test_supplier_without_deliveries_is_a_clear_message(self):
        self.change("DELETE FROM deliveries")
        self.assertIn("no deliveries recorded for", self.page("/", 400))

    def test_item_that_never_sold(self):
        self.change("UPDATE sales SET units = 0 WHERE sku = 'SKU002'")
        self.assertIn("never", self.page("/"))

    def test_filter_and_sort(self):
        db = dbm.connect(self.path)
        rows = plan_rows(db, st.Settings())
        db.close()
        label = max(rows, key=lambda row: row.revenue).abc
        shown = [row.now.item.sku for row in sorted(rows, key=lambda row: -row.revenue)
                 if row.abc == label]
        text = self.page(f"/?sort=revenue&abc={label}")
        self.assertEqual(re.findall(r'href="/item/(SKU\d+)"', text), shown)
        self.assertIn(f"<dd>{len(shown)} of 5</dd>", text)
        self.assertIn("<option selected>revenue</option>", text)
        exported = csv.DictReader(io.StringIO(self.page(f"/plan.csv?sort=revenue&abc={label}")))
        self.assertEqual([row["sku"] for row in exported], shown)

    def test_wrong_sort(self):
        self.assertIn("cannot sort by", self.page("/?sort=colour", 400))
        self.assertIn("<dd>0 of 5</dd>", self.page("/?pattern=nothing"))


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
                ({"sales": ""}, "sales.csv: missing columns"),
                ({"price_breaks": "sku,min_quantity,unit_cost\nMINE,10,999\n"},
                 "price_breaks.csv: MINE: a price break must")):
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
        self.assertIn("price_breaks.csv (optional: lower unit costs", self.page("/data"))
        self.page("/template/secrets.csv", 404)

    def test_too_large(self):
        answer = self.upload(sales="x" * (21 * 1024 * 1024))
        self.assertEqual(answer.status_code, 413)
        self.assertIn("larger than 20 MB", answer.text)


class SettingsPageTests(LoadedApp):
    GOOD = {"policy": "demand_spread", "service_a": "99", "service_b": "95%",
            "service_c": "80.5", "holding_rate": "30", "lost_sale_multiple": "1.5"}

    def test_saved_settings_change_the_plan(self):
        before = self.page("/")
        self.assertEqual(self.client.post("/settings", data=self.GOOD).status_code, 302)
        after = self.page("/")
        self.assertIn("<dd>demand_spread</dd>", after)
        self.assertIn("80.5%", after + self.page("/settings"))
        self.assertNotEqual(before, after)
        self.assertIn('value="80.5"', self.page("/settings"))
        self.assertIn('name="lost_sale_multiple" inputmode="decimal" size="6"\n    value="1.5"',
                      self.page("/settings"))

    def test_wrong_entries_are_named_and_not_saved(self):
        for change, words in (({"service_a": "100"}, "service for class A"),
                              ({"service_b": "0"}, "service for class B"),
                              ({"service_c": "much"}, "is not a number"),
                              ({"service_c": ""}, "service c"),
                              ({"holding_rate": "0"}, "holding rate"),
                              ({"holding_rate": "nan"}, "holding rate"),
                              ({"lost_sale_multiple": "x"}, "lost sale multiple"),
                              ({"lost_sale_multiple": "0"}, "times its margin"),
                              ({"policy": "magic"}, "unknown policy")):
            answer = self.client.post("/settings", data={**self.GOOD, **change})
            with self.subTest(change):
                self.assertEqual(answer.status_code, 400)
                self.assertIn(words, answer.text)
        self.assertIn("<dd>forecast_error</dd>", self.page("/"))

    def test_compare_before_saving(self):
        answer = self.client.post("/settings/compare", data={**self.GOOD, "policy": "forecast_error",
                                                              "service_a": "99.5"})
        self.assertEqual(answer.status_code, 200, answer.text)
        self.assertIn("<th scope=\"row\">Money in safety stock</th>", answer.text)
        self.assertIn('value="99.5"', answer.text)
        db = dbm.connect(self.path)
        saved = st.load(db)
        before = summarize(plan_rows(db, saved), saved.holding_rate)
        db.close()
        self.assertEqual(saved, st.Settings())  # nothing was saved
        self.assertIn(f'<td class="n">{before.safety_value:,.2f}</td>', answer.text)
        db = dbm.connect(self.path)
        after = summarize(plan_rows(db, st.Settings("forecast_error", 0.995, 0.95, 0.805, 0.3,
                                                    1.5)), 0.3)
        db.close()
        self.assertIn(f'<td class="n">{after.cost - before.cost:+,.2f}</td>', answer.text)
        self.assertIn("Items whose safety stock changes most", answer.text)

    def test_compare_wrong_entry(self):
        answer = self.client.post("/settings/compare", data={**self.GOOD, "service_a": "x"})
        self.assertEqual(answer.status_code, 400)
        self.assertIn("is not a number", answer.text)

    def test_every_policy_is_offered_and_works(self):
        text = self.page("/settings")
        for policy in POLICIES:
            self.assertIn(f'value="{policy}"', text)
            self.client.post("/settings", data={**self.GOOD, "policy": policy})
            with self.subTest(policy):
                self.assertIn(f"<dd>{policy}</dd>", self.page("/"))


class ItemPageTests(LoadedApp):
    def test_shows_the_same_numbers_as_the_plan(self):
        db = dbm.connect(self.path)
        now = find(situations(db, st.Settings()), "SKU001")
        db.close()
        plan = POLICIES["forecast_error"](now)
        text = self.page("/item/SKU001")
        self.assertIn(f'<td class="n">{plan.rule.reorder_point:.1f}</td>', text)
        self.assertIn(f'<td class="n">{plan.rule.quantity}</td>', text)
        self.assertIn(METHOD_WORDS[plan.method], text)

    def test_chart_ends_in_the_future(self):
        # The sample has 400 days from 2024-01-01, so sales end on 2025-02-03.
        text = self.page("/item/SKU001")
        self.assertIn("<title>2025-02-03: demand with stockout days filled in", text)
        self.assertIn("<title>2025-02-04: forecast", text)

    def test_every_policy_is_explained(self):
        for policy in POLICIES:
            self.change(f"INSERT OR REPLACE INTO settings VALUES ('policy', '{policy}')")
            with self.subTest(policy):
                self.assertIn("Expected demand in those days", self.page("/item/SKU003"))

    def test_short_history(self):
        self.change("DELETE FROM sales WHERE date < '2025-01-20'")
        self.assertIn("too few to test forecasts", self.page("/item/SKU001"))

    def test_item_without_sales(self):
        self.change("DELETE FROM sales WHERE sku = 'SKU002'")
        self.assertIn("never ordered", self.page("/item/SKU002"))

    def test_unknown_item(self):
        self.assertIn("There is no item", self.page("/item/GHOST", 404))


class OrdersPageTests(LoadedApp):
    def setUp(self):
        super().setUp()
        self.change("UPDATE stock SET on_hand = 100000, on_order = 0")
        self.change("DELETE FROM open_orders")
        self.change("UPDATE stock SET on_hand = 0 WHERE sku = 'SKU003'")

    def test_table_and_totals(self):
        text = self.page("/orders")
        self.assertIn("<dd>1 of 5</dd>", text)
        self.assertLess(text.index("SKU003"), text.index("SKU001"))  # urgent first
        for status in ("late", "excess"):
            self.assertIn(f">{status}</td>", text)

    def test_export_says_the_same_as_the_command_line(self):
        rows = list(csv.DictReader(io.StringIO(self.page("/orders.csv"))))
        self.assertEqual(len(rows), 5)
        self.assertEqual([row["sku"] for row in rows if int(row["order_quantity"])], ["SKU003"])
        target = Path(self.temp.name) / "orders.csv"
        with contextlib.redirect_stdout(io.StringIO()):
            main(["orders", "--db", str(self.path), "--csv", str(target)])
        self.assertEqual(target.read_text().split(), self.page("/orders.csv").split())

    def test_overdue_open_order(self):
        self.change("UPDATE stock SET on_hand = 0, on_order = 900 WHERE sku = 'SKU002'")
        self.change("INSERT INTO open_orders VALUES ('SKU002', 900, '2025-02-01')")
        text = self.page("/orders")
        self.assertIn("<dt>Open orders to chase</dt><dd>1</dd>", text)
        self.assertRegex(text, r'SKU002</a></th>\s*<td>\w+</td><td title="[^"]*">chase</td>')
        self.assertIn('<td class="n">900</td>\n    <td class="n">900</td>', text)
        self.assertIn("the due date on 2025-02-04.", text)

    def test_budget_pays_the_most_urgent_first(self):
        self.change("UPDATE stock SET on_hand = 0")
        found = [f for f in csv.DictReader(io.StringIO(self.page("/orders.csv")))]
        first, second = (float(row["order_value"]) for row in found[:2])
        text = self.page(f"/orders?budget={first + 1:.2f}")
        self.assertIn(f"<dt>Paid within {first + 1:,.2f}</dt><dd>{first:,.2f}</dd>", text)
        rows = list(csv.DictReader(io.StringIO(self.page(f"/orders.csv?budget={first + 1}"))))
        self.assertEqual([row["within_budget"] for row in rows[:2]],
                         [found[0]["order_quantity"], "0"])
        self.assertTrue(second > 1)

    def test_wrong_budget(self):
        self.assertIn("budget: &#39;lots&#39; is not a number", self.page("/orders?budget=lots", 400))
        self.assertIn("cannot be negative", self.page("/orders?budget=-5", 400))
        self.change("UPDATE stock SET on_hand = 0")
        for text in ("nan", "inf", "-inf"):
            self.assertIn("budget must be a number", self.page(f"/orders?budget={text}", 400))
            self.assertIn("budget must be a number",
                          self.page(f"/orders.csv?budget={text}", 400))
        self.assertNotIn("Within budget", self.page("/orders?budget="))

    def test_without_stock(self):
        self.change("DELETE FROM stock")
        self.assertIn("load a stock.csv", self.page("/orders", 400))
        self.page("/orders.csv", 400)


class SlowStockPageTests(LoadedApp):
    def test_dead_and_slow_items_first(self):
        self.change("UPDATE stock SET on_hand = 1, on_order = 0")
        self.change("DELETE FROM open_orders")
        self.change("UPDATE stock SET on_hand = 90000 WHERE sku = 'SKU005'")
        self.change("DELETE FROM sales WHERE sku = 'SKU002' AND date > '2024-09-01'")
        text = self.page("/stock")
        self.assertIn("<dt>Items with a problem</dt><dd>2 of 5</dd>", text)
        self.assertLess(text.index("SKU002"), text.index("SKU005"))
        self.assertLess(text.index("SKU005"), text.index("SKU001"))
        rows = {row["sku"]: row for row in csv.DictReader(io.StringIO(self.page("/stock.csv")))}
        self.assertEqual((rows["SKU002"]["label"], rows["SKU005"]["label"]), ("dead", "slow"))
        # The sales file ends on 2025-02-03; SKU002 sold last on 2024-09-01 or before.
        self.assertGreaterEqual(int(rows["SKU002"]["days_since_sale"]), 155)

    def test_without_stock(self):
        self.change("DELETE FROM open_orders")
        self.change("DELETE FROM stock")
        self.assertIn("load a stock.csv", self.page("/stock", 400))


class ReplayPageTests(LoadedApp):
    def test_compares_every_policy_with_the_numbers_of_the_simulator(self):
        db = dbm.connect(self.path)
        (now, future), = split_for_replay([find(situations(db, st.Settings()), "SKU002")], 120)
        db.close()
        text = self.page("/replay?sku=SKU002&days=120&policy=resampled")
        for policy in POLICIES:
            result = replay(now, future, policy, range(3))
            with self.subTest(policy):
                self.assertIn(f'{result.total_cost / 3:,.2f}</td>', text)
        self.assertIn("under resampled", text)
        self.assertIn("<title>2025-02-03: on hand", text)

    def test_wrong_input_is_a_clear_message(self):
        for query, words in (("days=ten", "not a whole number"), ("days=60", "must be longer"),
                             ("days=390", "four weeks of history"), ("days=0", "at least one"),
                             ("sku=GHOST", "no item"), ("policy=magic", "unknown policy")):
            with self.subTest(query):
                self.assertIn(words, self.page(f"/replay?{query}", 400))


class ReplayAllPageTests(LoadedApp):
    def start(self, days):
        answer = self.client.post("/replay/all", data={"days": days})
        self.assertEqual(answer.status_code, 302, answer.text)
        address = answer.headers["Location"]
        jobs.JOBS[address.split("/")[-1].split("?")[0]].thread.join()
        return address

    def test_every_policy_over_every_item(self):
        address = self.start("120")
        text = self.page(address)
        db = dbm.connect(self.path)
        pairs = split_for_replay(situations(db, st.Settings()), 120)
        db.close()
        for policy, result in replay_all(pairs).items():
            with self.subTest(policy):
                self.assertIn(f'<td class="n">{result.total_cost:,.2f}</td>', text)
        self.assertIn("Replay of all 5 items, last 120 days", text)
        self.assertNotIn('http-equiv="refresh"', text)

    def test_progress_while_running(self):
        job = jobs.Job(total=14, done=3)
        jobs.JOBS["running"] = job
        text = self.page("/replay/all/running?days=120&items=2")
        self.assertIn("3 of 14 item and policy pairs done", text)
        self.assertIn('http-equiv="refresh"', text)

    def test_mistakes(self):
        self.assertIn("not a whole number", self.client.post("/replay/all", data={"days": "x"}).text)
        self.assertIn("must be longer", self.page(self.start("30"), 400))
        self.assertIn("no longer kept", self.page("/replay/all/nothing", 404))


class JobTests(unittest.TestCase):
    def test_result_error_and_only_the_last_finished_jobs_kept(self):
        jobs.JOBS.clear()
        for n in range(8):
            key = jobs.start(lambda job, n=n: n, total=1)
            jobs.JOBS[key].thread.join()
        self.assertEqual((jobs.JOBS[key].result, len(jobs.JOBS)), (7, jobs.KEEP + 1))

        def fails(job):
            raise ValueError("no history")
        key = jobs.start(fails, 1)
        jobs.JOBS[key].thread.join()
        self.assertEqual((jobs.JOBS[key].finished, jobs.JOBS[key].error), (True, "no history"))


class TradeoffPageTests(LoadedApp):
    def test_table_matches_the_curve(self):
        db = dbm.connect(self.path)
        points = exchange_curve(situations(db, st.Settings()))
        db.close()
        text = self.page("/tradeoff")
        for point in points:
            self.assertIn(f'<td class="n">{point.cost:,.2f}</td>', text)
        self.assertEqual(text.count("(lowest)"), 1)


class EmptyPagesTests(EmptyApp):
    def test_every_page_without_data_leads_to_the_start(self):
        for address in ("/item/SKU001", "/orders", "/orders.csv", "/replay", "/tradeoff",
                        "/stock", "/stock.csv"):
            answer = self.client.get(address, follow_redirects=True)
            with self.subTest(address):
                self.assertEqual(answer.status_code, 200)
                self.assertIn("No data loaded yet", answer.text)


if __name__ == "__main__":
    unittest.main()
