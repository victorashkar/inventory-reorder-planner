"""Slow and dead stock: money on the shelf that the reorder rule would not have put there.

For each item in stock:
  cover        days the stock on hand lasts at the forecast demand
  excess       stock position above the most the rule ever holds: the reorder
               point plus one order, or the order-up-to target
  spoiling     units on hand that cannot be sold within the shelf life
  label        dead      nothing sold for DEAD_DAYS days, yet stock on hand
               spoiling  some units will not sell before they spoil
               slow      more than SLOW_DAYS days of cover
               fine      none of these
"""

import csv
from dataclasses import dataclass
from typing import Optional

from .models import Item
from .planner import Plan
from .policy import FixedQuantity

DEAD_DAYS = 90
SLOW_DAYS = 180


@dataclass(frozen=True)
class StockHealth:
    item: Item
    on_hand: int
    on_order: int
    daily: float
    days_since_sale: Optional[int]  # None: never sold
    excess: float
    spoiling: float
    label: str

    @property
    def cover(self) -> Optional[float]:
        return self.on_hand / self.daily if self.daily > 0 else None

    @property
    def value(self) -> float:
        return self.on_hand * self.item.unit_cost

    @property
    def excess_value(self) -> float:
        return self.excess * self.item.unit_cost


def most_held(plan: Plan) -> float:
    """The highest stock position the rule leads to."""
    rule = plan.rule
    if isinstance(rule, FixedQuantity):
        return max(0.0, rule.reorder_point) + rule.quantity
    return rule.target


def health(item: Item, plan: Plan, on_hand: int, on_order: int,
           days_since_sale: Optional[int]) -> StockHealth:
    daily = plan.daily_demand
    excess = max(0.0, on_hand + on_order - most_held(plan))
    spoiling = max(0.0, on_hand - daily * item.shelf_life) if item.shelf_life else 0.0
    if on_hand and (days_since_sale is None or days_since_sale >= DEAD_DAYS):
        label = "dead"
    elif spoiling:
        label = "spoiling"
    elif on_hand > daily * SLOW_DAYS:
        label = "slow"
    else:
        label = "fine"
    return StockHealth(item, on_hand, on_order, daily, days_since_sale, excess, spoiling, label)


def worst_first(found: list[StockHealth]) -> list[StockHealth]:
    """Problems first, then by the money in excess stock, then by stock value."""
    rank = {"dead": 0, "spoiling": 1, "slow": 2, "fine": 3}
    return sorted(found, key=lambda h: (rank[h.label], -h.excess_value, -h.value, h.item.sku))


CSV_HEADER = ["sku", "supplier", "label", "on_hand", "on_order", "per_day", "days_of_cover",
              "days_since_sale", "excess_units", "excess_value", "spoiling_units", "stock_value"]


def write_csv(found: list[StockHealth], handle) -> None:
    writer = csv.writer(handle)
    writer.writerow(CSV_HEADER)
    for h in found:
        writer.writerow([h.item.sku, h.item.supplier, h.label, h.on_hand, h.on_order,
                         round(h.daily, 2), "" if h.cover is None else round(h.cover, 1),
                         "" if h.days_since_sale is None else h.days_since_sale,
                         round(h.excess, 1), round(h.excess_value, 2), round(h.spoiling, 1),
                         round(h.value, 2)])
