"""What to order today: the stock position of each item against its rule."""

import csv
from dataclasses import dataclass
from typing import Optional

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
    days_left: Optional[float]  # how long stock on hand lasts; None = does not sell
    status: str                 # one of STATUS

    @property
    def position(self) -> int:
        return self.on_hand + self.on_order

    @property
    def value(self) -> float:
        return self.quantity * self.item.unit_cost


STATUS = {  # in the order a planner should look at them
    "late": "Even if ordered today, the shelf is expected to be empty before it arrives.",
    "order": "Stock position has reached the reorder level.",
    "wait": "Enough stock on hand and on order.",
    "excess": "More than a year of demand in stock or on order.",
    "no demand": "Did not sell in the history that was loaded.",
}


def propose(item: Item, plan: Plan, lead_days: float, on_hand: int, on_order: int) -> Proposal:
    """Apply the plan's rule to today's stock position.

    Open orders count in the position, but their arrival dates are not known, so
    "late" only means: what is on hand and on order together lasts less than one
    lead time.
    """
    level = getattr(plan.rule, "reorder_point", None)
    if level is None:
        level = plan.rule.target
    position = on_hand + on_order
    daily = plan.daily_demand
    quantity = plan.rule.order(position, item.pack_size, item.min_order)
    if daily <= 0:
        return Proposal(item, on_hand, on_order, max(0.0, level), 0, None, "no demand")
    if position < daily * lead_days and quantity:
        status = "late"
    elif quantity:
        status = "order"
    elif position > daily * EXCESS_DAYS:
        status = "excess"
    else:
        status = "wait"
    return Proposal(item, on_hand, on_order, level, quantity, on_hand / daily, status)


def by_urgency(proposals: list[Proposal]) -> list[Proposal]:
    """Most urgent first; the same urgency by how soon the shelf is empty."""
    rank = {status: place for place, status in enumerate(STATUS)}
    return sorted(proposals, key=lambda p: (rank[p.status], p.days_left or 0.0, p.item.sku))


CSV_HEADER = ["sku", "supplier", "status", "on_hand", "on_order", "reorder_level",
              "order_quantity", "order_value"]


def write_csv(proposals: list[Proposal], handle) -> None:
    writer = csv.writer(handle)
    writer.writerow(CSV_HEADER)
    for p in proposals:
        writer.writerow([p.item.sku, p.item.supplier, p.status, p.on_hand, p.on_order,
                         round(p.level, 1), p.quantity, round(p.value, 2)])
