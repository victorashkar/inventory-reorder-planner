"""Demand forecasting methods.

Every method has the same shape: give it the past daily demand (oldest first)
and a number of days, get back one expected demand per future day.
"""


def moving_average(history: list[float], horizon: int, window: int = 28) -> list[float]:
    """The average of the last four weeks, repeated."""
    recent = history[-window:]
    level = sum(recent) / len(recent) if recent else 0.0
    return [level] * horizon


def last_week(history: list[float], horizon: int) -> list[float]:
    """Repeat the last seven days. The simplest forecast that knows weekdays."""
    if len(history) < 7:
        return moving_average(history, horizon)
    week = history[-7:]
    return [float(week[day % 7]) for day in range(horizon)]


ALPHAS = (0.03, 0.06, 0.12, 0.25, 0.5)


def _smooth(history: list[float], alpha: float) -> tuple[float, float]:
    """Exponential smoothing. Returns the last level and the squared error.

    The level starts at the average of the first four weeks, and errors inside
    those weeks are not counted because the start value has already seen them.
    """
    start = min(28, len(history))
    level = sum(history[:start]) / start
    error = 0.0
    for value in history[start:]:
        miss = value - level
        error += miss * miss
        level += alpha * miss
    return level, error


def exponential_smoothing(history: list[float], horizon: int) -> list[float]:
    """Weighted average that trusts recent days more.

    Alpha (how fast old days are forgotten) is the one in ALPHAS that would have
    predicted the past best, one day ahead.
    """
    if not history:
        return [0.0] * horizon
    level, _ = min((_smooth(history, alpha) for alpha in ALPHAS), key=lambda fit: fit[1])
    return [level] * horizon


def weekday_factors(history: list[float], weeks: int = 12) -> list[float]:
    """How busy each position in the week is; 1.0 is an average day.

    Position 0 is the weekday of the first day in `history`.
    """
    first = max(0, len(history) - weeks * 7)
    totals, counts = [0.0] * 7, [0] * 7
    for day in range(first, len(history)):
        totals[day % 7] += history[day]
        counts[day % 7] += 1
    overall = sum(totals) / max(1, sum(counts))
    if overall == 0 or min(counts) == 0:
        return [1.0] * 7
    return [totals[k] / counts[k] / overall for k in range(7)]


def weekday_smoothing(history: list[float], horizon: int) -> list[float]:
    """Remove the weekday pattern, smooth what is left, put the pattern back."""
    factors = weekday_factors(history)
    # Where a weekday never sells there is nothing to divide by; leave it as is.
    flat = [value / factors[day % 7] if factors[day % 7] > 0 else value
            for day, value in enumerate(history)]
    base = exponential_smoothing(flat, horizon)
    return [base[step] * factors[(len(history) + step) % 7] for step in range(horizon)]
