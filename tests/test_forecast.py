import math
import unittest

from stockplan import forecast as fc


class BaselineTests(unittest.TestCase):
    def test_moving_average_only_sees_its_window(self):
        self.assertEqual(fc.moving_average([100] * 10 + [2] * 28, 3), [2, 2, 2])

    def test_moving_average_of_nothing_is_zero(self):
        self.assertEqual(fc.moving_average([], 2), [0, 0])

    def test_last_week_continues_the_cycle(self):
        self.assertEqual(fc.last_week([9, 9, 1, 2, 3, 4, 5, 6, 7], 9),
                         [1, 2, 3, 4, 5, 6, 7, 1, 2])

    def test_last_week_falls_back_when_history_is_short(self):
        self.assertEqual(fc.last_week([2, 4], 2), [3, 3])


class SmoothingTests(unittest.TestCase):
    def test_constant_demand_is_forecast_exactly(self):
        for value in fc.exponential_smoothing([6] * 100, 3):
            self.assertAlmostEqual(value, 6)

    def test_hand_worked_level(self):
        level, error = fc._smooth([10] * 28 + [20], 0.5)
        self.assertEqual((level, error), (15, 100))

    def test_follows_a_jump_but_ignores_pure_noise(self):
        jumped = fc.exponential_smoothing([5] * 60 + [15] * 60, 1)[0]
        self.assertGreater(jumped, 14.5)
        noisy = fc.exponential_smoothing([0, 10] * 100, 1)[0]
        self.assertAlmostEqual(noisy, 5, delta=0.5)

    def test_empty_history(self):
        self.assertEqual(fc.exponential_smoothing([], 2), [0, 0])


class WeekdayTests(unittest.TestCase):
    WEEK = [1, 2, 3, 4, 5, 6, 7]

    def test_factors_average_to_one(self):
        self.assertAlmostEqual(sum(fc.weekday_factors(self.WEEK * 20)), 7)

    def test_pattern_continues_from_the_middle_of_a_week(self):
        history = self.WEEK * 20 + [1, 2, 3]
        predicted = fc.weekday_smoothing(history, 5)
        for value, expected in zip(predicted, [4, 5, 6, 7, 1]):
            self.assertAlmostEqual(value, expected, delta=0.1)

    def test_weekday_that_never_sells_stays_zero(self):
        predicted = fc.weekday_smoothing([0, 5, 5, 5, 5, 5, 5] * 20, 7)
        self.assertEqual(predicted[0], 0)
        self.assertGreater(predicted[1], 4)

    def test_short_or_empty_history_has_no_pattern(self):
        self.assertEqual(fc.weekday_factors([3, 4]), [1.0] * 7)
        self.assertEqual(fc.weekday_smoothing([], 2), [0, 0])


class TrendTests(unittest.TestCase):
    def test_constant_demand_has_no_slope(self):
        for value in fc.damped_trend([4] * 80, 10):
            self.assertAlmostEqual(value, 4)

    def test_growth_is_continued_but_slows_down(self):
        predicted = fc.damped_trend([day * 0.1 for day in range(400)], 30)
        self.assertGreater(predicted[-1], predicted[0])
        self.assertLess(predicted[-1] - predicted[-2], predicted[1] - predicted[0])

    def test_never_negative_when_demand_collapses(self):
        predicted = fc.damped_trend([max(0, 50 - day) for day in range(60)], 60)
        self.assertGreaterEqual(min(predicted), 0)


class IntermittentTests(unittest.TestCase):
    def test_regular_bursts(self):
        # 10 units every 5 days is 2 a day, times the 0.95 correction.
        self.assertAlmostEqual(fc.intermittent([0, 0, 0, 0, 10] * 30, 1)[0], 1.9)

    def test_trailing_zeros_do_not_change_the_forecast(self):
        history = [0, 0, 6] * 20
        self.assertEqual(fc.intermittent(history, 1), fc.intermittent(history + [0] * 5, 1))

    def test_item_that_never_sold(self):
        self.assertEqual(fc.intermittent([0] * 50, 3), [0, 0, 0])


class ContractTests(unittest.TestCase):
    def test_every_method_returns_the_horizon_and_no_negatives(self):
        for name, method in fc.METHODS.items():
            for history in ([], [3], [0] * 40, [1, 5, 0] * 50):
                with self.subTest(name, size=len(history)):
                    predicted = method(history, 11)
                    self.assertEqual(len(predicted), 11)
                    self.assertGreaterEqual(min(predicted), 0)


class LastYearTests(unittest.TestCase):
    def test_by_hand(self):
        # A year ago: 28 days of 10 (the base), then 14 days of 10 and 14 of 20.
        # Now the level is 30. For the first day ahead the four weeks centred a year
        # ago are 14 days of the base and the 14 days of 10: index 1, forecast 30.
        # For day 15 ahead they are 14 days of 10 and 14 of 20: index 1.5, forecast 45.
        history = [10.0] * 42 + [20.0] * 14 + [30.0] * (364 - 28)
        found = fc.last_year(history, 15)
        self.assertEqual(len(history), 364 + 28)
        self.assertAlmostEqual(found[0], 30)
        self.assertAlmostEqual(found[14], 45)

    def test_index_is_limited_to_double_and_half(self):
        rising = [1.0] * 28 + [50.0] * 336 + [10.0] * 28
        self.assertAlmostEqual(fc.last_year(rising, 20)[19], 20)
        falling = [100.0] * 28 + [1.0] * 336 + [10.0] * 28
        self.assertAlmostEqual(fc.last_year(falling, 20)[19], 5)

    def test_constant_demand_stays_constant(self):
        self.assertEqual(fc.last_year([6.0] * 500, 30), [6.0] * 30)

    def test_horizon_longer_than_a_year_stays_inside_the_history(self):
        self.assertEqual(len(fc.last_year([6.0] * 400, 380)), 380)

    def test_under_a_year_falls_back(self):
        history = [float(day % 5) for day in range(200)]
        self.assertEqual(fc.last_year(history, 9), fc.moving_average(history, 9))

    def test_nothing_sold_last_year(self):
        self.assertEqual(fc.last_year([0.0] * 364 + [7.0] * 28, 3), [7.0] * 3)

    def test_beats_the_moving_average_on_a_yearly_wave(self):
        wave = [100 + 50 * math.sin(2 * math.pi * day / 364) for day in range(800)]
        actual = sum(wave[740:800])
        miss = abs(sum(fc.last_year(wave[:740], 60)) - actual)
        plain = abs(sum(fc.moving_average(wave[:740], 60)) - actual)
        self.assertLess(miss, plain / 10)


class FadingIntermittentTests(unittest.TestCase):
    def test_by_hand(self):
        # First sale on day 2: size 10, chance 1/2. Day 3 without a sale: chance
        # 0.5 * 0.95 = 0.475. Day 4 sells 20: size 11, chance 0.475 + 0.05 * 0.525.
        found = fc.fading_intermittent([0, 10, 0, 20], 2)
        self.assertAlmostEqual(found[0], 11 * 0.50125)
        self.assertEqual(found[0], found[1])

    def test_fades_by_5_percent_a_day_without_a_sale(self):
        history = [0, 0, 6] * 20
        before, after = (fc.fading_intermittent(h, 1)[0] for h in (history, history + [0] * 60))
        self.assertAlmostEqual(after, before * 0.95**60)
        self.assertEqual(fc.intermittent(history, 1), fc.intermittent(history + [0] * 60, 1))

    def test_item_that_never_sold(self):
        self.assertEqual(fc.fading_intermittent([0] * 50, 3), [0, 0, 0])



class CombinedTests(unittest.TestCase):
    def test_is_the_average_of_its_three_methods(self):
        history = [float(day % 7 + day // 30) for day in range(200)]
        parts = [fc.exponential_smoothing(history, 9), fc.weekday_smoothing(history, 9),
                 fc.damped_trend(history, 9)]
        for step, value in enumerate(fc.combined(history, 9)):
            self.assertAlmostEqual(value, sum(part[step] for part in parts) / 3)

    def test_constant_demand_is_forecast_exactly(self):
        for value in fc.combined([6.0] * 100, 5):
            self.assertAlmostEqual(value, 6.0)

if __name__ == "__main__":
    unittest.main()
