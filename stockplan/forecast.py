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


def damped_trend(history: list[float], horizon: int, beta: float = 0.02,
                 damping: float = 0.98) -> list[float]:
    """Holt's method: smooth a level and a daily slope, and fade the slope out.

    Fading (damping) stops a short run of growth from being extended for ever.
    """
    if len(history) < 28:
        return moving_average(history, horizon)

    def fit(alpha):
        level, slope, error = sum(history[:28]) / 28, 0.0, 0.0
        for value in history[28:]:
            expected = level + damping * slope
            miss = value - expected
            error += miss * miss
            level = expected + alpha * miss
            slope = damping * slope + alpha * beta * miss
        return error, level, slope

    _, level, slope = min(fit(alpha) for alpha in ALPHAS)
    result, fade, total = [], 1.0, 0.0
    for _ in range(horizon):
        fade *= damping
        total += fade
        result.append(max(0.0, level + slope * total))
    return result


def intermittent(history: list[float], horizon: int, alpha: float = 0.1) -> list[float]:
    """Croston's method with the Syntetos-Boylan correction, for rare demand.

    Smooths two things separately: how big a sale is when there is one, and how
    many days pass between sales. Demand per day is size / gap; the factor
    (1 - alpha / 2) removes the known upward bias of that ratio.
    """
    size = gap = None
    days_since = 0
    for value in history:
        days_since += 1
        if value > 0:
            if size is None:
                size, gap = float(value), float(days_since)
            else:
                size += alpha * (value - size)
                gap += alpha * (days_since - gap)
            days_since = 0
    if size is None:
        return [0.0] * horizon
    return [(1 - alpha / 2) * size / gap] * horizon


def fading_intermittent(history: list[float], horizon: int, alpha: float = 0.1,
                        beta: float = 0.05) -> list[float]:
    """TSB (Teunter, Syntetos, Babai): rare demand that may be dying out.

    Smooths the size of a sale and the chance that a day has one. The chance is
    updated every day, so it falls while nothing sells; Croston's method only
    learns on a sale and would keep its old forecast for ever.
    """
    size = chance = None
    for day, value in enumerate(history):
        if size is None:
            if value > 0:
                size, chance = float(value), 1 / (day + 1)
        elif value > 0:
            size += alpha * (value - size)
            chance += beta * (1 - chance)
        else:
            chance -= beta * chance
    if size is None:
        return [0.0] * horizon
    return [chance * size] * horizon


YEAR = 364  # 52 whole weeks, so that a Saturday is compared with a Saturday


def last_year(history: list[float], horizon: int, window: int = 28) -> list[float]:
    """Today's level, moved the way demand moved at this time last year.

    index = last year's demand around the day to forecast (four weeks, centred)
            / last year's demand in the four weeks that match the latest four weeks
    Limited to 0.5 ... 2, because a quiet month last year can make it explode.
    Needs a year, plus the four weeks that are compared; else the moving average.
    """
    today = len(history)
    if today < YEAR + window:
        return moving_average(history, horizon, window)
    level = sum(history[-window:]) / window
    then = history[today - YEAR - window:today - YEAR]
    base = sum(then) / window
    if base == 0:
        return [level] * horizon
    result = []
    for step in range(horizon):
        middle = today - YEAR + step % YEAR
        around = history[middle - window // 2:middle + window // 2]
        index = sum(around) / len(around) / base
        result.append(level * min(2.0, max(0.5, index)))
    return result


def combined(history: list[float], horizon: int) -> list[float]:
    """The average of smoothing, weekday smoothing and damped trend.

    Methods that are wrong in different ways partly cancel out, so an average
    is rarely the worst and often close to the best, without having to choose.
    """
    parts = [exponential_smoothing(history, horizon), weekday_smoothing(history, horizon),
             damped_trend(history, horizon)]
    return [sum(day) / len(parts) for day in zip(*parts)]


METHODS = {
    "moving_average": moving_average,
    "last_week": last_week,
    "smoothing": exponential_smoothing,
    "weekday_smoothing": weekday_smoothing,
    "damped_trend": damped_trend,
    "intermittent": intermittent,
    "fading_intermittent": fading_intermittent,
    "last_year": last_year,
    "combined": combined,
}
