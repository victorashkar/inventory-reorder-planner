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


if __name__ == "__main__":
    unittest.main()
