"""Make a synthetic data set. Nothing here comes from a real company.

Each SKU follows one of six demand patterns, so the forecasting methods have
different problems to solve:

  steady        flat average, random day-to-day noise
  trend         average slowly rises or falls
  yearly        a summer or winter peak
  weekday       weekends sell much more than weekdays
  intermittent  most days sell nothing, then a small burst
  fading        intermittent, and in the second year it halves every 60 days:
                a product that is dying out
"""

import csv
import math
import random
from datetime import date, timedelta
from pathlib import Path

START = date(2024, 1, 1)  # a Monday

PATTERNS = ("steady", "trend", "yearly", "weekday", "intermittent", "fading")
FADE_HALF_LIFE = 60  # days
SUPPLIERS = {  # supplier: (usual lead time in days, how many days late or early)
    "NORTH": (5, 1.0),
    "COAST": (9, 2.0),
    "INLAND": (14, 3.0),
    "IMPORT": (24, 6.0),
}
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
    if pattern == "fading":
        start = 365 + 180 * rng_phase
        return base * 0.5 ** (max(0.0, day - start) / FADE_HALF_LIFE)
    if pattern in ("steady", "intermittent"):
        return base
    raise ValueError(f"unknown pattern {pattern!r}")


def make_demand(rng: random.Random, pattern: str, base: float, days: int) -> list[int]:
    """Daily true demand for one SKU."""
    phase = rng.random()
    demand = []
    for day in range(days):
        mean = expected_demand(pattern, base, day, phase)
        if pattern in ("intermittent", "fading"):
            # About one day in six has demand; those days are six times bigger.
            demand.append(1 + noisy_count(rng, 6 * mean) if rng.random() < 1 / 6 else 0)
        else:
            demand.append(noisy_count(rng, mean))
    return demand


def make_lead_time(rng: random.Random, supplier: str) -> int:
    """One random delivery time for a supplier, in whole days (at least 1)."""
    mean, std = SUPPLIERS[supplier]
    shape = (mean / std) ** 2
    return max(1, round(rng.gammavariate(shape, mean / shape)))


def _write(path: Path, header: list[str], rows) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def write_dataset(folder, skus: int = 40, days: int = 731, seed: int = 7) -> None:
    """Write items, deliveries, sales, stock, open orders, price breaks, supplier
    delivery costs and true demand into `folder`.

    sales.csv is what a planner would see: on a stockout day it shows zero units
    and in_stock = 0. true_demand.csv keeps what customers wanted on every day;
    only the simulation and the benchmark read it, never the planner.
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    names = list(SUPPLIERS)
    items, sales, truth = [], [], []
    for number in range(skus):
        sku = f"SKU{number + 1:03d}"
        pattern = PATTERNS[number % len(PATTERNS)]
        base = round(rng.lognormvariate(1.6, 0.8), 2)
        if pattern in ("intermittent", "fading"):
            base = min(base, 2.5)
        cost = round(rng.uniform(2, 40), 2)
        price = round(cost * rng.uniform(1.4, 2.2), 2)
        pack = rng.choice([1, 1, 6, 12])
        items.append([sku, rng.choice(names), cost, price,
                      rng.choice([15, 25, 40]), pack, pack * rng.choice([1, 2]),
                      45 if number % 7 == 3 else ""])  # some spoil after 45 days
        demand = make_demand(rng, pattern, base, days)
        empty_days = set()
        for _ in range(rng.choice([0, 1, 2, 3])):
            first = rng.randrange(60, max(61, days - 20))
            empty_days.update(range(first, first + rng.randint(3, 12)))
        for day, wanted in enumerate(demand):
            when = (START + timedelta(days=day)).isoformat()
            out = day in empty_days
            truth.append([when, sku, wanted])
            sales.append([when, sku, 0 if out else wanted, 0 if out else 1])
    deliveries = []
    for name in names:
        for _ in range(60):
            ordered = START + timedelta(days=rng.randrange(max(1, days - 60)))
            received = ordered + timedelta(days=make_lead_time(rng, name))
            deliveries.append([name, ordered.isoformat(), received.isoformat()])
    stock, open_orders = [], []
    last = START + timedelta(days=days - 1)
    for sku, supplier, *_ in items:
        usual = sum(row[2] for row in truth if row[1] == sku) / days
        on_hand = round(usual * rng.uniform(0, 60))
        on_order = round(usual * rng.uniform(10, 30)) if rng.random() < 0.25 else 0
        stock.append([sku, on_hand, on_order])
        if on_order:
            # Due within one usual lead time; some are already a few days overdue.
            due = last + timedelta(days=rng.randint(-4, SUPPLIERS[supplier][0]))
            open_orders.append([sku, on_order, due.isoformat()])
    breaks = []
    for sku, _, cost, _, _, pack, *_ in items[::3]:
        # About two months of demand at 3 to 8 percent off, in whole packs.
        usual = sum(row[2] for row in truth if row[1] == sku) / days
        least = max(2, pack * round(usual * 60 / pack))
        breaks.append([sku, least, round(cost * rng.uniform(0.92, 0.97), 2)])
    _write(folder / "price_breaks.csv", ["sku", "min_quantity", "unit_cost"], breaks)
    _write(folder / "suppliers.csv", ["supplier", "delivery_cost"],
           [[name, 25 + 2 * mean] for name, (mean, _) in SUPPLIERS.items()])
    _write(folder / "stock.csv", ["sku", "on_hand", "on_order"], stock)
    _write(folder / "open_orders.csv", ["sku", "quantity", "due"], open_orders)
    _write(folder / "items.csv", ["sku", "supplier", "unit_cost", "unit_price",
                                  "order_cost", "pack_size", "min_order", "shelf_life"], items)
    _write(folder / "sales.csv", ["date", "sku", "units", "in_stock"], sales)
    _write(folder / "true_demand.csv", ["date", "sku", "units"], truth)
    _write(folder / "deliveries.csv", ["supplier", "ordered", "received"], deliveries)
