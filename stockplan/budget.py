"""Orders when the money is not enough for all of them.

The proposals come most urgent first. Each is paid in full while the money
lasts. One that does not fit is cut to the whole packs that fit, if that still
meets the supplier's minimum and lifts the stock position above the reorder
level; otherwise it waits for the next budget. A smaller order would cost a
whole order line and leave the item to be ordered again tomorrow.
"""

import math
from dataclasses import dataclass

from .orders import Proposal


@dataclass(frozen=True)
class Funded:
    proposal: Proposal
    quantity: int           # units that the money pays for; 0 = postponed

    @property
    def value(self) -> float:
        return self.quantity * self.proposal.item.price_for(self.quantity)

    @property
    def cut(self) -> bool:
        return self.quantity < self.proposal.quantity


def within_budget(proposals: list[Proposal], money: float) -> list[Funded]:
    """The orders that `money` pays for, in the order of `proposals`."""
    # nan would pass "money < 0" and then fail every comparison below, so that
    # every order was postponed without a word; inf is no budget at all.
    if not math.isfinite(money):
        raise ValueError(f"the budget must be a number, not {money}")
    if money < 0:
        raise ValueError("the budget cannot be negative")
    result = []
    for p in proposals:
        quantity = p.quantity if p.value <= money else _packs_that_fit(p, money)
        funded = Funded(p, quantity)
        money -= funded.value
        result.append(funded)
    return result


def _packs_that_fit(p: Proposal, money: float) -> int:
    """Most whole packs below the full order that `money` pays for, or 0."""
    size = p.item.pack_size
    smallest = max(p.item.min_order, math.floor(p.level - p.position) + 1)
    # Counted down one pack at a time, because a price break can make more units
    # cheaper than fewer.
    for quantity in range((p.quantity - 1) // size * size, 0, -size):
        if quantity < smallest:
            break
        if quantity * p.item.price_for(quantity) <= money:
            return quantity
    return 0
