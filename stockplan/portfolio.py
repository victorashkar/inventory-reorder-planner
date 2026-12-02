"""Read the database into one Situation per SKU, ready for planning."""

import sqlite3
from dataclasses import replace

from . import database as dbm
from .classify import abc_classes
from .joint import add_to_joint_orders
from .cleaning import fill_stockout_days
from .orders import Proposal, by_urgency, propose
from .planner import POLICIES, Situation
from .settings import Settings
from .slow_stock import StockHealth, health, worst_first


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
                                settings.holding_rate, settings.lost_sale_multiple))
    if not any(now.demand for now in result):
        raise ValueError("there are no sales to plan from")
    return result


def proposals(db: sqlite3.Connection, settings: Settings) -> list[Proposal]:
    """Order proposals, most urgent first, for every SKU in stock.csv.

    Stock is counted at the end of the last day of sales; the orders are for
    the day after, so an open order due on that last day is already overdue.
    """
    levels = dbm.stock_levels(db)
    if not levels:
        raise ValueError("there is no stock on hand to plan from; load a stock.csv")
    policy, last = POLICIES[settings.policy], dbm.last_day(db)
    due = {sku: [((day - last).days, units) for day, units in orders]
           for sku, orders in dbm.open_orders(db).items()}
    cases = [now for now in situations(db, settings) if now.item.sku in levels]
    plans = {now.item.sku: policy(now) for now in cases}
    found = [propose(now.item, plans[now.item.sku], now.lead.mean, *levels[now.item.sku],
                     due.get(now.item.sku, ())) for now in cases]
    return by_urgency(add_to_joint_orders(found, plans, dbm.delivery_costs(db),
                                          settings.holding_rate))


def stock_health(db: sqlite3.Connection, settings: Settings) -> list[StockHealth]:
    """Slow, dead and spoiling stock of every SKU in stock.csv, worst first."""
    levels = dbm.stock_levels(db)
    if not levels:
        raise ValueError("there is no stock on hand to plan from; load a stock.csv")
    policy, since = POLICIES[settings.policy], dbm.days_since_sale(db)
    return worst_first([health(now.item, policy(now), *levels[now.item.sku],
                               since.get(now.item.sku))
                        for now in situations(db, settings) if now.item.sku in levels])


class ItemNotFound(ValueError):
    pass


def find(cases: list[Situation], sku: str) -> Situation:
    for now in cases:
        if now.item.sku == sku:
            return now
    raise ItemNotFound(f"there is no item {sku!r}")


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
