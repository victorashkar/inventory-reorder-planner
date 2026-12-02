"""The plan of every item as one table, for the Plan page, plan.csv and `plan`."""

import csv
import sqlite3
from dataclasses import dataclass

from .classify import abc_classes, demand_pattern, xyz_class
from .planner import POLICIES, Plan, Situation
from .portfolio import situations
from .settings import Settings


@dataclass(frozen=True)
class PlanRow:
    now: Situation
    plan: Plan
    abc: str
    xyz: str
    pattern: str
    revenue: float

    @property
    def safety_value(self) -> float:
        return self.plan.safety_stock * self.now.item.unit_cost


def plan_rows(db: sqlite3.Connection, settings: Settings) -> list[PlanRow]:
    classes = {sku: (label, revenue) for sku, revenue, label in abc_classes(db)}
    rows = []
    for now in situations(db, settings):
        label, revenue = classes[now.item.sku]
        rows.append(PlanRow(now, POLICIES[settings.policy](now), label, xyz_class(now.demand),
                            demand_pattern(now.demand).name, revenue))
    return rows


# Orders the table can be sorted in: name -> (key, biggest first?)
SORTS = {
    "item": (lambda row: row.now.item.sku, False),
    "revenue": (lambda row: row.revenue, True),
    "safety stock value": (lambda row: row.safety_value, True),
    "units a day": (lambda row: row.plan.daily_demand, True),
    "lead time": (lambda row: row.now.lead.mean, True),
}


def select(rows: list[PlanRow], sort: str = "item", abc: str = "", pattern: str = "",
           supplier: str = "") -> list[PlanRow]:
    """The rows of one ABC class, demand pattern and supplier (empty = all), sorted."""
    if sort not in SORTS:
        raise ValueError(f"cannot sort by {sort!r}")
    key, biggest_first = SORTS[sort]
    chosen = [row for row in rows if (not abc or row.abc == abc)
              and (not pattern or row.pattern == pattern)
              and (not supplier or row.now.item.supplier == supplier)]
    return sorted(chosen, key=key, reverse=biggest_first)


CSV_HEADER = ["sku", "supplier", "abc", "xyz", "pattern", "forecast", "service", "per_day",
              "lead_days", "safety_stock", "safety_stock_value", "reorder_level", "order"]


def write_csv(rows: list[PlanRow], handle) -> None:
    writer = csv.writer(handle)
    writer.writerow(CSV_HEADER)
    for row in rows:
        plan, now = row.plan, row.now
        never = plan.method == "none"
        writer.writerow([now.item.sku, now.item.supplier, row.abc, row.xyz, row.pattern,
                         plan.method, round(now.service, 4), round(plan.daily_demand, 2),
                         round(now.lead.mean, 1), round(plan.safety_stock, 1),
                         round(row.safety_value, 2), "" if never else round(plan.rule.level, 1),
                         "never" if never else plan.rule.order_words])
