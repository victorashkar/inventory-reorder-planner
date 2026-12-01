import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from stockplan.cli import main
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


if __name__ == "__main__":
    unittest.main()
