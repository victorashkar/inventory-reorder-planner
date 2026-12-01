"""Classes of items: which matter most, and which are hard to forecast."""

import math
import sqlite3
from dataclasses import dataclass
from statistics import mean, pstdev, pvariance

# Running share of revenue, biggest seller first. An item is A while the items
# ranked *before* it cover less than 80% of revenue, B up to 95%, then C.
ABC_SQL = """
WITH revenue AS (
    SELECT items.sku, COALESCE(SUM(sales.units), 0) * items.unit_price AS value
    FROM items LEFT JOIN sales ON sales.sku = items.sku
    GROUP BY items.sku
),
ranked AS (
    SELECT sku, value,
           SUM(value) OVER (ORDER BY value DESC, sku
                            ROWS UNBOUNDED PRECEDING) - value AS before,
           SUM(value) OVER () AS total
    FROM revenue
)
SELECT sku, value,
       CASE WHEN before < 0.80 * total THEN 'A'
            WHEN before < 0.95 * total THEN 'B'
            ELSE 'C' END
FROM ranked ORDER BY value DESC, sku
"""


def abc_classes(db: sqlite3.Connection) -> list[tuple[str, float, str]]:
    """(sku, revenue, class) sorted by revenue, largest first."""
    return db.execute(ABC_SQL).fetchall()


def xyz_class(demand: list[float]) -> str:
    """X = steady, Y = variable, Z = erratic, from week-to-week variation.

    Weekly totals are used so that an ordinary weekend peak does not count as
    erratic demand. Limits on (standard deviation / mean): 0.5 and 1.0.
    """
    # Whole weeks counted back from the last day, so the newest days always count.
    weeks = [sum(demand[start:start + 7]) for start in range(len(demand) % 7, len(demand), 7)]
    if not weeks or mean(weeks) == 0:
        return "Z"
    variation = pstdev(weeks) / mean(weeks)
    return "X" if variation < 0.5 else "Y" if variation < 1.0 else "Z"


@dataclass(frozen=True)
class Pattern:
    """How often an item sells and how much the size of a sale varies."""

    interval: float        # average days from one sale day to the next (ADI)
    size_variation: float  # (standard deviation / mean)^2 of the sale days' units

    @property
    def name(self) -> str:
        """Limits of Syntetos, Boylan and Croston (2005): 1.32 days and 0.49."""
        if math.isinf(self.interval):
            return "no demand"
        often, similar = self.interval < 1.32, self.size_variation < 0.49
        if often:
            return "smooth" if similar else "erratic"
        return "intermittent" if similar else "lumpy"


def demand_pattern(demand: list[float]) -> Pattern:
    sizes = [value for value in demand if value > 0]
    if not sizes:
        return Pattern(math.inf, 0.0)
    return Pattern(len(demand) / len(sizes), pvariance(sizes) / mean(sizes) ** 2)
