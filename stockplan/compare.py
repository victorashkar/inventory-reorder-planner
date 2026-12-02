"""Two settings side by side: what changes in stock and yearly cost before saving.

The yearly costs are the textbook ones for a reorder rule, not a simulation:
  holding     (safety stock + half an order) x unit cost x holding rate
  ordering    yearly demand / order size x cost of an order
"""

from dataclasses import dataclass

from .plan_table import PlanRow
from .policy import FixedQuantity


@dataclass(frozen=True)
class Summary:
    safety_value: float     # money in safety stock
    cycle_value: float      # money in half an order: the average stock that is sold
    holding_cost: float     # of both, a year
    orders: float           # orders a year
    ordering_cost: float    # a year

    @property
    def cost(self) -> float:
        return self.holding_cost + self.ordering_cost


def _order_size(row: PlanRow) -> float:
    """Units per order; an order-up-to rule orders about one review period of demand."""
    rule = row.plan.rule
    if isinstance(rule, FixedQuantity):
        return rule.quantity
    return row.plan.daily_demand * rule.review_days


def summarize(rows: list[PlanRow], holding_rate: float) -> Summary:
    safety = cycle = orders = ordering = 0.0
    for row in rows:
        size, yearly = _order_size(row), row.plan.daily_demand * 365
        if not yearly:
            continue
        safety += row.safety_value
        cycle += size / 2 * row.now.item.unit_cost
        orders += yearly / size
        ordering += yearly / size * row.now.item.order_cost
    return Summary(safety, cycle, (safety + cycle) * holding_rate, orders, ordering)


@dataclass(frozen=True)
class Change:
    sku: str
    level_before: float
    level_after: float
    safety_value_change: float


def biggest_changes(before: list[PlanRow], after: list[PlanRow], count: int = 10) -> list[Change]:
    """The items whose safety stock value moves most, either way."""
    old = {row.now.item.sku: row for row in before}
    changes = [Change(row.now.item.sku, old[row.now.item.sku].plan.rule.level,
                      row.plan.rule.level, row.safety_value - old[row.now.item.sku].safety_value)
               for row in after if row.plan.method != "none"]
    changes.sort(key=lambda change: -abs(change.safety_value_change))
    return [change for change in changes[:count] if change.safety_value_change]
