"""Plain data records shared by every module."""

from dataclasses import dataclass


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

    def __post_init__(self):
        if self.unit_cost <= 0:
            raise ValueError(f"{self.sku}: unit_cost must be above zero")
        if self.unit_price < self.unit_cost:
            raise ValueError(f"{self.sku}: unit_price is below unit_cost")
        if self.order_cost < 0:
            raise ValueError(f"{self.sku}: order_cost cannot be negative")
        if self.pack_size < 1 or self.min_order < 1:
            raise ValueError(f"{self.sku}: pack_size and min_order must be at least 1")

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
