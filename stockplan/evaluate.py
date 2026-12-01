"""Replay recent months under every policy and compare stockouts and costs."""

import random
from statistics import mean

from .planner import POLICIES, Situation
from .simulate import Result, simulate


def replay(now: Situation, future: list[float], policy: str, seed: int = 1,
           replan_days: int = 28, warmup: int = 60) -> Result:
    """Run one policy over `future`, re-planning as new demand becomes known.

    The plan is remade every `replan_days` days using only demand up to the day
    before. Delivery times are drawn from the supplier's past deliveries.
    Every policy starts with the same stock: lead time plus two weeks of demand.
    """
    plans = {}

    def rule_for(day):
        block = day // replan_days
        if block not in plans:
            known = now.demand + future[:block * replan_days]
            plans[block] = POLICIES[policy](Situation(
                now.item, known, now.lead, now.lead_days, now.service, now.holding_rate)).rule
        return plans[block]

    rng = random.Random(f"{seed}-{now.item.sku}")  # same deliveries for every policy
    start = round(mean(now.demand[-28:]) * (now.lead.mean + 14))
    return simulate(now.item, future, rule_for, lambda: rng.choice(now.lead_days), start,
                    now.holding_rate, warmup=warmup)


def combine(results: list[Result]) -> Result:
    """Add up results of many items (or many repetitions)."""
    return Result(*(sum(getattr(result, field) for result in results)
                    for field in Result.__dataclass_fields__))
