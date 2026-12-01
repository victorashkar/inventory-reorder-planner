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
        first = evaluate.replay(now, future, "forecast_error", seeds=[1])
        self.assertEqual(first, evaluate.replay(now, future, "forecast_error", seeds=[1]))
        self.assertNotEqual(first, evaluate.replay(now, future, "forecast_error", seeds=[2]))

    def test_several_seeds_equal_the_sum_of_single_runs(self):
        now, future = situation(noisy()), noisy(5, 150)
        both = evaluate.replay(now, future, "fill_rate", seeds=[1, 2])
        parts = [evaluate.replay(now, future, "fill_rate", seeds=[k]) for k in (1, 2)]
        self.assertEqual(both, evaluate.combine(parts))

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

    def test_average_stock_of_the_same_run_twice_is_not_doubled(self):
        one = evaluate.replay(situation(noisy()), noisy(5, 150), "forecast_error")
        self.assertGreater(one.average_on_hand, 0)
        self.assertAlmostEqual(evaluate.combine([one, one]).average_on_hand,
                               one.average_on_hand)

    def test_replay_that_only_warms_up_is_refused(self):
        with self.assertRaisesRegex(ValueError, "not counted"):
            evaluate.replay(situation(noisy()), noisy(5, 60), "forecast_error")


if __name__ == "__main__":
    unittest.main()
