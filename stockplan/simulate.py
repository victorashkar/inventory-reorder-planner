"""Day-by-day stock simulation.

What happens each day, in this order:
  1. customers buy; what is not on the shelf is lost (or owed, with backorders)
  2. deliveries due today are received and can be sold from tomorrow
  3. if today is a review day, the rule sees the stock position and may order

Stock position = on hand + on order - owed to customers. An order placed on day
d with lead time L is received on day d + L, so it must last through L more days
of sales. With R days between reviews that makes a protection period of L + R.
"""

from dataclasses import dataclass
from typing import Optional

from .models import Item


@dataclass(frozen=True)
class Day:
    """What one simulated day looked like, for charts and checking by hand."""

    wanted: float
    short: float
    received: float
    ordered: float
    on_hand: float          # at the end of the day


@dataclass(frozen=True)
class Result:
    days: int
    demanded: float
    short: float            # units wanted but not on the shelf
    stockout_days: int      # days on which at least one unit was short
    cycles: int             # deliveries received
    clean_cycles: int       # cycles that ended without any shortage
    orders: int
    on_hand_days: float     # units on hand added up over all days
    holding_cost: float
    order_cost: float
    lost_sales: float       # cost of demand that found no stock
    discount: float = 0.0   # saved by paying less than the list price

    @property
    def fill_rate(self) -> float:
        return 1 - self.short / self.demanded if self.demanded else 1.0

    @property
    def average_on_hand(self) -> float:
        return self.on_hand_days / self.days if self.days else 0.0

    @property
    def cycle_service(self) -> float:
        return self.clean_cycles / self.cycles if self.cycles else 1.0

    @property
    def total_cost(self) -> float:
        return self.holding_cost + self.order_cost + self.lost_sales - self.discount


def simulate(item: Item, demand: list[float], rule_for, draw_lead_time, start_stock: float,
             holding_rate: float = 0.25, backorders: bool = False, warmup: int = 0,
             trace: Optional[list] = None, lost_sale_cost: Optional[float] = None) -> Result:
    """Run one item through `demand`.

    lost_sale_cost     what a unit of lost demand costs; the margin if not given

    rule_for(day)      returns the reorder rule in force that day
    draw_lead_time()   returns the delivery time of the next order, in days
    warmup             first days that are simulated but not counted
    trace              list that receives one Day per day, if given
    """
    on_hand, owed, on_order = float(start_stock), 0.0, 0.0
    arriving = {}  # day -> units due
    demanded = short = on_hand_sum = discount = 0.0
    stockout_days = cycles = clean_cycles = orders = 0
    cycle_is_clean = True

    for day, wanted in enumerate(demand):
        counted = day >= warmup
        # 1. sell
        sold = min(on_hand, wanted)
        missing = wanted - sold
        on_hand -= sold
        if backorders:
            owed += missing
        if missing > 0:
            cycle_is_clean = False
        if counted:
            demanded += wanted
            short += missing
            stockout_days += missing > 0
            on_hand_sum += on_hand

        # 2. receive
        received = arriving.pop(day, 0)
        if received:
            on_order -= received
            pay_back = min(owed, received)
            owed -= pay_back
            on_hand += received - pay_back
            if counted:
                cycles += 1
                clean_cycles += cycle_is_clean
            cycle_is_clean = True

        # 3. review and order
        rule = rule_for(day)
        quantity = 0
        if day % rule.review_days == 0:
            quantity = rule.order(on_hand + on_order - owed, item.pack_size, item.min_order)
            if quantity:
                due = day + max(1, draw_lead_time())
                arriving[due] = arriving.get(due, 0) + quantity
                on_order += quantity
                if counted:
                    orders += 1
                    discount += quantity * (item.unit_cost - item.price_for(quantity))

        if trace is not None:
            trace.append(Day(wanted, missing, received, quantity, on_hand))

    days = max(0, len(demand) - warmup)
    return Result(
        days=days, demanded=demanded, short=short, stockout_days=stockout_days,
        cycles=cycles, clean_cycles=clean_cycles, orders=orders,
        on_hand_days=on_hand_sum,
        holding_cost=on_hand_sum * item.unit_cost * holding_rate / 365,
        order_cost=orders * item.order_cost,
        lost_sales=0.0 if backorders else short * (
            item.unit_margin if lost_sale_cost is None else lost_sale_cost),
        discount=discount,
    )
