"""Replay recent months under every policy and compare stockouts and costs."""

import random
from dataclasses import replace
from statistics import mean
from typing import Optional

from .planner import POLICIES, Situation
from .simulate import Result, simulate


WARMUP = 60  # days run first and not counted, so that the starting stock does not matter


def replay(now: Situation, future: list[float], policy: str, seeds=(1,),
           replan_days: int = 28, warmup: int = WARMUP, trace=None,
           lost_sale_cost: Optional[float] = None) -> Result:
    """Run one policy over `future`, re-planning as new demand becomes known.

    The plan is remade every `replan_days` days using only demand up to the day
    before. Delivery times are drawn from the supplier's past deliveries, once
    per seed, and the results of all seeds are added up. Plans do not depend on
    the deliveries drawn, so they are made once and shared by all seeds.
    `trace` receives the days of every seed, one after the other.
    Every policy starts with the same stock: lead time plus two weeks of demand.
    A lost sale is charged `lost_sale_cost`, by default what the planner assumes;
    a different value tests a planner that is wrong about it.
    """
    if len(future) <= warmup:
        raise ValueError(f"the replay must be longer than the {warmup} days that are run "
                         "first and not counted")
    rules = []
    for first in range(0, len(future), replan_days):
        known = replace(now, demand=now.demand + future[:first])
        rules.append(POLICIES[policy](known).rule)
    start = round(mean(now.demand[-28:]) * (now.lead.mean + 14))

    results = []
    for seed in seeds:
        rng = random.Random(f"{seed}-{now.item.sku}")  # same for every policy
        results.append(simulate(
            now.item, future, lambda day: rules[day // replan_days],
            lambda: rng.choice(now.lead_days), start, now.holding_rate,
            warmup=warmup, trace=trace,
            lost_sale_cost=now.lost_sale_cost if lost_sale_cost is None else lost_sale_cost))
    return combine(results)


def combine(results: list[Result]) -> Result:
    """Add up results of many items (or many repetitions)."""
    return Result(*(sum(getattr(result, field) for result in results)
                    for field in Result.__dataclass_fields__))
