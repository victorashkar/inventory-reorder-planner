import random
import unittest

from stockplan import evaluate
from stockplan.planner import POLICIES
from tests.test_planner import noisy, situation


class ReplayTests(unittest.TestCase):
    def test_plans_never_see_the_future(self):
        past, future = noisy(1), noisy(2, 90)
        seen = []

        def spy(now):
            seen.append(list(now.demand))
            return POLICIES["demand_spread"](now)

        POLICIES["spy"] = spy
        try:
            evaluate.replay(situation(past), future, "spy", warmup=0)
        finally:
            del POLICIES["spy"]
        self.assertEqual(seen, [past + future[:n] for n in (0, 28, 56, 84)])

    def test_same_seed_repeats_and_other_seed_differs(self):
        now, future = situation(noisy()), noisy(5, 150)
        first = evaluate.replay(now, future, "forecast_error", seed=1)
        self.assertEqual(first, evaluate.replay(now, future, "forecast_error", seed=1))
        self.assertNotEqual(first, evaluate.replay(now, future, "forecast_error", seed=2))

    def test_replanning_follows_a_demand_jump(self):
        rng = random.Random(4)
        past = [rng.randrange(4, 8) for _ in range(300)]
        future = [rng.randrange(14, 18) for _ in range(150)]
        often = evaluate.replay(situation(past), future, "demand_spread", replan_days=14)
        never = evaluate.replay(situation(past), future, "demand_spread", replan_days=999)
        self.assertGreater(often.fill_rate, never.fill_rate)

    def test_combine_adds_up(self):
        one = evaluate.replay(situation(noisy()), noisy(5, 150), "forecast_error")
        two = evaluate.combine([one, one])
        self.assertEqual(two.days, 2 * one.days)
        self.assertAlmostEqual(two.total_cost, 2 * one.total_cost)
        self.assertAlmostEqual(two.fill_rate, one.fill_rate)


if __name__ == "__main__":
    unittest.main()
