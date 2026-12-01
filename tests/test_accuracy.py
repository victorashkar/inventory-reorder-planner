import unittest

from stockplan.accuracy import backtest, backtest_origins
from stockplan.forecast import moving_average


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


if __name__ == "__main__":
    unittest.main()
