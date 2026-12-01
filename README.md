# inventory-reorder-planner

A Python command line tool for inventory planning. From a sales CSV it

1. forecasts demand for each SKU,
2. computes safety stock, the reorder point and the order size, and
3. replays recent months day by day to see how often each reorder policy would
   have run out of stock, and what it would have cost.

It uses only the Python standard library; the data is held in SQLite.

**All data is synthetic.** `stockplan/synthetic.py` makes up the SKUs, suppliers,
sales and deliveries. No real company, product or customer is involved, and the
costs below are in made-up money.

## How to run it

Needs Python 3.9 or newer. There is nothing to install.

```
python -m stockplan generate          # write synthetic CSV files to data/
python -m stockplan load              # check them and load them into stock.db
python -m stockplan classes           # ABC/XYZ class of each SKU
python -m stockplan plan              # safety stock, reorder point, order size
python -m stockplan simulate          # compare policies on the last 240 days
python -m unittest                    # run the tests
python benchmark.py                   # reproduce the results below
```

`plan` starts like this:

```
sku     forecast           service  per day  lead days  safety stock  reorder at  order
------  -----------------  -------  -------  ---------  ------------  ----------  -----
SKU001  smoothing          98%          3.9       13.9          29.3        87.6  131
SKU002  damped_trend       98%          4.8       13.9          39.4       111.2  264
SKU003  intermittent       98%          9.0       13.9          96.7       231.2  132
SKU004  weekday_smoothing  98%          5.2        8.8          31.3        83.1  123
```

To use other data, put three CSV files in a folder and run `load <folder>`:

| File | Columns |
|---|---|
| `items.csv` | sku, supplier, unit_cost, unit_price, order_cost, pack_size, min_order |
| `sales.csv` | date, sku, units, in_stock (0 if the item was out of stock that day) |
| `deliveries.csv` | supplier, ordered, received |

A bad row (unknown SKU, duplicate day, negative units, wrong date) stops the load;
the message names the file and line, and nothing from that file is kept.

## Architecture

```mermaid
flowchart LR
    G[synthetic.py<br>makes CSV files] --> D[(database.py<br>SQLite)]
    D -->|daily sales| C[cleaning.py<br>fill stockout days]
    D -->|delivery times| P
    D -->|revenue| A[classify.py<br>ABC / XYZ]
    C --> B[accuracy.py<br>backtest, choose method]
    F[forecast.py<br>six methods] --> B
    B --> P[planner.py<br>six policies]
    S[safety_stock.py] --> P
    O[policy.py<br>EOQ, reorder rules] --> P
    A -->|service target| P
    P --> E[evaluate.py<br>re-plan every 28 days]
    E --> M[simulate.py<br>day-by-day stock]
```

How a plan is made:

1. **Daily demand.** SQL puts sales on a calendar without gaps. A day marked
   out of stock shows zero sales, but that is not zero demand, so it is replaced by
   the average of nearby days (same weekday if there are enough).
2. **Forecast.** Six methods (moving average, last week repeated, exponential
   smoothing, smoothing with weekday pattern, damped trend, Croston/SBA for rare
   demand) are backtested. The test looks at the *total* over the protection period
   (lead time + review period), because that total is what stock has to cover.
   The method with the smallest RMSE is used for that SKU.
3. **Safety stock.** `spread = sqrt(forecast RMSE² + (daily demand × lead time std)²)`
   and `safety stock = z × spread` for a cycle service target. For a fill rate
   target the normal loss function is solved instead.
4. **Reorder point** = forecast over the protection period + safety stock.
5. **Order size** = EOQ, limited to 90 days of demand, rounded up to whole packs.
6. **Simulation.** Each day: sell, receive, review. Unmet demand is lost. Plans are
   remade every 28 days from demand seen so far. Delivery times are random draws from
   the supplier's records, the same draws for every policy.

The six policies:

| Policy | Reorder point | Order |
|---|---|---|
| `days_of_cover` | lead time + 7 days of average sales (rule of thumb) | 30 days of sales |
| `demand_spread` | moving average + z × spread of daily demand | EOQ |
| `forecast_error` | best forecast + z × its measured error | EOQ |
| `fill_rate` | best forecast + safety stock for a fill rate | EOQ |
| `resampled` | 95% quantile of resampled lead time demand | EOQ |
| `weekly_review` | none; checked weekly | up to a target level |

## Benchmark results

Measured with `python benchmark.py` on Python 3.9 on macOS. Sections 1 to 4 use fixed
seeds and give the same result on each run; section 5 depends on the machine.

### 1. Service promised vs. achieved (200,000 simulated days each)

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

### 2. Forecast error on unseen 14-day totals (120 SKU histories)

| Method | WAPE | Bias |
|---|---|---|
| moving_average | 18.6% | -0.8% |
| last_week | 26.0% | -0.7% |
| smoothing | 17.1% | -1.0% |
| weekday_smoothing | 17.2% | -1.6% |
| damped_trend | 17.5% | -0.7% |
| intermittent | 18.8% | -5.1% |
| chosen per SKU | 17.4% | -1.5% |

### 3. Demand on out-of-stock days

|  | Units | Share of true demand |
|---|---|---|
| True demand | 6,525 | 100.0% |
| Raw sales | 0 | 0.0% |
| After filling in | 6,599 | 101.1% |

1,331 out-of-stock SKU-days.

### 4. Policies at a 95% target (180 counted days, 120 SKU histories, 5 delivery draws)

| Policy | Fill rate | Cycle service | Days with a stockout | Holding cost | Ordering cost | Lost margin | Total cost |
|---|---|---|---|---|---|---|---|
| days_of_cover | 98.3% | 85.6% | 1.26% | 38,053 | 19,185 | 29,872 | 87,109 |
| demand_spread | 99.0% | 91.7% | 0.70% | 30,902 | 18,798 | 21,471 | 71,171 |
| forecast_error | 99.2% | 92.1% | 0.60% | 30,775 | 19,005 | 16,445 | 66,225 |
| fill_rate | 95.8% | 64.5% | 3.16% | 23,556 | 18,133 | 85,403 | 127,093 |
| resampled | 99.2% | 94.2% | 0.40% | 32,312 | 19,039 | 16,640 | 67,991 |
| weekly_review | 98.1% | 94.2% | 1.49% | 19,074 | 77,717 | 34,980 | 131,771 |

### 5. Speed on this machine (one process)

| Measure | Result |
|---|---|
| Plan one SKU (six forecasts, 12-fold backtest) | 6.8 ms |
| Simulation | 2,144,563 SKU-days per second |

864,000 SKU-days simulated in section 4. Whole run: 36 s.

### What the results say

- **The formulas work when their assumptions hold.** In section 1 demand is stable
  and every result is within 2 percentage points of the target. Checked daily they land
  slightly high, because a whole review day is added to the protection period.
- **On changing demand they fall short.** In section 4 the `forecast_error` policy
  reaches 92.1% cycle service against a 95% target. Demand drifts, peaks and is not
  bell-shaped, and the winning backtest error is a little too optimistic.
- **Choosing the forecast per SKU did not beat the best single method.** It scored
  17.4% WAPE; plain exponential smoothing for everything scored 17.1%. With about
  twelve backtest points, part of the choice is luck.
- **`fill_rate` is not a bug.** 95% means a different thing there: 95% of units are
  sold from the shelf. It reaches 95.8% and needs much less stock, but with these
  margins the lost sales cost more than the stock saved.
- **`weekly_review` is expensive here** because it orders nearly every week and
  each order has a fixed cost. It holds the least stock.

## Limitations

- The data is synthetic, and generated by the same person who chose the methods. The
  ranking of policies may be different on real sales.
- One warehouse, SKUs planned one by one: no joint orders, quantity discounts, storage
  limits, shelf life or substitute products.
- No yearly seasonality in the forecasts. With two years of data a yearly peak is
  only followed, not predicted.
- In the simulation, lost demand is known exactly when re-planning. A real planner
  would see only sales. In `simulate`, "demand" is sales with stockout days filled in.
- Delivery times are drawn from the same records the planner learned from, so a
  supplier that suddenly gets slower is not tested. A delivery is never partial.
- A stockout day in `sales.csv` is treated as out of stock for the whole day.
- Holding cost is 25% of stock value a year. All policies start with the same stock and
  the first 60 days are not counted.
