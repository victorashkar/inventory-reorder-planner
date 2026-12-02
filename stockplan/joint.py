"""Joint orders: add items that are nearly due to a supplier's order of today.

Each delivery from a supplier has a cost of its own (freight, receiving) that
is shared by every item on it. An item that is not due yet, from a supplier
that gets an order today anyway, can be ordered now instead of with a delivery
of its own a few days later. That saves the delivery cost and holds its order
for those days longer:

    extra holding = order size x unit cost x holding rate x days early / 365

The item is added when the extra holding is less than the delivery cost, and
only if it would be due within WINDOW days: further ahead, its own later
delivery may well be shared with other items, so the saving is not sure.
"""

from dataclasses import replace

from .orders import Proposal
from .planner import Plan
from .policy import FixedQuantity

WINDOW = 14  # days ahead an item may be ordered early


def days_early(p: Proposal, plan: Plan) -> float:
    """Days until the item's stock position would reach its reorder level."""
    return (p.position - p.level) / plan.daily_demand


def extra_holding(p: Proposal, plan: Plan, holding_rate: float) -> float:
    return (plan.rule.quantity * p.item.unit_cost * holding_rate
            * days_early(p, plan) / 365)


def add_to_joint_orders(proposals: list[Proposal], plans: dict[str, Plan],
                        delivery_cost: dict[str, float], holding_rate: float) -> list[Proposal]:
    """The proposals, with items worth adding to today's orders marked "add"."""
    ordered = {p.item.supplier for p in proposals if p.quantity}
    result = []
    for p in proposals:
        plan = plans[p.item.sku]
        if (p.status == "wait" and p.item.supplier in ordered
                and isinstance(plan.rule, FixedQuantity) and days_early(p, plan) <= WINDOW
                and extra_holding(p, plan, holding_rate) < delivery_cost.get(p.item.supplier, 0)):
            p = replace(p, quantity=plan.rule.quantity, status="add")
        result.append(p)
    return result
