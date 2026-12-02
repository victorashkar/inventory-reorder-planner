"""SQLite storage: schema, CSV loading with checks, and the planning queries."""

import csv
import math
import sqlite3
from datetime import date
from pathlib import Path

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


class DataError(ValueError):
    """A CSV row that cannot be trusted; the message names the file and line."""


# What each database rule means to the person who made the file.
PLAIN_WORDS = {
    "FOREIGN KEY": "this sku is not in items.csv",
    "UNIQUE constraint failed: items": "this sku is listed twice",
    "UNIQUE constraint failed: sales": "this sku already has a row for this date",
    "unit_cost > 0": "unit_cost must be above zero",
    "unit_price >= unit_cost": "unit_price is below unit_cost",
    "order_cost >= 0": "order_cost cannot be negative",
    "pack_size >= 1": "pack_size must be at least 1",
    "min_order >= 1": "min_order must be at least 1",
    "shelf_life >= 1": "shelf_life must be at least 1 day",
    "units >= 0": "units cannot be negative",
    "in_stock IN": "in_stock must be 0 or 1",
    "UNIQUE constraint failed: stock": "this sku is listed twice",
    "UNIQUE constraint failed: suppliers": "this supplier is listed twice",
    "delivery_cost >= 0": "delivery_cost cannot be negative",
    "UNIQUE constraint failed: price_breaks": "this sku already has a break at this quantity",
    "min_quantity > 1": "min_quantity must be above 1",
    "on_hand >= 0": "on_hand cannot be negative",
    "on_order >= 0": "on_order cannot be negative",
    "received >= ordered": "received is before ordered",
    "quantity > 0": "quantity must be above zero",
}


def plain_reason(error: Exception) -> str:
    """The reason a row was refused, in words that name the column."""
    text = str(error)
    for rule, words in PLAIN_WORDS.items():
        if rule in text:
            return words
    return text


def connect(path=":memory:") -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    return db


def _day(text: str) -> str:
    try:
        return date.fromisoformat(text.strip()).isoformat()
    except ValueError:
        raise ValueError(f"{text.strip()!r} is not a date like 2024-01-31") from None


def _whole(text: str) -> int:
    try:
        return int(text)
    except ValueError:
        raise ValueError(f"{text.strip()!r} is not a whole number") from None


def _number(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        value = math.nan
    if not math.isfinite(value):
        raise ValueError(f"{text.strip()!r} is not a usable number")
    return value


def _days_or_blank(text: str):
    """Whole days, or None when left empty."""
    return _whole(text) if text.strip() else None


def _name(text: str) -> str:
    if not text.strip():
        raise ValueError("a name is empty")
    return text.strip()


# For each table: the CSV columns in order, and how to convert each one.
COLUMNS = {
    "items": {"sku": _name, "supplier": _name, "unit_cost": _number,
              "unit_price": _number, "order_cost": _number, "pack_size": _whole,
              "min_order": _whole, "shelf_life": _days_or_blank},
    "sales": {"date": _day, "sku": _name, "units": _whole, "in_stock": _whole},
    "deliveries": {"supplier": _name, "ordered": _day, "received": _day},
    "stock": {"sku": _name, "on_hand": _whole, "on_order": _whole},
    "open_orders": {"sku": _name, "quantity": _whole, "due": _day},
    "price_breaks": {"sku": _name, "min_quantity": _whole, "unit_cost": _number},
    "suppliers": {"supplier": _name, "delivery_cost": _number},
}
# Columns that may be left out of a file; they are then empty.
OPTIONAL_COLUMNS = {"shelf_life"}

# Files that may be missing, and what they add.
OPTIONAL = {
    "stock": "needed for orders",
    "open_orders": "due dates of what is on order",
    "price_breaks": "lower unit costs for big orders",
    "suppliers": "cost of one delivery, shared by the items on it",
}


def load_csv(db: sqlite3.Connection, table: str, path) -> int:
    """Load one CSV file into a table. Any bad row stops and undoes the load."""
    path = Path(path)
    try:
        return _load_rows(db, table, path)
    except FileNotFoundError:
        raise DataError(f"{path.name}: the file is missing") from None
    except (UnicodeDecodeError, csv.Error):
        raise DataError(f"{path.name}: not a CSV text file in UTF-8") from None


def _load_rows(db: sqlite3.Connection, table: str, path: Path) -> int:
    columns = COLUMNS[table]
    insert = (f"INSERT INTO {table} ({', '.join(columns)}) "
              f"VALUES ({', '.join('?' for _ in columns)})")
    count = 0
    # utf-8-sig drops the invisible mark Excel puts at the start of a CSV file.
    with path.open(newline="", encoding="utf-8-sig") as handle, db:  # one transaction
        reader = csv.DictReader(handle)
        missing = set(columns) - set(reader.fieldnames or []) - OPTIONAL_COLUMNS
        if missing:
            raise DataError(f"{path.name}: missing columns {sorted(missing)}")
        for row in reader:
            where = f"{path.name} line {reader.line_num}"
            values = []
            for name, convert in columns.items():
                text = row[name] if name in reader.fieldnames else ""
                if text is None:
                    raise DataError(f"{where}: {name} is missing")
                try:
                    values.append(convert(text))
                except ValueError as error:
                    raise DataError(f"{where}, {name}: {error}") from error
            try:
                db.execute(insert, values)
            except (sqlite3.IntegrityError, OverflowError) as error:
                raise DataError(f"{where}: {plain_reason(error)}") from error
            count += 1
        if count == 0 and table != "open_orders":  # nothing on order is an answer
            raise DataError(f"{path.name}: the file has no rows")
    return count


def load_folder(db: sqlite3.Connection, folder) -> dict[str, int]:
    """Load the CSV files of a folder. Returns the row count of each."""
    counts = {}
    for table in COLUMNS:
        path = Path(folder) / f"{table}.csv"
        if table not in OPTIONAL or path.exists():
            counts[table] = load_csv(db, table, path)
    _check_calendar(db)
    if "open_orders" in counts:
        _check_open_orders(db)
    try:
        get_items(db)
    except ValueError as error:
        raise DataError(f"price_breaks.csv: {error}") from None
    return counts


MAX_YEARS = 10


def _check_calendar(db: sqlite3.Connection) -> None:
    """One mistyped year would put thousands of false zero days into every item."""
    first, last = (date.fromisoformat(day) for day in
                   db.execute("SELECT MIN(date), MAX(date) FROM sales").fetchone())
    if (last - first).days > MAX_YEARS * 366:
        raise DataError(f"sales.csv: dates run from {first} to {last}, more than "
                        f"{MAX_YEARS} years; is one of them mistyped?")


OPEN_ORDER_SQL = """
SELECT stock.sku, stock.on_order, COALESCE(SUM(open_orders.quantity), 0) AS listed
FROM stock LEFT JOIN open_orders ON open_orders.sku = stock.sku
GROUP BY stock.sku HAVING listed != stock.on_order
UNION ALL
SELECT sku, 0, SUM(quantity) FROM open_orders
WHERE sku NOT IN (SELECT sku FROM stock) GROUP BY sku
ORDER BY 1
"""


def _check_open_orders(db: sqlite3.Connection) -> None:
    """The open orders of a SKU must add up to its on_order in stock.csv."""
    wrong = db.execute(OPEN_ORDER_SQL).fetchone()
    if wrong:
        sku, on_order, listed = wrong
        raise DataError(f"open_orders.csv: {sku} has {listed} units on order, "
                        f"stock.csv says {on_order}")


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
