"""Read the database into one Situation per SKU, ready for planning."""

import sqlite3
from dataclasses import replace

from . import database as dbm
from .classify import abc_classes
from .cleaning import fill_stockout_days
from .planner import Situation
from .settings import Settings


def cleaned_demand(db: sqlite3.Connection, sku: str) -> list[float]:
    return fill_stockout_days(*dbm.daily_sales(db, sku))


def situations(db: sqlite3.Connection, settings: Settings) -> list[Situation]:
    """One Situation per SKU, using all demand in the database."""
    leads, days = dbm.lead_times(db), dbm.delivery_days(db)
    classes = {sku: label for sku, _, label in abc_classes(db)}
    result = []
    for item in dbm.get_items(db):
        if item.supplier not in leads:
            raise ValueError(f"{item.sku}: no deliveries recorded for {item.supplier}")
        result.append(Situation(item, cleaned_demand(db, item.sku), leads[item.supplier],
                                days[item.supplier],
                                settings.service_for(classes[item.sku]),
                                settings.holding_rate))
    if not any(now.demand for now in result):
        raise ValueError("there are no sales to plan from")
    return result


def find(cases: list[Situation], sku: str) -> Situation:
    for now in cases:
        if now.item.sku == sku:
            return now
    raise ValueError(f"there is no item {sku!r}")


def split_for_replay(cases: list[Situation], days: int) -> list[tuple[Situation, list[float]]]:
    """Hide the last `days` days of each item that still has four weeks before them.

    Returns (what was known before, the hidden demand) pairs.
    """
    if days < 1:
        raise ValueError("the replay needs at least one day")
    pairs = [(replace(now, demand=now.demand[:-days]), now.demand[-days:])
             for now in cases if len(now.demand) >= days + 28]
    if not pairs:
        raise ValueError(f"replaying {days} days leaves under four weeks of history to plan from")
    return pairs
