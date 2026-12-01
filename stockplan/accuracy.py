"""Measure forecasts on days they have not seen (rolling-origin backtest).

A reorder point has to cover total demand until the next delivery, so the error
measured here is of the *total over the horizon*, not of single days.
"""

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Score:
    rmse: float   # typical size of the error in the horizon total, in units
    wape: float   # total absolute error / total demand (0.2 = 20% off)
    bias: float   # total (forecast - actual) / total demand; above 0 = too high
    tests: int    # how many forecasts were compared


def backtest_origins(length: int, horizon: int, tests: int = 12, warmup: int = 84) -> list[int]:
    """Days from which to forecast: the latest ones, spaced at most one horizon
    apart, always leaving `warmup` days to learn from."""
    last = length - horizon
    if last < warmup:
        return []
    step = max(1, min(horizon, (last - warmup) // max(1, tests - 1)))
    return sorted(day for day in range(last, warmup - 1, -step))[-tests:]


def backtest(method, demand: list[float], horizon: int, tests: int = 12) -> Score:
    """Pretend to stand on each origin day, forecast, and compare with reality."""
    errors, actual_total = [], 0.0
    for origin in backtest_origins(len(demand), horizon, tests):
        predicted = sum(method(demand[:origin], horizon))
        actual = sum(demand[origin:origin + horizon])
        errors.append(predicted - actual)
        actual_total += actual
    if not errors:
        raise ValueError("not enough history to backtest this horizon")
    scale = actual_total if actual_total > 0 else math.inf
    return Score(
        rmse=math.sqrt(sum(e * e for e in errors) / len(errors)),
        wape=sum(abs(e) for e in errors) / scale,
        bias=sum(errors) / scale,
        tests=len(errors),
    )


def choose_method(methods: dict, demand: list[float], horizon: int) -> tuple[str, Score]:
    """The method with the smallest backtest RMSE.

    RMSE is used because it is the number safety stock is later built from.
    With too little history to test, fall back to the moving average and take
    the spread of daily demand as the error: std * sqrt(horizon).
    """
    if not backtest_origins(len(demand), horizon):
        average = sum(demand) / len(demand) if demand else 0.0
        variance = sum((d - average) ** 2 for d in demand) / max(1, len(demand))
        return "moving_average", Score(math.sqrt(variance * horizon), math.inf, 0.0, 0)
    scores = {name: backtest(method, demand, horizon) for name, method in methods.items()}
    best = min(scores, key=lambda name: scores[name].rmse)
    return best, scores[best]
