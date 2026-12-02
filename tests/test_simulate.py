import random
import unittest

from stockplan.models import Item
from stockplan.policy import FixedQuantity, OrderUpTo
from stockplan.simulate import simulate

ITEM = Item("A", "S", unit_cost=10, unit_price=16, order_cost=20)


def run(demand, rule, lead=2, start=0, item=ITEM, **options):
    return simulate(item, demand, lambda day: rule, lambda: lead, start, **options)


class HandWorkedTests(unittest.TestCase):
    def test_exact_days(self):
        # Start 10, sell 4 a day, order 8 at or below 4, two days to deliver.
        # day 0: 10->6. day 1: 6->2, order. day 2: 2->0, two short.
        # day 3: four short, delivery of 8 received. day 4: 8->4, order.
        result = run([4] * 5, FixedQuantity(4, 8), start=10, holding_rate=0.365)
        self.assertEqual((result.demanded, result.short), (20, 6))
        self.assertEqual((result.stockout_days, result.orders), (2, 2))
        self.assertEqual((result.cycles, result.clean_cycles), (1, 0))
        self.assertAlmostEqual(result.average_on_hand, (6 + 2 + 0 + 0 + 4) / 5)
        self.assertAlmostEqual(result.holding_cost, 12 * 10 * 0.001)
        self.assertEqual((result.order_cost, result.lost_sales), (40, 36))
        self.assertAlmostEqual(result.total_cost, 76.12)
        self.assertAlmostEqual(result.fill_rate, 0.7)

    def test_lost_sale_cost_replaces_the_margin(self):
        result = run([4] * 5, FixedQuantity(4, 8), start=10, lost_sale_cost=15)
        self.assertEqual(result.lost_sales, 6 * 15)

    def test_discount_is_taken_off_the_total(self):
        # The same days with every unit 1.00 cheaper from 8 on: two orders of 8 save 16.
        cheaper = Item("A", "S", 10, 16, 20, price_breaks=((8, 9.0),))
        result = run([4] * 5, FixedQuantity(4, 8), start=10, holding_rate=0.365, item=cheaper)
        self.assertEqual(result.discount, 16)
        self.assertAlmostEqual(result.total_cost, 76.12 - 16)

    def test_protection_period_is_exactly_lead_plus_review(self):
        """S = (L + R) * daily demand is just enough; one unit less is not."""
        for lead in (1, 3, 8):
            for review in (1, 5, 7):
                need = (lead + review) * 2
                # Day 0 sells 2 before the first review, hence start = need.
                enough = run([2] * 200, OrderUpTo(need, review), lead, start=need)
                less = run([2] * 200, OrderUpTo(need - 1, review), lead, start=need)
                with self.subTest(lead=lead, review=review):
                    self.assertEqual(enough.short, 0)
                    self.assertGreater(less.short, 0)

    def test_backorders_are_paid_back_first(self):
        result = run([5, 0, 0, 5], OrderUpTo(5, 1), lead=1, backorders=True)
        # Day 0: 5 owed, orders 10. Day 1: 10 received, 5 repay, 5 on the shelf.
        self.assertEqual(result.short, 5)
        self.assertEqual(result.average_on_hand, (0 + 0 + 5 + 0) / 4)
        self.assertEqual(result.lost_sales, 0)

    def test_warmup_days_are_not_counted(self):
        result = run([4] * 5, FixedQuantity(4, 8), start=10, warmup=4)
        self.assertEqual((result.days, result.short, result.orders), (1, 0, 1))

    def test_orders_respect_packs(self):
        boxed = Item("A", "S", 10, 16, 20, pack_size=12)
        result = run([1], OrderUpTo(13, 1), start=0, item=boxed)
        self.assertEqual(result.orders, 1)
        self.assertEqual(run([0, 0, 0, 0], OrderUpTo(13, 1), start=0,
                             item=boxed).average_on_hand, 24 / 4)

    def test_no_demand(self):
        result = run([0] * 10, OrderUpTo(0, 1))
        self.assertEqual((result.fill_rate, result.cycle_service, result.orders), (1, 1, 0))


class ConservationTests(unittest.TestCase):
    def test_no_units_appear_or_vanish(self):
        """Start + everything delivered - everything sold = what is left."""
        rng = random.Random(6)
        for _ in range(30):
            demand = [rng.randrange(9) for _ in range(60)] + [0] * 40
            ordered = []

            class Spy(FixedQuantity):
                def order(self, position, pack_size=1, min_order=1):
                    quantity = super().order(position, pack_size, min_order)
                    ordered.append(quantity)
                    return quantity

            rule = Spy(rng.randrange(30), rng.randrange(1, 40))
            lead = rng.randrange(1, 12)
            result = run(demand, rule, lead, start=20, warmup=99)
            full = run(demand, rule, lead, start=20)
            sold = full.demanded - full.short
            # Nothing is sold in the last 40 days, so every order has arrived,
            # and the last day's stock is the one counted day of `result`.
            self.assertAlmostEqual(20 + sum(ordered) / 2 - sold, result.average_on_hand)


class TraceTests(unittest.TestCase):
    def test_days_of_the_hand_worked_example(self):
        trace = []
        run([4] * 5, FixedQuantity(4, 8), start=10, trace=trace)
        self.assertEqual([day.on_hand for day in trace], [6, 2, 0, 8, 4])
        self.assertEqual([day.short for day in trace], [0, 0, 2, 4, 0])
        self.assertEqual([day.ordered for day in trace], [0, 8, 0, 0, 8])
        self.assertEqual([day.received for day in trace], [0, 0, 0, 8, 0])

    def test_trace_adds_up_to_the_result(self):
        trace, rng = [], random.Random(3)
        demand = [rng.randrange(9) for _ in range(200)]
        result = run(demand, FixedQuantity(12, 30), lead=3, start=20, trace=trace)
        self.assertEqual(sum(day.short for day in trace), result.short)
        self.assertEqual(sum(1 for day in trace if day.ordered), result.orders)
        received = sum(day.received for day in trace)
        sold = sum(day.wanted - day.short for day in trace)
        self.assertEqual(20 + received - sold, trace[-1].on_hand)


if __name__ == "__main__":
    unittest.main()
