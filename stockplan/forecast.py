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
