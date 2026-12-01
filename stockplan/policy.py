"""Order sizes and reorder rules."""

import math
from dataclasses import dataclass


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


@dataclass(frozen=True)
class FixedQuantity:
    """(s, Q): checked daily. At or below s, order a fixed quantity."""

    reorder_point: float
    quantity: int
    review_days: int = 1

    @property
    def level(self) -> float:
        """The stock position at which this rule acts."""
        return self.reorder_point

    @property
    def order_words(self) -> str:
        return str(self.quantity)

    def order(self, position: float, pack_size: int = 1, min_order: int = 1) -> int:
        if position > self.reorder_point:
            return 0
        # One quantity may not lift stock above s again after a huge sale.
        batches = math.floor((self.reorder_point - position) / self.quantity) + 1
        return orderable(batches * self.quantity, pack_size, min_order)


@dataclass(frozen=True)
class OrderUpTo:
    """(R, S): checked every R days. Order whatever brings stock back up to S."""

    target: float
    review_days: int

    @property
    def level(self) -> float:
        return self.target

    @property
    def order_words(self) -> str:
        return f"up to {self.target:.0f}"

    def order(self, position: float, pack_size: int = 1, min_order: int = 1) -> int:
        return orderable(self.target - position, pack_size, min_order)
