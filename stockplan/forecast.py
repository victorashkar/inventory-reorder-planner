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
