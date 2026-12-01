"""Order sizes and reorder rules."""

import math


def economic_order_quantity(daily_demand: float, order_cost: float, unit_cost: float,
                            holding_rate: float) -> float:
    """EOQ: the order size where yearly ordering and holding costs are balanced."""
    if holding_rate <= 0:
        raise ValueError("holding_rate must be above zero")
    return math.sqrt(2 * daily_demand * 365 * order_cost / (unit_cost * holding_rate))


def orderable(quantity: float, pack_size: int = 1, min_order: int = 1) -> int:
    """Round up to whole packs, and at least the supplier's minimum."""
    if quantity <= 0:
        return 0
    wanted = max(quantity, min_order)
    # The tiny tolerance keeps 12.0000001 from becoming two packs of 12.
    return math.ceil(wanted / pack_size - 1e-9) * pack_size
