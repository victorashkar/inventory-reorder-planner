"""Exchange curve: what each step of service costs in stock, and saves in sales."""

from dataclasses import dataclass

from .planner import POLICIES, Situation
from .safety_stock import for_cycle_service, normal_loss

LEVELS = tuple(percent / 100 for percent in range(80, 100))  # even steps, so a chart is true


@dataclass(frozen=True)
class Point:
    service: float        # cycle service of every item
    stock_value: float    # money tied up in safety stock
    holding_cost: float   # of that safety stock, a year
    lost_margin: float    # expected, a year, if unmet demand is lost

    @property
    def cost(self) -> float:
        return self.holding_cost + self.lost_margin


def exchange_curve(cases: list[Situation], levels=LEVELS) -> list[Point]:
    """The same items with the same forecasts, at each service level.

    Expected units short per cycle = spread x normal loss; cycles per year =
    yearly demand / order size. Assumes the bell-shaped demand of the formulas.
    """
    plans = [(now, POLICIES["forecast_error"](now)) for now in cases]
    selling = [(now, plan) for now, plan in plans if plan.daily_demand > 0]
    points = []
    for level in levels:
        value = holding = lost = 0.0
        for now, plan in selling:
            safety = for_cycle_service(plan.spread, level)
            value += safety * now.item.unit_cost
            holding += safety * now.item.unit_cost * now.holding_rate
            lost += (_short_per_cycle(plan.spread, safety) * now.item.unit_margin
                     * plan.daily_demand * 365 / plan.rule.quantity)
        points.append(Point(level, value, holding, lost))
    return points


def _short_per_cycle(spread: float, safety: float) -> float:
    return spread * normal_loss(safety / spread) if spread > 0 else 0.0


def cheapest(points: list[Point]) -> Point:
    return min(points, key=lambda point: point.cost)
