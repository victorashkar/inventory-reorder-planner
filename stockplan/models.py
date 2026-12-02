"""Plain data records shared by every module."""

from dataclasses import dataclass
from typing import Optional


@dataclass(frozen=True)
class Item:
    """One product (SKU) and the facts needed to decide how to reorder it."""

    sku: str
    supplier: str
    unit_cost: float
    unit_price: float
    order_cost: float     # fixed cost of placing one purchase order line
    pack_size: int = 1    # units per case; orders are whole cases
    min_order: int = 1    # supplier's minimum order quantity
    price_breaks: tuple = ()  # (least units, unit cost) of cheaper prices for big orders
    shelf_life: Optional[int] = None  # days a unit can be sold after it arrives

    def __post_init__(self):
        if self.unit_cost <= 0:
            raise ValueError(f"{self.sku}: unit_cost must be above zero")
        if self.unit_price < self.unit_cost:
            raise ValueError(f"{self.sku}: unit_price is below unit_cost")
        if self.order_cost < 0:
            raise ValueError(f"{self.sku}: order_cost cannot be negative")
        if self.pack_size < 1 or self.min_order < 1:
            raise ValueError(f"{self.sku}: pack_size and min_order must be at least 1")
        if self.shelf_life is not None and self.shelf_life < 1:
            raise ValueError(f"{self.sku}: shelf_life must be at least 1 day")
        last = self.unit_cost
        for least, cost in sorted(self.price_breaks):
            if least < 2 or not 0 < cost < last:
                raise ValueError(f"{self.sku}: a price break must start above 1 unit and "
                                 "be cheaper than the price for fewer units")
            last = cost

    @property
    def prices(self) -> list[tuple[int, float]]:
        """(least units, unit cost) for the list price and every break."""
        return [(1, self.unit_cost)] + sorted(self.price_breaks)

    def price_for(self, quantity: float) -> float:
        """Unit cost of an order of this size: the price of the biggest break reached."""
        cost = self.unit_cost
        for least, price in sorted(self.price_breaks):
            if least <= quantity:
                cost = price
        return cost

    @property
    def unit_margin(self) -> float:
        """Profit lost for every unit a customer wanted but could not buy."""
        return self.unit_price - self.unit_cost


@dataclass(frozen=True)
class LeadTime:
    """Average and spread of the days between ordering and receiving."""

    mean: float
    std: float
    samples: int = 0
