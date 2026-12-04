"""Measured results on the real sales sample. Run: python -m stockplan results

The last `days` days of every product are hidden from the planner. On them it
  1. forecasts total demand over the protection period (lead time + 1 review
     day), window after window, knowing only the days before each window,
  2. compares the hidden days with the same days one year earlier, and
  3. replays every reorder policy day by day (evaluate.replay_all).
"""

from collections import Counter
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path
from typing import Optional

from . import database as dbm
from . import loading
from .accuracy import choose_method
from .classify import demand_pattern
from .evaluate import WARMUP, replay_all
from .forecast import METHODS
from .online_retail import SAMPLE_FOLDER
from .planner import Situation, protection_days
from .portfolio import situations, split_for_replay
from .settings import Settings

CHOSEN = "chosen per SKU"


@dataclass(frozen=True)
class ForecastError:
    method: str
    wape: float     # sum of |forecast - actual| / sum of actual, over every window and SKU
    bias: float     # sum of (forecast - actual) / sum of actual; below 0 = too low
    windows: int    # forecasts compared


def forecast_errors(pairs: list[tuple[Situation, list[float]]], horizon: int,
                    methods: Optional[dict] = None) -> list[ForecastError]:
    """Forecast `horizon`-day totals through the hidden days of each pair.

    Windows start on hidden day 0, horizon, 2 x horizon, ... while a whole
    window fits. Each forecast sees the known history plus the hidden days
    before its window. "chosen per SKU" uses the method the planner would pick
    by backtest on the known history only.
    """
    methods = METHODS if methods is None else methods
    off, signed, windows = Counter(), Counter(), Counter()
    actual_total = 0.0
    for now, hidden in pairs:
        best, _ = choose_method(methods, now.demand, horizon)
        for start in range(0, len(hidden) - horizon + 1, horizon):
            known = now.demand + hidden[:start]
            actual = sum(hidden[start:start + horizon])
            actual_total += actual
            for name, method in methods.items():
                miss = sum(method(known, horizon)) - actual
                for label in (name, CHOSEN) if name == best else (name,):
                    off[label] += abs(miss)
                    signed[label] += miss
                    windows[label] += 1
    if not actual_total:
        raise ValueError("no demand in the hidden days to compare forecasts with")
    return [ForecastError(name, off[name] / actual_total, signed[name] / actual_total,
                          windows[name]) for name in list(methods) + [CHOSEN]]


def year_on_year(cases: list[Situation], days: int) -> tuple[float, float]:
    """Units sold in the last `days` days, and in the same days 365 days earlier.

    Every history ends on the same day; a product that had not started selling a year
    earlier counts as zero then.
    """
    recent = before = 0.0
    for now in cases:
        recent += sum(now.demand[-days:])
        end = len(now.demand) - 365
        before += sum(now.demand[max(0, end - days):max(0, end)])
    return recent, before


def report(folder: Path = SAMPLE_FOLDER, days: int = 240, repeats: int = 3,
           settings: Settings = Settings(), out=print) -> None:
    """Print the results as Markdown tables."""
    db = dbm.connect()
    loading.load_folder(db, folder)
    cases, last = situations(db, settings), dbm.last_day(db)
    db.close()
    pairs = split_for_replay(cases, days)
    first = last - timedelta(days=days - 1)
    horizon = protection_days(pairs[0][0], review_days=1)
    patterns = Counter(demand_pattern(now.demand).name for now in cases)
    out(f"{len(pairs)} products; days {first} to {last} hidden from the planner; "
        f"demand patterns: {', '.join(f'{n} {name}' for name, n in sorted(patterns.items()))}.")

    recent, before = year_on_year(cases, days)
    change = f" ({recent / before - 1:+.1%})" if before else ""
    out(f"\nUnits sold in those days: {recent:,.0f}; in the same days a year earlier: "
        f"{before:,.0f}{change}. First 60 of them: "
        f"{sum(sum(hidden[:60]) for _, hidden in pairs):,.0f}; last 60: "
        f"{sum(sum(hidden[-60:]) for _, hidden in pairs):,.0f}.")

    errors = forecast_errors(pairs, horizon)
    out(f"\n### Forecast error on unseen {horizon}-day totals "
        f"({errors[0].windows} windows)\n")
    out("| Method | WAPE | Bias |")
    out("|---|---:|---:|")
    for error in errors:
        out(f"| {error.method} | {error.wape:.1%} | {error.bias:+.1%} |")

    out(f"\n### Policies replayed ({days - WARMUP} counted days, {repeats} delivery draws, "
        f"targets A {settings.service_a:.0%}, B {settings.service_b:.0%}, "
        f"C {settings.service_c:.0%})\n")
    out("| Policy | Fill rate | Cycle service | SKU-days out of stock | Holding cost | Lost sales "
        "| Total cost |")
    out("|---|---:|---:|---:|---:|---:|---:|")
    for policy, total in replay_all(pairs, range(repeats)).items():
        out(f"| {policy} | {total.fill_rate:.1%} | {total.cycle_service:.1%} "
            f"| {total.stockout_days / repeats:,.1f} "
            f"| {total.holding_cost / repeats:,.0f} | {total.lost_sales / repeats:,.0f} "
            f"| {total.total_cost / repeats:,.0f} |")
