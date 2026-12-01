"""Turn past demand and past deliveries into a reorder rule for one item."""

from dataclasses import dataclass
from statistics import mean, pstdev

from . import safety_stock as ss
from .accuracy import choose_method
from .forecast import METHODS
from .models import Item, LeadTime
from .policy import FixedQuantity, OrderUpTo, economic_order_quantity, orderable


@dataclass(frozen=True)
class Situation:
    """Everything known about one item on the day the plan is made."""

    item: Item
    demand: list            # past daily demand, stockout days already filled in
    lead: LeadTime
    lead_days: list         # the individual past delivery times
    service: float = 0.95   # cycle service, or fill rate for the fill-rate policy
    holding_rate: float = 0.25  # yearly cost of holding stock / its value


@dataclass(frozen=True)
class Plan:
    method: str             # forecast used
    daily_demand: float
    safety_stock: float
    rule: object            # FixedQuantity or OrderUpTo


def _order_size(now: Situation, daily: float) -> int:
    """EOQ, limited to 90 days of demand, in whole packs."""
    eoq = economic_order_quantity(daily, now.item.order_cost, now.item.unit_cost,
                                  now.holding_rate)
    return orderable(max(1.0, min(eoq, daily * 90)), now.item.pack_size, now.item.min_order)


def protection_days(now: Situation, review_days: int) -> int:
    """Whole days one order has to cover: until the order after it can arrive."""
    return max(1, round(now.lead.mean + review_days))


def _forecast_error_basis(now: Situation, review_days: int):
    """Best forecast over the protection period, and the spread around it."""
    period = protection_days(now, review_days)
    method, score = choose_method(METHODS, now.demand, period)
    expected = sum(METHODS[method](now.demand, period))
    daily = expected / period
    return method, daily, expected, ss.add_lead_time_risk(score.rmse, daily, now.lead.std)


def days_of_cover(now: Situation) -> Plan:
    """Rule of thumb: reorder at lead time plus one week of average sales, buy a
    month. Ignores uncertainty; here as the thing to compare against."""
    daily = mean(now.demand[-28:])
    rule = FixedQuantity(daily * (now.lead.mean + 7),
                         orderable(max(1.0, daily * 30), now.item.pack_size, now.item.min_order))
    return Plan("moving_average", daily, daily * 7, rule)


def demand_spread(now: Situation) -> Plan:
    """Textbook: moving average, z * daily standard deviation * sqrt(days)."""
    daily = mean(now.demand[-28:])
    days = now.lead.mean + 1
    spread = ss.add_lead_time_risk(
        ss.spread_from_daily(pstdev(now.demand[-90:]), days), daily, now.lead.std)
    safety = ss.for_cycle_service(spread, now.service)
    return Plan("moving_average", daily, safety,
                FixedQuantity(daily * days + safety, _order_size(now, daily)))


def forecast_error(now: Situation) -> Plan:
    """Safety stock from how wrong the chosen forecast has actually been."""
    method, daily, expected, spread = _forecast_error_basis(now, 1)
    safety = ss.for_cycle_service(spread, now.service)
    return Plan(method, daily, safety,
                FixedQuantity(expected + safety, _order_size(now, daily)))


def fill_rate(now: Situation) -> Plan:
    """As forecast_error, but the target is the share of units served."""
    method, daily, expected, spread = _forecast_error_basis(now, 1)
    size = _order_size(now, daily)
    safety = ss.for_fill_rate(spread, size, now.service)
    return Plan(method, daily, safety, FixedQuantity(expected + safety, size))


def cost_balance(now: Situation) -> Plan:
    """As forecast_error, but the costs set the service level, not a target."""
    method, daily, expected, spread = _forecast_error_basis(now, 1)
    size = _order_size(now, daily)
    if daily > 0 and now.item.unit_margin > 0:
        service = ss.service_from_costs(size, daily * 365, now.item.unit_margin,
                                        now.item.unit_cost * now.holding_rate)
        safety = ss.for_cycle_service(spread, service)
    else:
        safety = 0.0  # nothing is lost by running out
    return Plan(method, daily, safety, FixedQuantity(expected + safety, size))


def resampled(now: Situation) -> Plan:
    """Reorder point read from resampled history of the last year."""
    recent = now.demand[-365:]
    daily = mean(now.demand[-28:])
    point = ss.empirical_reorder_point(recent, now.lead_days, 1, now.service)
    return Plan("resampling", daily, max(0.0, point - daily * (now.lead.mean + 1)),
                FixedQuantity(point, _order_size(now, daily)))


def weekly_review(now: Situation) -> Plan:
    """Check once a week and order up to a target that also covers that week."""
    method, daily, expected, spread = _forecast_error_basis(now, 7)
    safety = ss.for_cycle_service(spread, now.service)
    return Plan(method, daily, safety, OrderUpTo(expected + safety, 7))


def _skip_unsold(policy):
    """An item with no demand gets a rule that never orders. Without this, an
    empty shelf is "at or below" a reorder point of 0 and triggers an order."""
    def wrapped(now: Situation) -> Plan:
        if not any(now.demand):
            return Plan("none", 0.0, 0.0, FixedQuantity(-1.0, 1))
        return policy(now)
    return wrapped


POLICIES = {
    "days_of_cover": _skip_unsold(days_of_cover),
    "demand_spread": _skip_unsold(demand_spread),
    "forecast_error": _skip_unsold(forecast_error),
    "fill_rate": _skip_unsold(fill_rate),
    "cost_balance": _skip_unsold(cost_balance),
    "resampled": _skip_unsold(resampled),
    "weekly_review": _skip_unsold(weekly_review),
}
