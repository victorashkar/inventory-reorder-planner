"""CSV files into the database: each value converted, each row checked, and a
refused row reported in words that name the file, the line and the column."""

import csv
import math
import sqlite3
from datetime import date
from pathlib import Path

from .database import get_items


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


def convert_row(table: str, row: dict, where: str) -> list:
    """The values of one CSV row in the table's column order, each converted.

    A column left out of the file (only shelf_life may be) counts as empty; a row
    cut short has None in its last columns and is refused. `where` starts the message.
    """
    values = []
    for name, convert in COLUMNS[table].items():
        text = row.get(name, "")
        if text is None:
            raise DataError(f"{where}: {name} is missing")
        try:
            values.append(convert(text))
        except ValueError as error:
            raise DataError(f"{where}, {name}: {error}") from error
    return values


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
            values = convert_row(table, row, where)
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
