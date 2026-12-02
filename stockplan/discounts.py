"""Quantity discounts: bigger orders that are cheaper per unit.

The supplier's price list has breaks: from a break quantity on, every unit of the
order costs the lower price (an all-units discount). The EOQ formula cannot see
this, because the price jumps in steps. The usual way is to compare one candidate
per price, the EOQ at that price, raised to the break if it is below it, and keep
the one with the lowest yearly cost of buying, ordering and holding.
"""

from dataclasses import dataclass

from .models import Item
from .policy import economic_order_quantity, orderable


@dataclass(frozen=True)
class Option:
    quantity: int
    unit_cost: float
    yearly_cost: float  # buying + ordering + holding the order while it sells


def yearly_cost(yearly_demand: float, quantity: float, unit_cost: float, order_cost: float,
                holding_rate: float) -> float:
    """Buying all units, placing yearly_demand / quantity orders, and holding on
    average half an order."""
    return (yearly_demand * unit_cost + yearly_demand / quantity * order_cost
            + quantity / 2 * unit_cost * holding_rate)


def options(item: Item, daily: float, holding_rate: float, limit: float) -> list[Option]:
    """One candidate order size per price, in whole packs.

    `limit` is the most units one order may have; a break above it is not
    considered, but the list price is always a candidate.
    """
    result = []
    for least, price in item.prices:
        if least > max(1.0, limit):
            continue
        eoq = economic_order_quantity(daily, item.order_cost, price, holding_rate)
        quantity = orderable(max(least, min(eoq, limit)), item.pack_size, item.min_order)
        paid = item.price_for(quantity)
        result.append(Option(quantity, paid, yearly_cost(daily * 365, quantity, paid,
                                                         item.order_cost, holding_rate)))
    return result


def best_option(item: Item, daily: float, holding_rate: float, limit: float) -> Option:
    return min(options(item, daily, holding_rate, limit), key=lambda option: option.yearly_cost)
