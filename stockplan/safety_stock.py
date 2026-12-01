"""Safety stock: extra units held because demand and deliveries are uncertain.

Words used here
  protection period   lead time + review period: the days one order must cover
  spread              standard deviation of total demand in that period, in units
  cycle service       chance of getting through one reorder cycle with no stockout
  fill rate           share of units demanded that is sold straight from the shelf
"""

import math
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
