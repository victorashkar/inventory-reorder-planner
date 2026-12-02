"""Turn past demand and past deliveries into a reorder rule for one item."""

from dataclasses import dataclass
from statistics import mean, pstdev

from . import safety_stock as ss
from .accuracy import choose_method
from .forecast import METHODS
from .models import Item, LeadTime
from .discounts import best_option
from .policy import FixedQuantity, OrderUpTo, orderable


MAX_ORDER_DAYS = 90  # a cheap item is not bought for longer than this


@dataclass(frozen=True)
class Situation:
    """Everything known about one item on the day the plan is made."""

    item: Item
    demand: list            # past daily demand, stockout days already filled in
    lead: LeadTime
    lead_days: list         # the individual past delivery times
    service: float = 0.95   # cycle service, or fill rate for the fill-rate policy
    holding_rate: float = 0.25  # yearly cost of holding stock / its value
    lost_sale_multiple: float = 1.0  # a lost sale costs this many times its margin

    @property
    def lost_sale_cost(self) -> float:
        """What one unit of demand that finds no stock costs: the margin, or more
        if the customer buys less later."""
        return self.item.unit_margin * self.lost_sale_multiple


@dataclass(frozen=True)
class Plan:
    method: str             # forecast used
    daily_demand: float
    safety_stock: float
    rule: object            # FixedQuantity or OrderUpTo
    period: float = 0.0     # protection period in days
    demand_error: float = 0.0  # spread of demand over the period, lead time as planned
    spread: float = 0.0     # the same with late deliveries added
    service: float = 0.0    # service level the safety stock was made for; 0 = none

    @property
    def expected(self) -> float:
        """Demand expected over the protection period."""
        return self.daily_demand * self.period


def order_limit(now: Situation, daily: float, safety: float) -> float:
    """Most units one order may have: MAX_ORDER_DAYS of demand, and for an item
    that spoils, what sells within its shelf life. The safety stock is sold
    first, so it takes up part of that time."""
    limit = daily * MAX_ORDER_DAYS
    if now.item.shelf_life:
        limit = min(limit, daily * now.item.shelf_life - safety)
    return max(1.0, limit)


def _order_size(now: Situation, daily: float, safety: float = 0.0) -> int:
    """EOQ, at most order_limit, in whole packs; bigger if a quantity discount
    saves more than the extra stock costs."""
    return best_option(now.item, daily, now.holding_rate, order_limit(now, daily, safety)).quantity


def protection_days(now: Situation, review_days: int) -> int:
    """Whole days one order has to cover: until the order after it can arrive."""
    return max(1, round(now.lead.mean + review_days))


@dataclass(frozen=True)
class Basis:
    """Best forecast over the protection period, and the spread around it."""

    method: str
    period: int
    expected: float
    demand_error: float
    spread: float

    @property
    def daily(self) -> float:
        return self.expected / self.period

    def plan(self, safety: float, rule, service: float) -> Plan:
        return Plan(self.method, self.daily, safety, rule, self.period,
                    self.demand_error, self.spread, service)


def _forecast_basis(now: Situation, review_days: int) -> Basis:
    period = protection_days(now, review_days)
    method, score = choose_method(METHODS, now.demand, period)
    expected = sum(METHODS[method](now.demand, period))
    spread = ss.add_lead_time_risk(score.rmse, expected / period, now.lead.std)
    return Basis(method, period, expected, score.rmse, spread)


def days_of_cover(now: Situation) -> Plan:
    """Rule of thumb: reorder at lead time plus one week of average sales, buy a
    month. Ignores uncertainty; here as the thing to compare against."""
    daily = mean(now.demand[-28:])
    rule = FixedQuantity(daily * (now.lead.mean + 7),
                         orderable(max(1.0, daily * 30), now.item.pack_size, now.item.min_order))
    return Plan("moving_average", daily, daily * 7, rule, now.lead.mean)


def demand_spread(now: Situation) -> Plan:
    """Textbook: moving average, z * daily standard deviation * sqrt(days)."""
    daily = mean(now.demand[-28:])
    days = now.lead.mean + 1
    demand_error = ss.spread_from_daily(pstdev(now.demand[-90:]), days)
    spread = ss.add_lead_time_risk(demand_error, daily, now.lead.std)
    safety = ss.for_cycle_service(spread, now.service)
    return Plan("moving_average", daily, safety,
                FixedQuantity(daily * days + safety, _order_size(now, daily, safety)),
                days, demand_error, spread, now.service)


def forecast_error(now: Situation) -> Plan:
    """Safety stock from how wrong the chosen forecast has actually been."""
    basis = _forecast_basis(now, 1)
    safety = ss.for_cycle_service(basis.spread, now.service)
    rule = FixedQuantity(basis.expected + safety, _order_size(now, basis.daily, safety))
    return basis.plan(safety, rule, now.service)


def fill_rate(now: Situation) -> Plan:
    """As forecast_error, but the target is the share of units served.

    The safety stock depends on the order size; for an item that spoils the
    size is then limited again, now that the safety stock is known.
    """
    basis = _forecast_basis(now, 1)
    safety = ss.for_fill_rate(basis.spread, _order_size(now, basis.daily), now.service)
    size = _order_size(now, basis.daily, safety)
    return basis.plan(safety, FixedQuantity(basis.expected + safety, size), now.service)


def cost_balance(now: Situation) -> Plan:
    """As forecast_error, but the holding cost and the cost of a lost sale set the
    service level, not a target.

    The order size enters the service level; as in fill_rate it is limited
    again for an item that spoils once the safety stock is known.
    """
    basis = _forecast_basis(now, 1)
    size = _order_size(now, basis.daily)
    if basis.daily > 0 and now.lost_sale_cost > 0:
        service = ss.service_from_costs(size, basis.daily * 365, now.lost_sale_cost,
                                        now.item.unit_cost * now.holding_rate)
        safety = ss.for_cycle_service(basis.spread, service)
    else:
        service = safety = 0.0  # nothing is lost by running out
    size = _order_size(now, basis.daily, safety)
    return basis.plan(safety, FixedQuantity(basis.expected + safety, size), service)


def resampled(now: Situation) -> Plan:
    """Reorder point read from resampled history of the last year."""
    recent = now.demand[-365:]
    daily = mean(now.demand[-28:])
    point = ss.empirical_reorder_point(recent, now.lead_days, 1, now.service)
    period = now.lead.mean + 1
    safety = max(0.0, point - daily * period)
    return Plan("resampling", daily, safety, FixedQuantity(point, _order_size(now, daily, safety)),
                period, service=now.service)


def weekly_review(now: Situation) -> Plan:
    """Check once a week and order up to a target that also covers that week."""
    basis = _forecast_basis(now, 7)
    safety = ss.for_cycle_service(basis.spread, now.service)
    return basis.plan(safety, OrderUpTo(basis.expected + safety, 7), now.service)


def _skip_unsold(policy):
    """An item with no demand gets a rule that never orders. Without this, an
    empty shelf is "at or below" a reorder point of 0 and triggers an order."""
    def wrapped(now: Situation) -> Plan:
        if not any(now.demand):
            return Plan("none", 0.0, 0.0, FixedQuantity(-1.0, 1))
        return policy(now)
    return wrapped


# When each policy is the right one, in a sentence.
POLICY_WORDS = {
    "days_of_cover": "Lead time plus one week of average sales. Easy to explain, but the same "
                     "cover for steady and erratic items.",
    "demand_spread": "Textbook formula with the spread of daily demand. For steady items "
                     "without trend or season.",
    "forecast_error": "Safety stock from how wrong the best forecast has been. A good default "
                      "when there are about four months of history or more.",
    "fill_rate": "Promises a share of units, not of order cycles. Use it when the "
                 "target is written that way; 95% here is a much weaker promise.",
    "cost_balance": "Holding cost and the cost of a lost sale set the service level of each "
                    "item. Use it when that cost is known; it is set below.",
    "resampled": "Reads the reorder point from past demand, without a bell curve. For lumpy "
                 "items; it does not know trends or the time of year.",
    "weekly_review": "Checked once a week and filled up to a target. For suppliers that take "
                     "orders on fixed days.",
}

POLICIES = {
    "days_of_cover": _skip_unsold(days_of_cover),
    "demand_spread": _skip_unsold(demand_spread),
    "forecast_error": _skip_unsold(forecast_error),
    "fill_rate": _skip_unsold(fill_rate),
    "cost_balance": _skip_unsold(cost_balance),
    "resampled": _skip_unsold(resampled),
    "weekly_review": _skip_unsold(weekly_review),
}
