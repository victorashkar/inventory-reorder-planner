"""Make a synthetic data set. Nothing here comes from a real company.

Each SKU follows one of five demand patterns, so the forecasting methods have
different problems to solve:

  steady        flat average, random day-to-day noise
  trend         average slowly rises or falls
  yearly        a summer or winter peak
  weekday       weekends sell much more than weekdays
  intermittent  most days sell nothing, then a small burst
"""

import math
import random

PATTERNS = ("steady", "trend", "yearly", "weekday", "intermittent")
WEEKDAY_SHAPE = (0.7, 0.7, 0.8, 0.9, 1.3, 1.5, 1.1)  # Monday first, averages 1.0


def poisson(rng: random.Random, mean: float) -> int:
    """Draw a Poisson count (Knuth's method; normal approximation when large)."""
    if mean <= 0:
        return 0
    if mean > 60:
        return max(0, round(rng.gauss(mean, math.sqrt(mean))))
    limit, count, product = math.exp(-mean), 0, rng.random()
    while product > limit:
        count += 1
        product *= rng.random()
    return count


def noisy_count(rng: random.Random, mean: float, spread: float = 0.35) -> int:
    """Poisson count whose mean itself wobbles, so it is bumpier than Poisson.

    `spread` is the coefficient of variation of the wobble.
    """
    shape = 1 / spread**2
    return poisson(rng, rng.gammavariate(shape, mean / shape))


def expected_demand(pattern: str, base: float, day: int, rng_phase: float = 0.0) -> float:
    """Average demand on day number `day` (day 0 is a Monday)."""
    if pattern == "trend":
        return base * max(0.2, 1 + (0.6 if rng_phase >= 0.5 else -0.4) * day / 730)
    if pattern == "yearly":
        return base * (1 + 0.5 * math.sin(2 * math.pi * (day / 365 + rng_phase)))
    if pattern == "weekday":
        return base * WEEKDAY_SHAPE[day % 7]
    if pattern in ("steady", "intermittent"):
        return base
    raise ValueError(f"unknown pattern {pattern!r}")


def make_demand(rng: random.Random, pattern: str, base: float, days: int) -> list[int]:
    """Daily true demand for one SKU."""
    phase = rng.random()
    demand = []
    for day in range(days):
        mean = expected_demand(pattern, base, day, phase)
        if pattern == "intermittent":
            # About one day in six has demand; those days are six times bigger.
            demand.append(1 + noisy_count(rng, 6 * mean) if rng.random() < 1 / 6 else 0)
        else:
            demand.append(noisy_count(rng, mean))
    return demand
