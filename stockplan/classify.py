"""ABC/XYZ classes: which items matter most, and which are hard to forecast."""

import sqlite3
from statistics import mean, pstdev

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
