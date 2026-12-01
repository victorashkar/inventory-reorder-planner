# Benchmark results

Measured with `python benchmark.py` on synthetic data, Python 3.9 on macOS. Sections 1
to 4 use fixed seeds and come out the same on each run; section 5 depends on the machine.

## 1. Service promised vs. achieved (200,000 simulated days each)

| Formula | Target | Achieved | Cycles |
|---|---|---|---|
| cycle service, checked daily | 90% | 91.9% | 26485 |
| cycle service, checked weekly | 90% | 89.4% | 28362 |
| fill rate, checked daily | 90% | 91.7% | 26500 |
| cycle service, checked daily | 95% | 95.9% | 26478 |
| cycle service, checked weekly | 95% | 94.3% | 28381 |
| fill rate, checked daily | 95% | 96.1% | 26498 |
| cycle service, checked daily | 98% | 98.3% | 26493 |
| cycle service, checked weekly | 98% | 97.8% | 28360 |
| fill rate, checked daily | 98% | 98.3% | 26511 |

## 2. Forecast error on unseen 14-day totals (120 SKU histories)

| Method | Bias | WAPE | WAPE steady | WAPE trend | WAPE yearly | WAPE weekday | WAPE intermittent |
|---|---|---|---|---|---|---|---|
| moving_average | -0.8% | 18.6% | 14.0% | 11.6% | 16.8% | 15.1% | 61.7% |
| last_week | -0.7% | 26.0% | 18.8% | 18.9% | 18.4% | 20.8% | 91.4% |
| smoothing | -1.0% | 17.1% | 12.6% | 11.0% | 16.4% | 13.2% | 55.7% |
| weekday_smoothing | -1.6% | 17.2% | 12.6% | 11.0% | 16.5% | 13.1% | 56.9% |
| damped_trend | -0.7% | 17.5% | 13.2% | 11.1% | 15.6% | 13.8% | 58.3% |
| intermittent | -5.1% | 18.8% | 14.7% | 14.2% | 16.4% | 15.8% | 53.0% |
| fading_intermittent | -0.7% | 18.8% | 14.4% | 13.1% | 16.1% | 15.8% | 58.3% |
| last_year | +1.8% | 21.6% | 16.8% | 14.8% | 14.9% | 18.9% | 74.0% |
| chosen per SKU | -1.2% | 17.5% | 13.4% | 11.7% | 15.4% | 13.9% | 56.9% |

## 3. Demand on out-of-stock days

|  | Units | Share of true demand |
|---|---|---|
| True demand | 6,525 | 100.0% |
| Raw sales | 0 | 0.0% |
| After filling in | 6,599 | 101.1% |

1,331 out-of-stock SKU-days.

## 4. Policies at a 95% target (180 counted days, 120 SKU histories, 5 delivery draws)

| Policy | Fill rate | Cycle service | Days with a stockout | Holding cost | Ordering cost | Lost margin | Total cost |
|---|---|---|---|---|---|---|---|
| days_of_cover | 98.3% | 85.6% | 1.26% | 38,053 | 19,185 | 29,872 | 87,109 |
| demand_spread | 99.0% | 91.7% | 0.70% | 30,902 | 18,798 | 21,471 | 71,171 |
| forecast_error | 99.3% | 92.7% | 0.52% | 31,097 | 18,887 | 14,073 | 64,057 |
| fill_rate | 96.0% | 65.7% | 3.09% | 23,867 | 18,042 | 79,794 | 121,703 |
| cost_balance | 99.6% | 95.0% | 0.36% | 34,001 | 18,776 | 6,580 | 59,357 |
| resampled | 99.2% | 94.2% | 0.40% | 32,312 | 19,039 | 16,640 | 67,991 |
| weekly_review | 98.1% | 94.1% | 1.48% | 18,982 | 77,369 | 33,050 | 129,401 |

## 5. Speed on this machine (one process)

| Measure | Result |
|---|---|
| Plan one SKU (8 forecasts, 12-fold backtest) | 7.2 ms |
| Simulation | 2,118,616 SKU-days per second |

1,008,000 SKU-days simulated in section 4. Whole run: 48 s.

## What the results say

- **The formulas work when their assumptions hold.** In section 1 demand is stable and every
  result is within 2 percentage points of the target. Checked daily they land slightly
  high, because a whole review day is added to the protection period.
- **On changing demand they fall short.** In section 4 `forecast_error` reaches 92.7% cycle
  service against a 95% target. Demand drifts, peaks and is not bell-shaped, and the
  winning backtest error is a little too optimistic.
- **No forecast is best everywhere.** On a yearly wave `last_year` has the smallest error
  (14.9%) and it is nearly the worst on intermittent items (74.0%). Croston/SBA
  (`intermittent`) is best on intermittent items (53.0%) and poor on trends.
- **Choosing per SKU did not beat one simple method.** 17.5% against 17.1% for plain
  smoothing everywhere. With about twelve backtest points, part of the choice is luck.
  Choosing helps on yearly items (15.4% against 16.4%) and costs a little elsewhere.
- **TSB (`fading_intermittent`) does not win here**, because no generated item dies out, which
  is the case it is made for.
- **`cost_balance` is cheapest, partly by construction.** The simulator charges a lost unit
  exactly its margin, which is also what this policy assumes. If a lost sale costs more or
  less than that in reality, the advantage shrinks.
- **`fill_rate` is not a bug.** 95% means a different thing there: 95% of units sold from the
  shelf. It reaches 96.0% with much less stock, but with these margins the lost
  sales cost more than the stock saved.
- **`weekly_review` is expensive here** because it orders nearly every week and each order
  has a fixed cost. It holds the least stock.
