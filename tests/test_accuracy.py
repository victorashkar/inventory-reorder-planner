import unittest

from stockplan.accuracy import backtest, backtest_origins, choose_method
from stockplan.forecast import METHODS, moving_average


class OriginTests(unittest.TestCase):
    def test_last_origin_leaves_exactly_one_horizon(self):
        origins = backtest_origins(200, 10, tests=5)
        self.assertEqual(origins[-1], 190)
        self.assertEqual(len(origins), 5)
        self.assertGreaterEqual(origins[0], 84)

    def test_too_short(self):
        self.assertEqual(backtest_origins(90, 10), [])

    def test_exactly_one_possible_origin(self):
        self.assertEqual(backtest_origins(94, 10), [84])


class BacktestTests(unittest.TestCase):
    def test_perfect_forecast_scores_zero(self):
        score = backtest(moving_average, [5] * 150, 7)
        self.assertEqual((score.rmse, score.wape, score.bias), (0, 0, 0))

    def test_known_error(self):
        # Always predicts 6 a day when 5 is sold: 10 units too many over 10 days.
        score = backtest(lambda past, n: [6] * n, [5] * 150, 10)
        self.assertAlmostEqual(score.rmse, 10)
        self.assertAlmostEqual(score.wape, 0.2)
        self.assertAlmostEqual(score.bias, 0.2)

    def test_method_never_sees_the_future(self):
        demand = list(range(200))
        def spy(past, horizon):
            self.assertEqual(past, demand[:len(past)])
            self.assertLessEqual(len(past) + horizon, len(demand))
            return [0] * horizon
        self.assertEqual(backtest(spy, demand, 9, tests=4).tests, 4)

    def test_no_demand_at_all_does_not_divide_by_zero(self):
        self.assertEqual(backtest(moving_average, [0] * 150, 7).wape, 0)

    def test_short_history_is_an_error(self):
        with self.assertRaises(ValueError):
            backtest(moving_average, [1] * 20, 7)


class ChooseTests(unittest.TestCase):
    def test_weekday_pattern_picks_a_method_that_knows_weekdays(self):
        name, score = choose_method(METHODS, [1, 1, 1, 1, 9, 9, 1] * 40 + [1, 1], 4)
        self.assertIn(name, ("last_week", "weekday_smoothing"))
        self.assertLess(score.wape, 0.05)

    def test_level_jump_does_not_pick_a_slow_method(self):
        _, score = choose_method(METHODS, [2] * 150 + [20] * 60, 7)
        slow = backtest(lambda past, n: [sum(past) / len(past)] * n,
                        [2] * 150 + [20] * 60, 7)
        self.assertLess(score.rmse, slow.rmse)

    def test_short_history_falls_back(self):
        name, score = choose_method(METHODS, [1, 3] * 10, 4)
        self.assertEqual((name, score.tests), ("moving_average", 0))
        self.assertAlmostEqual(score.rmse, 2)  # daily std 1, times sqrt(4)


class TrackingSignalTests(unittest.TestCase):
    def test_always_too_high_reaches_the_number_of_tests(self):
        score = backtest(lambda past, n: [6] * n, [5] * 250, 10, tests=12)
        self.assertAlmostEqual(score.mae, 10)
        self.assertAlmostEqual(score.tracking_signal, 12)

    def test_always_too_low_is_negative(self):
        score = backtest(lambda past, n: [4] * n, [5] * 250, 10, tests=12)
        self.assertAlmostEqual(score.tracking_signal, -12)

    def test_errors_that_cancel_out_give_zero(self):
        # Origins are 10 days apart, so the forecast is 10 too high, then 10 too low.
        def swinging(past, horizon):
            return [6 if len(past) // 10 % 2 else 4] * horizon
        score = backtest(swinging, [5] * 250, 10, tests=12)
        self.assertEqual((score.tests, score.mae), (12, 10))
        self.assertAlmostEqual(score.tracking_signal, 0)

    def test_perfect_forecast_is_zero(self):
        self.assertEqual(backtest(moving_average, [5] * 150, 7).tracking_signal, 0)


if __name__ == "__main__":
    unittest.main()
