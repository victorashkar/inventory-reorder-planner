# Benchmark results

Measured with `python benchmark.py` on synthetic data, Python 3.9 on macOS. Sections 1
to 6 use fixed seeds and come out the same on each run; section 7 depends on the machine.
120 item histories: 40 items from each of three generated data sets, six demand patterns, the
last 240 days hidden from the planner.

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

| Method | Bias | WAPE | WAPE steady | WAPE trend | WAPE yearly | WAPE weekday | WAPE intermittent | WAPE fading |
|---|---|---|---|---|---|---|---|---|
| moving_average | -0.2% | 19.0% | 13.8% | 14.1% | 16.6% | 13.5% | 57.3% | 78.4% |
| last_week | +0.4% | 25.3% | 17.7% | 20.3% | 17.3% | 18.6% | 87.3% | 110.9% |
| smoothing | +0.4% | 17.3% | 12.3% | 12.9% | 15.3% | 12.0% | 51.7% | 77.7% |
| weekday_smoothing | -0.2% | 17.6% | 12.3% | 13.0% | 15.4% | 12.1% | 53.4% | 83.4% |
| damped_trend | +0.2% | 17.6% | 12.9% | 13.3% | 14.6% | 12.6% | 54.1% | 74.2% |
| intermittent | -3.4% | 19.0% | 14.6% | 15.5% | 15.6% | 14.2% | 50.2% | 91.0% |
| fading_intermittent | +1.2% | 19.1% | 13.9% | 15.3% | 15.0% | 14.4% | 53.6% | 97.4% |
| last_year | +1.8% | 21.2% | 16.8% | 16.7% | 13.6% | 15.7% | 70.8% | 95.6% |
| combined | +0.1% | 17.3% | 12.5% | 13.0% | 14.9% | 12.2% | 52.6% | 77.1% |
| chosen per SKU | +0.2% | 17.5% | 12.3% | 14.5% | 14.1% | 12.6% | 50.4% | 89.3% |

## 3. Demand on out-of-stock days

|  | Units | Share of true demand |
|---|---|---|
| True demand | 7,243 | 100.0% |
| Raw sales | 0 | 0.0% |
| After filling in | 7,034 | 97.1% |

1,243 out-of-stock SKU-days.

## 4. Policies at a 95% target (180 counted days, 120 SKU histories, 5 delivery draws)

| Policy | Fill rate | Cycle service | Days with a stockout | Holding cost | Ordering cost | Lost sales | Discount | Total cost |
|---|---|---|---|---|---|---|---|---|
| days_of_cover | 98.5% | 85.6% | 1.17% | 31,470 | 16,526 | 25,689 | 0 | 73,685 |
| demand_spread | 99.2% | 90.2% | 0.63% | 38,213 | 13,017 | 13,208 | 44,865 | 19,573 |
| forecast_error | 99.3% | 91.5% | 0.47% | 38,513 | 12,984 | 11,702 | 44,114 | 19,085 |
| fill_rate | 96.2% | 59.7% | 2.77% | 30,805 | 12,466 | 62,211 | 44,445 | 61,037 |
| cost_balance | 99.5% | 93.3% | 0.40% | 39,763 | 13,128 | 8,091 | 43,877 | 17,105 |
| resampled | 99.6% | 95.4% | 0.26% | 41,009 | 14,342 | 6,855 | 43,725 | 18,482 |
| weekly_review | 98.0% | 93.7% | 1.49% | 17,443 | 66,279 | 32,057 | 0 | 115,779 |

## 5. When a lost sale costs 3 times its margin

| Planner | Fill rate | Cycle service | Holding cost | Lost sales | Total cost |
|---|---|---|---|---|---|
| forecast_error at 95% | 99.3% | 91.5% | 38,513 | 35,105 | 42,488 |
| cost_balance, assumes 1x margin | 99.5% | 93.3% | 39,763 | 24,274 | 33,287 |
| cost_balance, knows 3x margin | 99.7% | 96.2% | 42,399 | 13,238 | 24,254 |

## 6. When deliveries take 1.5 times as long as before

| Policy | Cycle service, as before | Cycle service, slower | Fill rate, as before | Fill rate, slower |
|---|---|---|---|---|
| days_of_cover | 85.6% | 58.9% | 98.5% | 92.1% |
| forecast_error | 91.5% | 57.7% | 99.3% | 93.4% |
| resampled | 95.4% | 68.3% | 99.6% | 94.5% |
| weekly_review | 93.7% | 77.0% | 98.0% | 88.5% |

## 7. Speed on this machine (one process)

| Measure | Result |
|---|---|
| Plan one SKU (9 forecasts, 12-fold backtest) | 13.8 ms |
| Simulation | 2,030,326 SKU-days per second |

1,008,000 SKU-days simulated in section 4. Whole run: 467 s.


## What the results say

- **The formulas work when their assumptions hold.** In section 1 demand is stable and every
  result is within 2 percentage points of the target. Checked daily they land slightly
  high, because a whole review day is added to the protection period.
- **On changing demand they fall short.** In section 4 `forecast_error` reaches 91.5% cycle
  service against a 95% target, and the plans are now remade from sales, not from the demand
  that was lost. Demand drifts, peaks and dies out, and the winning backtest error is a little
  too optimistic. `resampled`, which reads the level off past demand, is the only one to reach
  the target (95.4%).
- **No forecast is best everywhere.** On a yearly wave `last_year` has the smallest error
  (13.6%), and on intermittent items Croston/SBA (`intermittent`, 50.2%) does. Both are poor
  elsewhere.
- **Choosing per item and averaging did not beat plain smoothing.** Choosing gave 17.5%,
  the average of three methods (`combined`) 17.3%, smoothing for all 17.3%. With about twelve
  backtest points, part of each choice is luck. Choosing helps on yearly items (14.1% against
  15.3%) and costs on trends (14.5% against 12.9%).
- **TSB did not win on the items that die out either.** On `fading` items it had 97.4% error,
  worse than smoothing (77.7%) and damped trend (74.2%). Its chance of a sale falls by 5% a
  day without a sale, but the generated items still sell now and then while they fade, and
  each sale lifts the chance again. Choosing per item did worst here (89.3%): the backtest
  looks at the past, when these items were still healthy.
- **Discounts are most of the cost difference.** The totals subtract what price breaks saved.
  `days_of_cover` and `weekly_review` do not size orders by EOQ and get no discount. Without
  the discount column the policies that use EOQ cost 60,982 (`cost_balance`) to 63,199
  (`forecast_error`), against 73,685 for `days_of_cover`.
- **`cost_balance` is cheapest, partly by construction.** In section 4 the simulator charges a
  lost unit its margin, which is also what this policy assumes. Section 5 charges three times
  the margin: believing the margin, `cost_balance` costs 33,287; told the truth it raises its
  service to 96.2% and costs 24,254. Getting the cost of a lost sale right is worth more than
  the choice between the other policies.
- **A slower supplier breaks every policy.** In section 6 deliveries take 1.5 times as long as
  the planner learned, and cycle service falls to 58% to 77%. `weekly_review` holds up best,
  because its target already covers an extra week. The planner does not learn from late
  deliveries in the replay, which a real one would after a few orders.
- **`fill_rate` is not a bug.** 95% means a different thing there: 95% of units sold from the
  shelf. It reaches 96.2% with less stock, but with these margins the lost sales cost more
  than the stock saved.
- **`weekly_review` is expensive here** because it orders nearly every week and each order
  has a fixed cost. It holds the least stock.
