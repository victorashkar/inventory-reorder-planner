"""SQLite storage: schema, CSV loading with checks, and the planning queries."""

import csv
import sqlite3
from datetime import date
from pathlib import Path

from .models import Item

SCHEMA = """
CREATE TABLE IF NOT EXISTS items (
    sku        TEXT PRIMARY KEY,
    supplier   TEXT NOT NULL,
    unit_cost  REAL NOT NULL CHECK (unit_cost > 0),
    unit_price REAL NOT NULL CHECK (unit_price >= unit_cost),
    order_cost REAL NOT NULL CHECK (order_cost >= 0),
    pack_size  INTEGER NOT NULL CHECK (pack_size >= 1),
    min_order  INTEGER NOT NULL CHECK (min_order >= 1)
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
"""


class DataError(ValueError):
    """A CSV row that cannot be trusted; the message names the file and line."""


def connect(path=":memory:") -> sqlite3.Connection:
    db = sqlite3.connect(path)
    db.execute("PRAGMA foreign_keys = ON")
    db.executescript(SCHEMA)
    return db


def _day(text: str) -> str:
    return date.fromisoformat(text.strip()).isoformat()


# For each table: the CSV columns in order, and how to convert each one.
COLUMNS = {
    "items": {"sku": str.strip, "supplier": str.strip, "unit_cost": float,
              "unit_price": float, "order_cost": float, "pack_size": int,
              "min_order": int},
    "sales": {"date": _day, "sku": str.strip, "units": int, "in_stock": int},
    "deliveries": {"supplier": str.strip, "ordered": _day, "received": _day},
}


def load_csv(db: sqlite3.Connection, table: str, path) -> int:
    """Load one CSV file into a table. Any bad row stops and undoes the load."""
    columns = COLUMNS[table]
    path = Path(path)
    insert = (f"INSERT INTO {table} ({', '.join(columns)}) "
              f"VALUES ({', '.join('?' for _ in columns)})")
    count = 0
    with path.open(newline="") as handle, db:  # `with db` = one transaction
        reader = csv.DictReader(handle)
        missing = set(columns) - set(reader.fieldnames or [])
        if missing:
            raise DataError(f"{path.name}: missing columns {sorted(missing)}")
        for row in reader:
            try:
                db.execute(insert, [convert(row[name]) for name, convert in columns.items()])
            except (ValueError, TypeError, AttributeError, sqlite3.IntegrityError) as error:
                raise DataError(f"{path.name} line {reader.line_num}: {error}") from error
            count += 1
    return count


def load_folder(db: sqlite3.Connection, folder) -> dict[str, int]:
    """Load items, sales and deliveries. Returns the row count of each."""
    return {table: load_csv(db, table, Path(folder) / f"{table}.csv")
            for table in ("items", "sales", "deliveries")}


def get_items(db: sqlite3.Connection) -> list[Item]:
    rows = db.execute("SELECT sku, supplier, unit_cost, unit_price, order_cost, "
                      "pack_size, min_order FROM items ORDER BY sku")
    return [Item(*row) for row in rows]
