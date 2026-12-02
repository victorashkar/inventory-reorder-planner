"""Show how a plan came out, one step of arithmetic at a time."""

from dataclasses import dataclass

from .discounts import options
from .planner import MAX_ORDER_DAYS, Plan, Situation, order_limit
from .policy import FixedQuantity, economic_order_quantity
from .safety_stock import NORMAL


@dataclass(frozen=True)
class Step:
    name: str
    how: str       # the calculation with its numbers
    result: str


# What each forecast method does, as a reason for the demand per day.
METHOD_WORDS = {
    "moving_average": "average of the last 28 days",
    "last_week": "the last seven days repeated",
    "smoothing": "exponential smoothing: recent days weigh more",
    "weekday_smoothing": "exponential smoothing with a weekday pattern",
    "damped_trend": "level and trend, with the trend fading out",
    "intermittent": "size of a sale divided by the days between sales (Croston/SBA)",
    "fading_intermittent": "size of a sale times the chance of one (TSB)",
    "last_year": "recent level, moved as demand moved at this time last year",
    "combined": "average of smoothing, weekday smoothing and damped trend",
    "resampling": "average of the last 28 days",
}


def explain(now: Situation, plan: Plan, policy: str) -> list[Step]:
    if plan.method == "none":
        return [Step("Demand", "no sale in the history", "never ordered")]
    return (_demand_steps(now, plan) + _safety_steps(now, plan, policy)
            + _order_steps(now, plan, policy))


def _demand_steps(now: Situation, plan: Plan) -> list[Step]:
    days = f"{now.lead.mean:.1f} days lead time"
    if plan.period != now.lead.mean:
        days += f" + {plan.rule.review_days} between reviews"
    if plan.period == round(plan.period):
        days += ", in whole days"
    return [
        Step("Demand per day", METHOD_WORDS[plan.method], f"{plan.daily_demand:.2f}"),
        Step("Days one order must cover", days, f"{plan.period:.1f}"),
        Step("Expected demand in those days",
             f"{plan.daily_demand:.2f} x {plan.period:.1f}", f"{plan.expected:.1f}"),
    ]


def _safety_steps(now: Situation, plan: Plan, policy: str) -> list[Step]:
    safety = f"{plan.safety_stock:.1f}"
    if policy == "days_of_cover":
        return [Step("Safety stock", f"7 days x {plan.daily_demand:.2f} (rule of thumb)", safety)]
    if policy == "resampled":
        return [Step("Safety stock", f"{now.service:.0%} of resampled past periods needed at "
                     f"most {plan.rule.level:.1f}; minus expected demand, "
                     "not below 0", safety)]
    late = plan.daily_demand * now.lead.std
    steps = [
        Step("Demand risk", "typical forecast error over the period"
             if policy != "demand_spread" else "daily spread x square root of the days",
             f"{plan.demand_error:.1f}"),
        Step("Delivery risk", f"{plan.daily_demand:.2f} a day x {now.lead.std:.2f} days that "
             "deliveries vary", f"{late:.1f}"),
        Step("Both risks", f"square root of ({plan.demand_error:.1f}^2 + {late:.1f}^2)",
             f"{plan.spread:.1f}"),
    ]
    if policy == "fill_rate":
        steps.append(Step("Safety stock", "least stock at which the average shortage per order "
                          f"is {1 - plan.service:.1%} of the order size", safety))
    elif not plan.service:
        steps.append(Step("Safety stock", "no margin is lost by running out", safety))
    else:
        if policy == "cost_balance":
            steps.append(Step("Service level", _cost_words(now, plan), f"{plan.service:.1%}"))
        z = max(0.0, NORMAL.inv_cdf(plan.service))
        steps.append(Step("Safety stock", f"z = {z:.2f} for {plan.service:.1%} x "
                          f"{plan.spread:.1f}", safety))
    return steps


def _cost_words(now: Situation, plan: Plan) -> str:
    hold = now.item.unit_cost * now.holding_rate * plan.rule.quantity
    lost = now.lost_sale_cost * plan.daily_demand * 365
    return (f"1 - {hold:,.0f} / ({hold:,.0f} + {lost:,.0f}): holding cost against the cost of "
            "lost sales at risk")


def _order_steps(now: Situation, plan: Plan, policy: str) -> list[Step]:
    item, rule = now.item, plan.rule
    level = f"{plan.expected:.1f} + {plan.safety_stock:.1f}"
    if not isinstance(rule, FixedQuantity):
        return [Step("Order up to", level, f"{rule.level:.1f}")]
    steps = [Step("Reorder point", level, f"{rule.level:.1f}")]
    rounding = f"rounded up to packs of {item.pack_size}, at least {item.min_order}"
    if policy == "days_of_cover":
        return steps + [Step("Order size", f"30 days of demand, {rounding}", f"{rule.quantity}")]
    eoq = economic_order_quantity(plan.daily_demand, item.order_cost, item.unit_cost,
                                  now.holding_rate)
    limit = order_limit(now, plan.daily_demand, plan.safety_stock)
    found = options(item, plan.daily_demand, now.holding_rate, limit)
    steps.append(Step(
        "Economic order quantity",
        f"square root of (2 x {plan.daily_demand * 365:,.0f} a year x {item.order_cost:g} "
        f"per order / ({item.unit_cost:g} x {now.holding_rate:g}))", f"{eoq:.1f}"))
    if item.shelf_life:
        steps.append(Step("Most that sells in time", f"{plan.daily_demand:.2f} a day x "
                          f"{item.shelf_life} days of shelf life - {plan.safety_stock:.1f} safety "
                          "stock, which is sold first", f"{limit:.1f}"))
    if eoq > limit:
        rounding = (f"limited to {limit:.0f}, " if item.shelf_life else
                    f"limited to {MAX_ORDER_DAYS} days of demand ({limit:.0f}), ") + rounding
    steps.append(Step("Order size", rounding, f"{found[0].quantity}"))
    if found[0].quantity > limit:
        steps.append(Step("Warning", "packs or the minimum order force an order bigger than "
                          "the limit", f"{found[0].quantity - limit:.0f} over"))
    if len(found) > 1:
        costs = "; ".join(f"{o.quantity} at {o.unit_cost:g}: {o.yearly_cost:,.0f}" for o in found)
        steps.append(Step("Quantity discount", "yearly cost of buying, ordering and holding "
                          f"for each price ({costs}); the lowest wins", f"{rule.quantity}"))
    elif item.price_breaks:
        steps.append(Step("Quantity discount", f"not considered: the first break, "
                          f"{item.prices[1][0]} units, is above the limit", f"{rule.quantity}"))
    return steps
