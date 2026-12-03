"""The choices a planner makes, stored in the database next to the data."""

import sqlite3
from dataclasses import asdict, dataclass, fields

from .planner import POLICIES
from .safety_stock import check_share


@dataclass(frozen=True)
class Settings:
    policy: str = "forecast_error"
    service_a: float = 0.98     # service target for each ABC class
    service_b: float = 0.95
    service_c: float = 0.90
    holding_rate: float = 0.25  # yearly cost of holding stock / its value
    lost_sale_multiple: float = 1.0  # a lost sale costs this many times its margin

    def __post_init__(self):
        if self.policy not in POLICIES:
            raise ValueError(f"unknown policy {self.policy!r}")
        for name in ("service_a", "service_b", "service_c"):
            check_share(getattr(self, name), f"service for class {name[-1].upper()}")
        if not 0 < self.holding_rate <= 2:
            raise ValueError("holding rate must be above 0 and at most 2 (200% a year)")
        if not 0 < self.lost_sale_multiple <= 10:
            raise ValueError("a lost sale must cost above 0 and at most 10 times its margin")

    def service_for(self, abc: str) -> float:
        return {"A": self.service_a, "B": self.service_b, "C": self.service_c}[abc]


def save(db: sqlite3.Connection, settings: Settings) -> None:
    with db:
        db.executemany("INSERT OR REPLACE INTO settings VALUES (?, ?)",
                       [(name, str(value)) for name, value in asdict(settings).items()])


def load(db: sqlite3.Connection) -> Settings:
    """Saved settings; anything never saved keeps its default."""
    saved = dict(db.execute("SELECT name, value FROM settings"))
    return Settings(**{field.name: field.type(saved[field.name])
                       for field in fields(Settings) if field.name in saved})


SYNTHETIC = "synthetic sample data"
REAL_SALES = ("real sales of a UK online shop, 2009-2011 (UCI Online Retail II); "
              "costs, supplier and delivery times are assumed")


def save_source(db: sqlite3.Connection, source: str) -> None:
    """Remember where the data came from, so that every page can say it."""
    with db:
        db.execute("INSERT OR REPLACE INTO settings VALUES ('source', ?)", (source,))


def load_source(db: sqlite3.Connection) -> str:
    row = db.execute("SELECT value FROM settings WHERE name = 'source'").fetchone()
    return row[0] if row else "files of unknown origin"
