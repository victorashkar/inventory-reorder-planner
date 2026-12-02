"""What to order today: the stock position of each item against its rule."""

import csv
from dataclasses import dataclass
from typing import Optional, Sequence

from .models import Item
from .planner import Plan

EXCESS_DAYS = 365  # more stock than a year of demand is reported as too much


@dataclass(frozen=True)
class Proposal:
    item: Item
    on_hand: int
    on_order: int
    level: float                # reorder point, or order-up-to target
    quantity: int               # units to order now
    days_left: Optional[float]  # until the shelf is empty, counting open orders that
                                # arrive on time; None = does not sell
    status: str                 # one of STATUS
    overdue: int = 0            # units of open orders that are past their due date

    @property
    def position(self) -> int:
        return self.on_hand + self.on_order

    @property
    def value(self) -> float:
        return self.quantity * self.item.price_for(self.quantity)


STATUS = {  # in the order a planner should look at them
    "late": "Even if ordered today, the shelf is expected to be empty before it arrives.",
    "chase": "Enough is on order, but the shelf is expected to be empty before it comes: "
             "ask the supplier to deliver sooner.",
    "order": "Stock position has reached the reorder level.",
    "add": "Not due yet, but its supplier gets an order today: adding it costs less in holding "
           "than a delivery of its own later.",
    "wait": "Enough stock on hand and on order.",
    "excess": "More than a year of demand in stock or on order.",
    "no demand": "Did not sell in the history that was loaded.",
}


def days_until_empty(on_hand: float, daily: float, arrivals: Sequence[tuple[float, int]]) -> float:
    """Days until the shelf is empty, selling `daily` units a day.

    arrivals: (days from today, units) of deliveries that will come. A delivery
    helps only if it comes before the shelf is empty.
    """
    stock, today = float(on_hand), 0.0
    for due, units in sorted(arrivals):
        if stock < daily * (due - today):
            break
        stock += units - daily * (due - today)
        today = due
    return today + stock / daily


def propose(item: Item, plan: Plan, lead_days: float, on_hand: int, on_order: int,
            arrivals: Sequence[tuple[int, int]] = ()) -> Proposal:
    """Apply the plan's rule to today's stock position.

    arrivals: (days from today, units) of open orders whose due date is known.
    A due day of 0 or less has passed: that order is overdue. It still counts in
    the stock position, but the shelf is not expected to be saved by it. Units
    on order without a date are assumed to come today, as nothing better is known.
    """
    level = plan.rule.level
    position = on_hand + on_order
    daily = plan.daily_demand
    quantity = plan.rule.order(position, item.pack_size, item.min_order)
    if daily <= 0:
        return Proposal(item, on_hand, on_order, max(0.0, level), 0, None, "no demand")
    overdue = sum(units for due, units in arrivals if due <= 0)
    timely = [(due, units) for due, units in arrivals if due > 0]
    undated = on_order - overdue - sum(units for _, units in timely)
    if undated < 0:
        raise ValueError(f"{item.sku}: the open orders add up to more than on_order")
    days_left = days_until_empty(on_hand, daily, timely + [(0, undated)])
    if days_left < lead_days and quantity:
        status = "late"
    elif days_left < lead_days and on_order:
        status = "chase"
    elif quantity:
        status = "order"
    elif position > daily * EXCESS_DAYS:
        status = "excess"
    else:
        status = "wait"
    return Proposal(item, on_hand, on_order, level, quantity, days_left, status, overdue)


def by_urgency(proposals: list[Proposal]) -> list[Proposal]:
    """Most urgent first; the same urgency by how soon the shelf is empty."""
    rank = {status: place for place, status in enumerate(STATUS)}
    return sorted(proposals, key=lambda p: (rank[p.status], p.days_left or 0.0, p.item.sku))


CSV_HEADER = ["sku", "supplier", "status", "on_hand", "on_order", "overdue", "reorder_level",
              "order_quantity", "order_value"]


def write_csv(proposals: list[Proposal], handle, within_budget: Optional[list[int]] = None) -> None:
    """One row per proposal; with `within_budget`, also the units the budget pays for."""
    writer = csv.writer(handle)
    writer.writerow(CSV_HEADER + (["within_budget"] if within_budget is not None else []))
    for row, p in enumerate(proposals):
        writer.writerow([p.item.sku, p.item.supplier, p.status, p.on_hand, p.on_order,
                         p.overdue, round(p.level, 1), p.quantity, round(p.value, 2)]
                        + ([within_budget[row]] if within_budget is not None else []))
