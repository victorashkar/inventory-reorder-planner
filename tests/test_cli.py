import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from stockplan.cli import main
from stockplan.forecast import METHODS
from stockplan.planner import POLICIES


def call(*argv):
    """Run the CLI; returns (exit code, printed text, error text)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main([str(arg) for arg in argv])
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.folder = Path(cls.temp.name) / "data"
        cls.db = Path(cls.temp.name) / "stock.db"
        call("generate", cls.folder, "--skus", 5, "--days", 400)
        call("load", cls.folder, "--db", cls.db)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_version_prints_the_package_version(self):
        from stockplan import __version__
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as exit_:
            main(["--version"])
        self.assertEqual(exit_.exception.code, 0)
        self.assertEqual(out.getvalue().strip(), f"stockplan {__version__}")

    def test_load_twice_replaces_instead_of_failing(self):
        code, out, _ = call("load", self.folder, "--db", self.db)
        self.assertEqual(code, 0)
        self.assertIn("sales: 2000 rows", out)

    def test_classes_lists_every_sku(self):
        code, out, _ = call("classes", "--db", self.db)
        self.assertEqual(code, 0)
        self.assertEqual(out.count("SKU"), 5)

    def test_plan_covers_every_sku_for_every_policy(self):
        for policy in POLICIES:
            code, out, err = call("plan", "--db", self.db, "--policy", policy)
            with self.subTest(policy):
                self.assertEqual((code, err), (0, ""))
                self.assertEqual(out.count("SKU"), 5)

    def test_plan_csv(self):
        target = Path(self.db).parent / "plan.csv"
        self.assertEqual(call("plan", "--db", self.db, "--csv", target)[0], 0)
        lines = target.read_text().splitlines()
        self.assertEqual((len(lines), lines[0].split(",")[:3]), (6, ["sku", "supplier", "abc"]))

    def test_plan_rejects_impossible_service(self):
        for service in (1.5, 0):
            code, _, err = call("plan", "--db", self.db, "--service", service)
            with self.subTest(service):
                self.assertEqual(code, 1)
                self.assertIn("between 0 and 1", err)

    def test_simulate_compares_all_policies(self):
        code, out, _ = call("simulate", "--db", self.db, "--days", 120, "--repeats", 1)
        self.assertEqual(code, 0)
        for policy in POLICIES:
            self.assertIn(policy, out)

    def test_simulate_needs_history(self):
        code, _, err = call("simulate", "--db", self.db, "--days", 390)
        self.assertEqual(code, 1)
        self.assertIn("history", err)

    def test_missing_database_is_a_clear_error(self):
        code, _, err = call("classes", "--db", self.db.with_name("none.db"))
        self.assertEqual(code, 1)
        self.assertIn("run `load` first", err)


class LaterLaunchTests(unittest.TestCase):
    def test_item_launched_late_is_planned_on_its_own_days(self):
        with tempfile.TemporaryDirectory() as temp:
            folder, db = Path(temp) / "data", Path(temp) / "stock.db"
            call("generate", folder, "--skus", 2, "--days", 400)
            sales = folder / "sales.csv"
            rows = sales.read_text().splitlines()
            # SKU002 loses its first 340 days and sells exactly 10 a day after that.
            kept = [row for row in rows if ",SKU002," not in row]
            kept += [f"{row.split(',')[0]},SKU002,10,1"
                     for row in [row for row in rows if ",SKU002," in row][340:]]
            sales.write_text("\n".join(kept) + "\n")
            call("load", folder, "--db", db)
            _, out, _ = call("plan", "--db", db, "--policy", "days_of_cover")
            line = next(line for line in out.splitlines() if line.startswith("SKU002"))
            self.assertIn(" 10.0 ", line)
            code, out, _ = call("simulate", "--db", db, "--days", 120, "--repeats", 1)
            self.assertEqual(code, 0)


class ForecastsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.db = Path(cls.temp.name) / "stock.db"
        call("generate", cls.temp.name, "--skus", 5, "--days", 400)
        call("load", cls.temp.name, "--db", cls.db)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_lists_every_method_best_first(self):
        code, out, _ = call("forecasts", "SKU004", "--db", self.db)
        self.assertEqual(code, 0)
        rows = out.splitlines()[3:]
        self.assertEqual({row.split()[0] for row in rows}, set(METHODS))
        errors = [float(row.split()[1]) for row in rows]
        self.assertEqual(errors, sorted(errors))
        self.assertIn("chosen", rows[0])
        self.assertNotIn("chosen", "".join(rows[1:]))

    def test_unknown_sku(self):
        code, _, err = call("forecasts", "GHOST", "--db", self.db)
        self.assertEqual(code, 1)
        self.assertIn("no item 'GHOST'", err)


class OrdersTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.folder, self.db = Path(self.temp.name), Path(self.temp.name) / "stock.db"
        call("generate", self.folder, "--skus", 6, "--days", 300)
        (self.folder / "open_orders.csv").write_text("sku,quantity,due\n")

    def tearDown(self):
        self.temp.cleanup()

    def test_only_items_to_order_are_listed_and_the_total_matches(self):
        (self.folder / "stock.csv").write_text(
            "sku,on_hand,on_order\nSKU001,0,0\nSKU002,90000,0\nSKU003,0,500\n")
        (self.folder / "open_orders.csv").write_text("sku,quantity,due\nSKU003,500,2024-01-02\n")
        call("load", self.folder, "--db", self.db)
        code, out, _ = call("orders", "--db", self.db)
        self.assertEqual(code, 0)
        self.assertIn("SKU001", out)
        self.assertNotIn("SKU002", out)
        self.assertRegex(out, r"SKU003 .* chase .* 500 .* 500 ")
        self.assertIn("1 of 3 items to order", out)
        self.assertIn("1 open orders to chase", out)

    def test_budget(self):
        (self.folder / "stock.csv").write_text(
            "sku,on_hand,on_order\nSKU001,0,0\nSKU002,0,0\n")
        call("load", self.folder, "--db", self.db)
        code, out, _ = call("orders", "--db", self.db, "--budget", 0)
        self.assertEqual(code, 0)
        self.assertIn("in budget", out)
        self.assertIn("0.00 of the budget of 0.00 is spent", out)

    def test_budget_of_nan_is_an_error(self):
        (self.folder / "stock.csv").write_text(
            "sku,on_hand,on_order\nSKU001,0,0\nSKU002,0,0\n")
        call("load", self.folder, "--db", self.db)
        code, out, err = call("orders", "--db", self.db, "--budget", "nan")
        self.assertEqual(code, 1)
        self.assertEqual(out, "")
        self.assertIn("budget must be a number", err)

    def test_csv_has_every_item(self):
        call("load", self.folder, "--db", self.db)
        target = self.folder / "orders.csv"
        self.assertEqual(call("orders", "--db", self.db, "--csv", target)[0], 0)
        self.assertEqual(len(target.read_text().splitlines()), 7)

    def test_without_stock_file(self):
        (self.folder / "stock.csv").unlink()
        call("load", self.folder, "--db", self.db)
        code, _, err = call("orders", "--db", self.db)
        self.assertEqual(code, 1)
        self.assertIn("load a stock.csv", err)

    def test_tradeoff_marks_one_lowest_cost(self):
        call("load", self.folder, "--db", self.db)
        code, out, _ = call("tradeoff", "--db", self.db)
        self.assertEqual(code, 0)
        self.assertEqual(out.count("lowest"), 1)


if __name__ == "__main__":
    unittest.main()
