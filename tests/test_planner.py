import math
import random
import unittest
from dataclasses import replace

from stockplan.models import Item, LeadTime
from stockplan.planner import POLICIES, Situation

ITEM = Item("A", "S", unit_cost=5, unit_price=9, order_cost=20)


def situation(demand, lead_days=(8, 10, 12), item=ITEM, **options):
    average = sum(lead_days) / len(lead_days)
    std = (sum((d - average) ** 2 for d in lead_days) / max(1, len(lead_days) - 1)) ** 0.5
    return Situation(item, demand, LeadTime(average, std, len(lead_days)),
                     list(lead_days), **options)


def noisy(seed=1, days=400):
    rng = random.Random(seed)
    return [rng.randrange(0, 21) for _ in range(days)]


class PlannerTests(unittest.TestCase):
    def test_certain_world_needs_no_safety_stock(self):
        now = situation([10] * 400, lead_days=(9, 9, 9))
        for name in ("demand_spread", "forecast_error", "fill_rate", "resampled"):
            plan = POLICIES[name](now)
            with self.subTest(name):
                self.assertAlmostEqual(plan.safety_stock, 0, places=6)
                self.assertAlmostEqual(plan.rule.reorder_point, 100, places=6)

    def test_quantity_discount_changes_the_order_size_not_the_reorder_point(self):
        now = situation([10] * 400, lead_days=(9, 9, 9))
        cheaper = replace(now, item=replace(ITEM, price_breaks=((600, 4.9),)))
        for name in ("forecast_error", "demand_spread", "cost_balance"):
            plain, discounted = POLICIES[name](now).rule, POLICIES[name](cheaper).rule
            with self.subTest(name):
                self.assertEqual((plain.quantity, discounted.quantity), (342, 600))
                self.assertAlmostEqual(plain.reorder_point, discounted.reorder_point)

    def test_shelf_life_limits_the_order(self):
        # 10 a day, no uncertainty: 20 days of shelf life sell 200 units, below the EOQ 342.
        steady = situation([10] * 400, lead_days=(9, 9, 9), item=replace(ITEM, shelf_life=20))
        for name in ("forecast_error", "fill_rate", "cost_balance", "resampled"):
            with self.subTest(name):
                self.assertEqual(POLICIES[name](steady).rule.quantity, 200)

    def test_safety_stock_is_sold_first_and_takes_part_of_the_shelf_life(self):
        now = situation(noisy(), item=replace(ITEM, shelf_life=20))
        for name in ("demand_spread", "forecast_error", "fill_rate", "cost_balance"):
            plan = POLICIES[name](now)
            with self.subTest(name):
                self.assertGreater(plan.safety_stock, 0)
                self.assertEqual(plan.rule.quantity,
                                 math.ceil(plan.daily_demand * 20 - plan.safety_stock))

    def test_dearer_lost_sales_raise_the_cost_balance_service(self):
        now = situation(noisy())
        plans = [POLICIES["cost_balance"](replace(now, lost_sale_multiple=m)) for m in (1, 3)]
        self.assertLess(plans[0].service, plans[1].service)
        # 1 - h Q / (h Q + 3 x margin x D): margin 4, so three times as much at risk.
        hold = 5 * 0.25 * plans[1].rule.quantity
        self.assertAlmostEqual(plans[1].service,
                               1 - hold / (hold + 12 * plans[1].daily_demand * 365))

    def test_weekly_review_also_covers_the_week(self):
        now = situation([10] * 400, lead_days=(9, 9, 9))
        self.assertAlmostEqual(POLICIES["weekly_review"](now).rule.target, 160)

    def test_higher_service_means_higher_reorder_point(self):
        now = situation(noisy())
        for name in ("demand_spread", "forecast_error", "fill_rate", "resampled"):
            points = [POLICIES[name](replace(now, service=s)).rule.reorder_point
                      for s in (0.85, 0.95, 0.99)]
            with self.subTest(name):
                self.assertEqual(points, sorted(points))
                self.assertLess(points[0], points[2])

    def test_unreliable_supplier_needs_more_safety_stock(self):
        demand = noisy()
        for name in ("demand_spread", "forecast_error"):
            steady = POLICIES[name](situation(demand, (10, 10, 10)))
            erratic = POLICIES[name](situation(demand, (2, 10, 18)))
            with self.subTest(name):
                self.assertGreater(erratic.safety_stock, steady.safety_stock)

    def test_quantities_are_whole_packs(self):
        boxed = replace(ITEM, pack_size=12, min_order=24)
        for name in POLICIES:
            rule = POLICIES[name](situation(noisy(), item=boxed)).rule
            quantity = getattr(rule, "quantity", 24)
            with self.subTest(name):
                self.assertEqual(quantity % 12, 0)
                self.assertGreaterEqual(quantity, 24)

    def test_item_that_never_sells_is_never_ordered(self):
        for name, policy in POLICIES.items():
            rule = policy(situation([0] * 400)).rule
            with self.subTest(name):
                self.assertEqual(rule.order(0), 0)

    def test_new_item_with_three_weeks_of_sales(self):
        for name, policy in POLICIES.items():
            with self.subTest(name):
                self.assertGreater(policy(situation(noisy(days=21))).daily_demand, 0)


class CostBalanceTests(unittest.TestCase):
    def test_more_margin_means_more_safety_stock(self):
        low = POLICIES["cost_balance"](situation(noisy(), item=replace(ITEM, unit_price=5.5)))
        high = POLICIES["cost_balance"](situation(noisy(), item=replace(ITEM, unit_price=15)))
        self.assertGreater(high.safety_stock, low.safety_stock)

    def test_no_margin_means_no_safety_stock(self):
        plan = POLICIES["cost_balance"](situation(noisy(), item=replace(ITEM, unit_price=5)))
        self.assertEqual(plan.safety_stock, 0)

    def test_the_typed_service_target_is_not_used(self):
        plans = [POLICIES["cost_balance"](situation(noisy(), service=s)) for s in (0.8, 0.99)]
        self.assertEqual(plans[0], plans[1])


class PlanStepsTests(unittest.TestCase):
    def test_steps_add_up_to_the_rule(self):
        now = situation(noisy())
        for name in ("demand_spread", "forecast_error", "fill_rate", "cost_balance",
                     "weekly_review"):
            plan = POLICIES[name](now)
            with self.subTest(name):
                self.assertAlmostEqual(plan.expected + plan.safety_stock, plan.rule.level)
                self.assertAlmostEqual(plan.spread**2 - plan.demand_error**2,
                                       (plan.daily_demand * now.lead.std) ** 2)

    def test_safety_stock_is_z_times_the_spread(self):
        plan = POLICIES["forecast_error"](situation(noisy(), service=0.975))
        self.assertAlmostEqual(plan.safety_stock, 1.95996 * plan.spread, places=3)

    def test_weekly_review_protects_six_days_longer_than_daily(self):
        now = situation(noisy())
        self.assertEqual(POLICIES["weekly_review"](now).period,
                         POLICIES["forecast_error"](now).period + 6)


if __name__ == "__main__":
    unittest.main()
