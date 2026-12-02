"""Replay recent months under every policy and compare stockouts and costs."""

import random
from dataclasses import replace
from statistics import mean
from typing import Optional

from .cleaning import fill_stockout_days
from .planner import POLICIES, Situation
from .simulate import Day, Result, simulate


WARMUP = 60  # days run first and not counted, so that the starting stock does not matter


def replay(now: Situation, future: list[float], policy: str, seeds=(1,),
           replan_days: int = 28, warmup: int = WARMUP, trace=None,
           lost_sale_cost: Optional[float] = None, slower: float = 1.0) -> Result:
    """Run one policy over `future`, re-planning as sales become known.

    The plan is remade every `replan_days` days from what was sold up to the day
    before, as a planner would see it: a day that ran out shows only what was
    sold, and is filled in like any stockout day, with the days known then.
    Delivery times are drawn from the supplier's past deliveries, once per seed,
    and the results of all seeds are added up. `trace` receives the days of
    every seed, one after the other.
    Every policy starts with the same stock: lead time plus two weeks of demand.
    A lost sale is charged `lost_sale_cost`, by default what the planner assumes;
    a different value tests a planner that is wrong about it. `slower` stretches
    every delivery time drawn, for a supplier that is slower than its record.
    """
    if len(future) <= warmup:
        raise ValueError(f"the replay must be longer than the {warmup} days that are run "
                         "first and not counted")
    start = round(mean(now.demand[-28:]) * (now.lead.mean + 14))
    plans = {}  # what was sold -> rule; seeds that sold the same share a plan

    def rule_from(days: list[Day]):
        sold = tuple((day.wanted - day.short, day.short == 0) for day in days)
        if sold not in plans:
            units = now.demand + [units for units, _ in sold]
            in_stock = [True] * len(now.demand) + [available for _, available in sold]
            known = replace(now, demand=fill_stockout_days(units, in_stock))
            plans[sold] = POLICIES[policy](known).rule
        return plans[sold]

    results = []
    for seed in seeds:
        rng = random.Random(f"{seed}-{now.item.sku}")  # same for every policy
        days, rules = [], {}

        def rule_for(day):
            block = day // replan_days
            if block not in rules:
                rules[block] = rule_from(days)  # days holds the days before this one
            return rules[block]

        results.append(simulate(
            now.item, future, rule_for, lambda: round(rng.choice(now.lead_days) * slower), start,
            now.holding_rate, warmup=warmup, trace=days,
            lost_sale_cost=now.lost_sale_cost if lost_sale_cost is None else lost_sale_cost))
        if trace is not None:
            trace.extend(days)
    return combine(results)


def replay_all(pairs: list[tuple[Situation, list[float]]], seeds=(1,),
               step=lambda: None) -> dict[str, Result]:
    """Every policy over every (known situation, hidden demand) pair, added up per
    policy. `step()` is called after each item and policy, len(pairs) x
    len(POLICIES) times, so that a caller can show progress."""
    results = {}
    for policy in POLICIES:
        parts = []
        for now, future in pairs:
            parts.append(replay(now, future, policy, seeds))
            step()
        results[policy] = combine(parts)
    return results


def combine(results: list[Result]) -> Result:
    """Add up results of many items (or many repetitions)."""
    return Result(*(sum(getattr(result, field) for result in results)
                    for field in Result.__dataclass_fields__))
