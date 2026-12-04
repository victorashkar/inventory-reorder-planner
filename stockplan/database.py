"""SQLite storage: the schema and the queries the planning code reads.

Loading CSV files into it, with the checks, is in loading.py."""

import math
import sqlite3
from datetime import date

from .models import Item, LeadTime

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    sku        TEXT PRIMARY KEY,
    supplier   TEXT NOT NULL,
    unit_cost  REAL NOT NULL CHECK (unit_cost > 0),
    unit_price REAL NOT NULL CHECK (unit_price >= unit_cost),
    order_cost REAL NOT NULL CHECK (order_cost >= 0),
    pack_size  INTEGER NOT NULL CHECK (pack_size >= 1),
    min_order  INTEGER NOT NULL CHECK (min_order >= 1),
    shelf_life INTEGER CHECK (shelf_life >= 1)
);
CREATE TABLE IF NOT EXISTS sales (
    sku      TEXT NOT NULL REFERENCES items(sku),
    date     TEXT NOT NULL,
    units    INTEGER NOT NULL CHECK (units >= 0),
    in_stock INTEGER NOT NULL CHECK (in_stock IN (0, 1)),
    PRIMARY KEY (sku, date)
);
CREATE TABLE IF NOT EXISTS deliveries (
    supplier TEXT NOT NULL,
    ordered  TEXT NOT NULL,
    received TEXT NOT NULL CHECK (received >= ordered)
);
CREATE TABLE IF NOT EXISTS suppliers (
    supplier      TEXT PRIMARY KEY,
    delivery_cost REAL NOT NULL CHECK (delivery_cost >= 0)
);
CREATE TABLE IF NOT EXISTS stock (
    sku      TEXT PRIMARY KEY REFERENCES items(sku),
    on_hand  INTEGER NOT NULL CHECK (on_hand >= 0),
    on_order INTEGER NOT NULL CHECK (on_order >= 0)
);
CREATE TABLE IF NOT EXISTS price_breaks (
    sku          TEXT NOT NULL REFERENCES items(sku),
    min_quantity INTEGER NOT NULL CHECK (min_quantity > 1),
    unit_cost    REAL NOT NULL CHECK (unit_cost > 0),
    PRIMARY KEY (sku, min_quantity)
);
CREATE TABLE IF NOT EXISTS open_orders (
    sku      TEXT NOT NULL REFERENCES items(sku),
    quantity INTEGER NOT NULL CHECK (quantity > 0),
    due      TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS settings (
    name  TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def connect(path=":memory:") -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    return db


def open_orders(db: sqlite3.Connection) -> dict[str, list[tuple[date, int]]]:
    """(due date, units) of each open order, soonest first, for each SKU."""
    result = {}
    for sku, due, quantity in db.execute(
            "SELECT sku, due, quantity FROM open_orders ORDER BY sku, due"):
        result.setdefault(sku, []).append((date.fromisoformat(due), quantity))
    return result


def delivery_costs(db: sqlite3.Connection) -> dict[str, float]:
    """Cost of one delivery from each supplier in suppliers.csv."""
    return dict(db.execute("SELECT supplier, delivery_cost FROM suppliers"))


def stock_levels(db: sqlite3.Connection) -> dict[str, tuple[int, int]]:
    """(on hand, on order) of each SKU that is in stock.csv."""
    return {sku: (on_hand, on_order) for sku, on_hand, on_order in
            db.execute("SELECT sku, on_hand, on_order FROM stock")}


def get_items(db: sqlite3.Connection) -> list[Item]:
    breaks = {}
    for sku, least, cost in db.execute("SELECT sku, min_quantity, unit_cost FROM price_breaks"):
        breaks.setdefault(sku, []).append((least, cost))
    rows = db.execute("SELECT sku, supplier, unit_cost, unit_price, order_cost, "
                      "pack_size, min_order, shelf_life FROM items ORDER BY sku")
    return [Item(*row[:7], price_breaks=tuple(sorted(breaks.get(row[0], ()))),
                 shelf_life=row[7]) for row in rows]


# The recursive part lists every calendar day, so a day with no sales row
# becomes an explicit zero instead of silently disappearing. It starts at the
# SKU's own first row: days before a product was launched are not zero demand.
DAILY_SQL = """
WITH RECURSIVE
bounds AS (SELECT (SELECT MIN(date) FROM sales WHERE sku = :sku) AS first,
                  (SELECT MAX(date) FROM sales) AS last),
calendar(day) AS (
    SELECT first FROM bounds WHERE first IS NOT NULL
    UNION ALL
    SELECT date(day, '+1 day') FROM calendar, bounds WHERE day < last
)
SELECT calendar.day, COALESCE(sales.units, 0), COALESCE(sales.in_stock, 1)
FROM calendar
LEFT JOIN sales ON sales.date = calendar.day AND sales.sku = :sku
ORDER BY calendar.day
"""


def daily_sales(db: sqlite3.Connection, sku: str) -> tuple[list[int], list[bool]]:
    """Units sold per calendar day, and whether the item was in stock that day.

    From the SKU's first row to the last day of the whole file.
    """
    rows = db.execute(DAILY_SQL, {"sku": sku}).fetchall()
    return [row[1] for row in rows], [bool(row[2]) for row in rows]


def days_since_sale(db: sqlite3.Connection) -> dict[str, int]:
    """Days from the last sale of each SKU to the last day of the file; SKUs that
    never sold are missing."""
    last = last_day(db)
    return {sku: (last - date.fromisoformat(day)).days for sku, day in
            db.execute("SELECT sku, MAX(date) FROM sales WHERE units > 0 GROUP BY sku")}


def last_day(db: sqlite3.Connection) -> date:
    """The last day of the sales file; every item's history ends there."""
    return date.fromisoformat(db.execute("SELECT MAX(date) FROM sales").fetchone()[0])


# SQLite has no standard deviation function, so use
# variance = average of squares - square of the average.
LEAD_TIME_SQL = """
WITH waits AS (
    SELECT supplier, julianday(received) - julianday(ordered) AS days
    FROM deliveries
)
SELECT supplier, COUNT(*), AVG(days), AVG(days * days) - AVG(days) * AVG(days)
FROM waits GROUP BY supplier
"""


def lead_times(db: sqlite3.Connection) -> dict[str, LeadTime]:
    """Mean and sample standard deviation of delivery days for each supplier."""
    result = {}
    for supplier, count, average, variance in db.execute(LEAD_TIME_SQL):
        # n / (n - 1) turns the population variance into the sample variance.
        sample = max(0.0, variance) * count / (count - 1) if count > 1 else 0.0
        result[supplier] = LeadTime(average, math.sqrt(sample), count)
    return result


def delivery_days(db: sqlite3.Connection) -> dict[str, list[int]]:
    """Every recorded delivery time, in days, for each supplier."""
    result = {}
    for supplier, days in db.execute(
            "SELECT supplier, CAST(julianday(received) - julianday(ordered) AS INTEGER) "
            "FROM deliveries ORDER BY supplier, ordered, received"):
        result.setdefault(supplier, []).append(days)
    return result
