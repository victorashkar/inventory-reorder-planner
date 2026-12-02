import random
import unittest

from stockplan import evaluate
from stockplan.planner import POLICIES
from tests.test_planner import noisy, situation


def demand_seen(past, future):
    """The demand each plan of a replay was made from."""
    seen = []

    def spy(now):
        seen.append(list(now.demand))
        return POLICIES["demand_spread"](now)

    POLICIES["spy"] = spy
    try:
        evaluate.replay(situation(past), future, "spy", warmup=0)
    finally:
        del POLICIES["spy"]
    return seen


class ReplayTests(unittest.TestCase):
    def test_plans_never_see_the_future(self):
        past, future = noisy(1), noisy(2, 90)
        self.assertEqual(demand_seen(past, future), [past + future[:n] for n in (0, 28, 56, 84)])

    def test_plans_see_sales_not_the_demand_that_was_lost(self):
        # A rush of 1,000 on day 30 empties the shelf; the plans after it see what was
        # sold that day, not the 1,000 the simulator knows were wanted.
        past, future = [10.0] * 200, [10.0] * 30 + [1000.0] + [10.0] * 40
        trace = []
        evaluate.replay(situation(past), future, "demand_spread", warmup=0, trace=trace)
        sold = trace[30].wanted - trace[30].short
        self.assertGreater(trace[30].short, 0)
        later = demand_seen(past, future)[2]
        self.assertEqual(later[230], sold)
        self.assertLess(later[230], 1000)

    def test_slower_supplier_means_later_deliveries(self):
        now, future = situation([10.0] * 300, lead_days=(10, 10, 10)), [10.0] * 120
        for slower, lead in ((1.0, 10), (1.5, 15)):
            trace = []
            evaluate.replay(now, future, "demand_spread", warmup=0, trace=trace, slower=slower)
            ordered = [day for day, record in enumerate(trace) if record.ordered]
            received = [day for day, record in enumerate(trace) if record.received]
            with self.subTest(slower):
                self.assertEqual(received[0] - ordered[0], lead)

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

    def test_replay_all_adds_up_every_item_and_counts_the_steps(self):
        pairs = [(situation(noisy(1)), noisy(5, 100)), (situation(noisy(2)), noisy(6, 100))]
        steps = []
        found = evaluate.replay_all(pairs, step=lambda: steps.append(1))
        self.assertEqual(list(found), list(POLICIES))
        self.assertEqual(len(steps), 2 * len(POLICIES))
        self.assertEqual(found["resampled"], evaluate.combine(
            [evaluate.replay(now, future, "resampled") for now, future in pairs]))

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
