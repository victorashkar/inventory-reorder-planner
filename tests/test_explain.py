import unittest
from dataclasses import replace

from stockplan.explain import METHOD_WORDS, explain
from stockplan.forecast import METHODS
from stockplan.models import LeadTime
from stockplan.planner import POLICIES, Plan
from stockplan.policy import FixedQuantity
from tests.test_planner import ITEM, noisy, situation


def steps(now, policy):
    plan = POLICIES[policy](now)
    return plan, {step.name: step for step in explain(now, plan, policy)}


class ExplainTests(unittest.TestCase):
    def test_numbers_by_hand(self):
        # 10 a day for 10 days; risks 30 and 10 x 4 = 40 make 50; z for 97.5% is 1.96.
        now = replace(situation([10] * 400, service=0.975), lead=LeadTime(9, 4, 5))
        plan = Plan("smoothing", 10.0, 98.0, FixedQuantity(198.0, 383), 10, 30.0, 50.0, 0.975)
        found = {step.name: step for step in explain(now, plan, "forecast_error")}
        self.assertEqual(found["Expected demand in those days"].result, "100.0")
        self.assertEqual(found["Delivery risk"].result, "40.0")
        self.assertEqual(found["Both risks"].how, "square root of (30.0^2 + 40.0^2)")
        self.assertEqual(found["Safety stock"].how, "z = 1.96 for 97.5% x 50.0")
        self.assertEqual(found["Reorder point"].how, "100.0 + 98.0")
        # sqrt(2 x 3650 x 20 / (5 x 0.25)) = sqrt(116800)
        self.assertEqual(found["Economic order quantity"].result, "341.8")

    def test_quantity_discount_shows_each_price(self):
        cheaper = replace(ITEM, price_breaks=((600, 4.9),))
        now = situation([10] * 400, lead_days=(9, 9, 9), item=cheaper)
        _, found = steps(now, "forecast_error")
        self.assertEqual(found["Order size"].result, "342")
        # 3650 x 5 + 3650 / 342 x 20 + 171 x 1.25 = 18,250 + 213.45 + 213.75
        # 3650 x 4.9 + 3650 / 600 x 20 + 300 x 1.225 = 17,885 + 121.67 + 367.50
        self.assertIn("342 at 5: 18,677; 600 at 4.9: 18,374", found["Quantity discount"].how)
        self.assertEqual(found["Quantity discount"].result, "600")
        self.assertNotIn("Quantity discount", steps(situation([10] * 400), "forecast_error")[1])
        too_big = replace(cheaper, price_breaks=((5000, 4.9),))
        _, found = steps(situation([10] * 400, lead_days=(9, 9, 9), item=too_big), "forecast_error")
        self.assertIn("first break, 5000 units, is above the limit", found["Quantity discount"].how)

    def test_shelf_life_step(self):
        now = situation([10] * 400, lead_days=(9, 9, 9), item=replace(ITEM, shelf_life=20))
        _, found = steps(now, "forecast_error")
        self.assertEqual(found["Most that sells in time"].how, "10.00 a day x 20 days of shelf "
                         "life - 0.0 safety stock, which is sold first")
        self.assertEqual(found["Order size"].how, "limited to 200, rounded up to packs of 1, "
                         "at least 1")
        self.assertNotIn("Warning", found)

    def test_packs_bigger_than_the_shelf_life_allows_are_a_warning(self):
        spoiling = replace(ITEM, shelf_life=20, pack_size=144)
        _, found = steps(situation([10] * 400, lead_days=(9, 9, 9), item=spoiling), "forecast_error")
        self.assertEqual((found["Order size"].result, found["Warning"].result), ("288", "88 over"))

    def test_every_policy_ends_in_its_own_rule(self):
        now = situation(noisy())
        for policy in POLICIES:
            plan, found = steps(now, policy)
            with self.subTest(policy):
                if policy == "weekly_review":
                    self.assertEqual(found["Order up to"].result, f"{plan.rule.target:.1f}")
                else:
                    self.assertEqual(found["Reorder point"].result,
                                     f"{plan.rule.reorder_point:.1f}")
                    self.assertEqual(found["Order size"].result, str(plan.rule.quantity))
                self.assertEqual(found["Safety stock"].result, f"{plan.safety_stock:.1f}")

    def test_order_limited_to_90_days_says_so(self):
        _, found = steps(situation(noisy(), item=replace(ITEM, order_cost=5000)), "forecast_error")
        self.assertIn("limited to 90 days", found["Order size"].how)
        _, found = steps(situation(noisy()), "forecast_error")
        self.assertNotIn("limited", found["Order size"].how)

    def test_cost_balance_shows_where_the_service_level_comes_from(self):
        plan, found = steps(situation(noisy()), "cost_balance")
        self.assertEqual(found["Service level"].result, f"{plan.service:.1%}")
        _, found = steps(situation(noisy(), item=replace(ITEM, unit_price=5)), "cost_balance")
        self.assertIn("no margin", found["Safety stock"].how)

    def test_item_without_demand(self):
        _, found = steps(situation([0] * 100), "forecast_error")
        self.assertEqual(list(found), ["Demand"])

    def test_every_forecast_method_has_words(self):
        self.assertLessEqual(set(METHODS), set(METHOD_WORDS))


if __name__ == "__main__":
    unittest.main()
