import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from stockplan import database as dbm
from stockplan import loading
from stockplan.cli import main
from stockplan.online_retail import SAMPLE_FOLDER
from stockplan.planner import protection_days
from stockplan.portfolio import situations, split_for_replay
from stockplan.results import CHOSEN, ForecastError, forecast_errors, year_on_year
from stockplan.settings import Settings
from tests.test_planner import situation


def flat_two(history, horizon):
    return [2.0] * horizon


def last_day(history, horizon):
    return [history[-1]] * horizon


class HandWorkedTests(unittest.TestCase):
    def test_forecast_errors(self):
        # Known history 1, 3, 1, 3, ... ends on a 3. Every 2-day total in it is 4, so the
        # backtest picks flat_two (always right) over last_day (2 or 6, always 2 off).
        # Hidden days 1, 1, 3, 3 make two windows, with actual totals 2 and 6 (sum 8):
        #   flat_two  forecasts 4 and 4: misses +2, -2  -> WAPE 4/8, bias 0
        #   last_day  sees 3 then 1:  6 and 2: misses +4, -4  -> WAPE 8/8, bias 0
        # The second window of last_day sees the hidden 1 before it, not the 3 after.
        pair = (situation([1.0, 3.0] * 50), [1.0, 1.0, 3.0, 3.0])
        found = {e.method: e for e in forecast_errors(
            [pair], 2, {"last_day": last_day, "flat_two": flat_two})}
        self.assertEqual(list(found), ["last_day", "flat_two", CHOSEN])
        self.assertEqual((found["flat_two"].wape, found["flat_two"].bias), (0.5, 0.0))
        self.assertEqual((found["last_day"].wape, found["last_day"].bias), (1.0, 0.0))
        self.assertEqual(found[CHOSEN], ForecastError(CHOSEN, 0.5, 0.0, 2))

    def test_bias_sign(self):
        # Always 2 a day against 1 a day: 4 units forecast for 2 sold, twice; too high.
        pair = (situation([1.0] * 100), [1.0] * 4)
        (error, _) = forecast_errors([pair], 2, {"flat_two": flat_two})
        self.assertEqual((error.wape, error.bias, error.windows), (1.0, 1.0, 2))

    def test_no_hidden_demand_is_an_error(self):
        with self.assertRaises(ValueError):
            forecast_errors([(situation([1.0] * 100), [0.0] * 4)], 2, {"flat_two": flat_two})

    def test_year_on_year(self):
        # 0, 1, ..., 399: the last 10 days are 390..399 (3,945); 365 days earlier
        # they are 25..34 (295). A product only 370 days old: 10 now, and a year
        # earlier only its first 5 days fall in the window (5).
        cases = [situation([float(d) for d in range(400)]), situation([1.0] * 370)]
        self.assertEqual(year_on_year(cases, 10), (3945 + 10, 295 + 5))


class RealSalesTests(unittest.TestCase):
    """The numbers in the README Results section, measured on the packaged extract."""

    @classmethod
    def setUpClass(cls):
        db = dbm.connect()
        loading.load_folder(db, SAMPLE_FOLDER)
        cls.cases = situations(db, Settings())
        db.close()
        cls.pairs = split_for_replay(cls.cases, 240)

    def test_forecast_errors(self):
        horizon = protection_days(self.pairs[0][0], review_days=1)
        self.assertEqual(horizon, 10)
        found = {e.method: (round(e.wape * 100, 1), round(e.bias * 100, 1))
                 for e in forecast_errors(self.pairs, horizon)}
        self.assertEqual(found["last_week"], (59.9, -2.9))
        self.assertEqual(found["smoothing"], (48.4, -10.7))
        self.assertEqual(found["weekday_smoothing"], (46.0, -22.1))
        self.assertEqual(found["last_year"], (58.5, 7.8))
        self.assertEqual(found[CHOSEN], (50.2, -9.0))
        self.assertTrue(all(bias < 0 for name, (_, bias) in found.items()
                            if name != "last_year"))

    def test_demand_fell_on_the_year_and_rose_towards_christmas(self):
        self.assertEqual(year_on_year(self.cases, 240), (236780, 264006))
        self.assertEqual(sum(sum(hidden[:60]) for _, hidden in self.pairs), 48790)
        self.assertEqual(sum(sum(hidden[-60:]) for _, hidden in self.pairs), 86668)


class ReportTests(unittest.TestCase):
    def test_report_on_other_files(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "data"
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                main(["generate", str(folder), "--skus", "3", "--days", "400"])
                code = main(["results", "--folder", str(folder), "--days", "100",
                             "--repeats", "1"])
            self.assertEqual(code, 0)
            text = out.getvalue()
            self.assertIn("3 products", text)
            self.assertIn(f"| {CHOSEN} |", text)
            self.assertIn("| resampled |", text)
            self.assertIn("40 counted days, 1 delivery draws", text)


if __name__ == "__main__":
    unittest.main()
