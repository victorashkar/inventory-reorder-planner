"""Safety stock: extra units held because demand and deliveries are uncertain.

Words used here
  protection period   lead time + review period: the days one order must cover
  spread              standard deviation of total demand in that period, in units
  cycle service       chance of getting through one reorder cycle with no stockout
  fill rate           share of units demanded that is sold straight from the shelf
"""

import math
import random
from statistics import NormalDist

NORMAL = NormalDist()


def check_share(value: float, name: str) -> None:
    if not 0 < value < 1:
        raise ValueError(f"{name} must be between 0 and 1, got {value}")


def spread_from_daily(daily_std: float, days: float) -> float:
    """Spread of demand over several independent days."""
    return daily_std * math.sqrt(days)


def add_lead_time_risk(spread: float, daily_demand: float, lead_std: float) -> float:
    """Add the risk of late deliveries to the risk of high demand.

    Variances of independent risks add up, standard deviations do not.
    """
    return math.sqrt(spread**2 + (daily_demand * lead_std) ** 2)


def for_cycle_service(spread: float, service: float) -> float:
    """z * spread, where z is the normal quantile of the service level."""
    check_share(service, "cycle service")
    return max(0.0, NORMAL.inv_cdf(service) * spread)


def normal_loss(z: float) -> float:
    """Average shortage, in spreads, when stock is z spreads above the mean."""
    return NORMAL.pdf(z) - z * (1 - NORMAL.cdf(z))


def for_fill_rate(spread: float, order_quantity: float, fill_rate: float) -> float:
    """Smallest safety stock whose average shortage per cycle is affordable.

    Each cycle sells about one order quantity, so (1 - fill rate) of it may be
    short. Big orders mean fewer chances to run out, so they need less safety
    stock; this is what the cycle-service formula ignores.
    """
    check_share(fill_rate, "fill rate")
    if order_quantity <= 0:
        raise ValueError("order_quantity must be above zero")
    allowed = (1 - fill_rate) * order_quantity
    if spread == 0 or spread * normal_loss(0) <= allowed:
        return 0.0
    low, high = 0.0, 8.0  # shortage falls as z rises, so search by halving
    for _ in range(50):
        middle = (low + high) / 2
        if spread * normal_loss(middle) > allowed:
            low = middle
        else:
            high = middle
    return high * spread


def service_from_costs(order_quantity: float, yearly_demand: float, margin: float,
                       holding_cost: float) -> float:
    """Cycle service at which one more unit of safety stock costs what it earns.

    Holding one unit costs `holding_cost` a year. It saves one lost `margin` in
    every cycle that would have run out, and there are yearly_demand /
    order_quantity cycles a year. The two are equal (demand that finds no stock is
    lost, as in the simulation) when
        chance of running out = holding * Q / (holding * Q + margin * yearly demand)
    """
    if min(order_quantity, yearly_demand, holding_cost) <= 0 or margin < 0:
        raise ValueError("quantity, demand and holding cost must be above zero, "
                         "and the margin cannot be negative")
    hold = holding_cost * order_quantity
    return 1 - hold / (hold + margin * yearly_demand)


def empirical_reorder_point(demand: list[float], lead_days: list[int], review_days: int,
                            service: float, draws: int = 2000, seed: int = 1) -> float:
    """Reorder point read from resampled history instead of a bell curve.

    Each draw picks a past delivery time, then a random stretch of past demand
    that long plus the review period. The answer is the quantile of those totals.
    Keeping days together preserves weekday patterns and bursts.
    """
    check_share(service, "cycle service")
    if not demand or not lead_days:
        raise ValueError("needs past demand and past delivery times")
    running = [0.0]
    for value in demand:
        running.append(running[-1] + value)
    rng = random.Random(seed)
    totals = []
    for _ in range(draws):
        days = min(len(demand), rng.choice(lead_days) + review_days)
        start = rng.randrange(len(demand) - days + 1)
        totals.append(running[start + days] - running[start])
    totals.sort()
    return totals[min(draws - 1, math.ceil(service * draws) - 1)]
