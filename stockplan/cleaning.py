"""Estimate the demand that was hidden by stockouts.

Sales are not demand: when the shelf is empty, sales are zero however many
customers asked. Planning on raw sales would set reorder points too low for
exactly the items that already run out.
"""

from statistics import mean


def fill_stockout_days(units: list[int], in_stock: list[bool], window: int = 56) -> list[float]:
    """Replace out-of-stock days by the usual demand around that time.

    A day marked out of stock may still have sold something before the shelf was
    empty. Those units were certainly wanted, so the estimate is never below them.

    The estimate is the average of in-stock days up to `window` days before and
    after. If at least four of them fall on the same weekday, only those count,
    so that a missing Saturday is filled with other Saturdays.
    """
    if len(units) != len(in_stock):
        raise ValueError("units and in_stock must have the same length")
    cleaned = [float(value) for value in units]
    for day, available in enumerate(in_stock):
        if available:
            continue
        nearby = [other for other in range(max(0, day - window),
                                           min(len(units), day + window + 1))
                  if in_stock[other]]
        same_weekday = [other for other in nearby if (other - day) % 7 == 0]
        chosen = same_weekday if len(same_weekday) >= 4 else nearby
        # With no in-stock day in reach the sales are the only evidence.
        usual = mean(units[other] for other in chosen) if chosen else 0.0
        cleaned[day] = max(float(units[day]), usual)
    return cleaned
