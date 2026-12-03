# inventory-reorder-planner

A Python program for inventory planning, with web pages and a command line. From CSV files of
sales, deliveries and stock it

1. forecasts demand for each item (SKU),
2. computes safety stock, the reorder point and the order size, and shows each step,
3. lists what to order today, and
4. replays recent months day by day to see how often each reorder policy would have run
   out of stock, and what it would have cost.

Two samples come with it, and neither is the data of a business that uses it:

- **Synthetic.** `stockplan/synthetic.py` makes up the items, suppliers, sales, deliveries and
  stock. No real company, product or customer is involved, and the costs are in made-up money.
- **Real sales.** 20 products of a UK online gift shop, 2009-12-01 to 2011-12-09, from the UCI
  Online Retail II data set (CC BY 4.0). The daily sales and selling prices are real. The
  supplier, unit costs, order cost and delivery times are assumed, and stockouts were not
  recorded. Source, licence, cleaning and assumptions: [docs/DATA.md](docs/DATA.md).

## Start it

Needs Python 3.9 or newer.

```
pip install -r requirements.txt
python -m stockplan web
```

Open http://127.0.0.1:8000 and choose "Load the synthetic sample" or "Load the real sales
sample". (If port 8000 is taken, add `--port 8001`.)

| Page | What it is for |
|---|---|
| Plan | every item: class, demand pattern, forecast, safety stock, reorder level, order size; sort, filter, CSV |
| an item | chart of sales and forecast, each step of its calculation, all forecasts compared |
| Orders | what to order today, most urgent first, open orders to chase, fit to a budget, CSV download |
| Slow stock | dead, slow and spoiling stock, and the money above what the policy would hold |
| Replay | one item under every policy over past months: stockouts, stock, costs, chart; all items at once, with progress |
| Service cost | what each percent of service costs in stock and saves in lost sales |
| Data | load your own CSV files; a wrong row is named and nothing is replaced |
| Settings | policy, service target per class, holding cost, cost of a lost sale; compare with the saved settings before saving |

## Command line

The same planning code without Flask, standard library only:

```
python -m stockplan generate          # write synthetic CSV files to data/
python -m stockplan retail data_retail  # or the real sales extract (then: load data_retail)
python -m stockplan load              # check them and load them into stock.db
python -m stockplan classes           # ABC, XYZ and demand pattern of each item
python -m stockplan plan              # safety stock, reorder level, order size (--csv FILE)
python -m stockplan orders            # what to order today (--csv FILE, --budget MONEY)
python -m stockplan slow              # dead, slow and spoiling stock
python -m stockplan explain SKU001    # each step of one item's calculation
python -m stockplan forecasts SKU001  # every forecast method on one item
python -m stockplan simulate          # compare policies on the last 240 days
python -m stockplan tradeoff          # what each service level costs
python -m unittest                    # run the tests
python benchmark.py                   # reproduce docs/RESULTS.md
python scripts/fetch_online_retail.py # download the real data again (45 MB), see docs/DATA.md
```

## Your own data

| File | Columns |
|---|---|
| `items.csv` | sku, supplier, unit_cost, unit_price, order_cost, pack_size, min_order, shelf_life (days; optional, empty if the item does not spoil) |
| `sales.csv` | date, sku, units, in_stock (0 if the item ran out that day) |
| `deliveries.csv` | supplier, ordered, received |
| `stock.csv` | sku, on_hand, on_order (optional; needed for orders) |
| `open_orders.csv` | sku, quantity, due (optional; must add up to on_order) |
| `suppliers.csv` | supplier, delivery_cost (optional; cost of one delivery, shared by the items on it) |
| `price_breaks.csv` | sku, min_quantity, unit_cost (optional; every unit of an order of at least min_quantity costs unit_cost) |

Dates are written 2024-01-31. Files are UTF-8, including those saved by Excel as "CSV UTF-8".

## Policies, and when each is right

| Policy | Reorder point | Order | Right when |
|---|---|---|---|
| `days_of_cover` | lead time + 7 days of average sales | 30 days of sales | a rule of thumb to compare with |
| `demand_spread` | average + z x spread of daily demand | EOQ | steady demand |
| `forecast_error` | best forecast + z x its measured error | EOQ | the default |
| `fill_rate` | best forecast + safety stock for a fill rate | EOQ | the target is a share of units |
| `cost_balance` | best forecast + safety stock from holding cost and the cost of a lost sale | EOQ | that cost is known |
| `resampled` | quantile of resampled past demand | EOQ | lumpy demand |
| `weekly_review` | none, checked weekly | up to a target | the supplier takes orders on fixed days |

## Read more

- [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md): every part in plain words.
- [docs/WORKED_EXAMPLE.md](docs/WORKED_EXAMPLE.md): one item by hand, checked by a test.
- [docs/RESULTS.md](docs/RESULTS.md): measured forecast errors, service and costs.
- [docs/DATA.md](docs/DATA.md): both samples, the real source and its licence, what is assumed.
- [docs/ROADMAP.md](docs/ROADMAP.md): what is still missing.

From the results: at a 95% target over 120 synthetic item histories, re-planned from sales,
`forecast_error` reached 91.5% cycle service, `resampled` 95.4% and `days_of_cover` 85.6%.
`cost_balance` had the lowest cost, but the simulator charges lost sales the way this policy
assumes. Choosing a forecast per item, or averaging three, was not better than simple smoothing
for all (17.5% and 17.3% against 17.3% error). When deliveries became 50% slower, every policy
fell below 78% cycle service.

On the real sales sample (20 products, last 240 days replayed, assumed supplier) the policies
that assume a bell-shaped forecast error did worse: `forecast_error` reached 74.9% cycle
service, `resampled` 93.5% and `days_of_cover` 55.3% (docs/DATA.md).

## How the code is arranged

```mermaid
flowchart LR
    R[online_retail.py<br>real sales extract] --> F
    F[CSV files] --> D[(database.py)]
    D --> C[cleaning.py<br>demand on stockout days]
    D --> K[classify.py]
    C --> P[portfolio.py<br>one situation per item]
    K --> P
    S[settings.py] --> P
    P --> L[planner.py<br>seven policies]
    A[forecast.py, accuracy.py] --> L
    Y[safety_stock.py, policy.py, discounts.py] --> L
    L --> O[orders.py, joint.py, budget.py]
    L --> G[slow_stock.py]
    L --> X[explain.py]
    L --> T[tradeoff.py, compare.py, plan_table.py]
    L --> E[evaluate.py, simulate.py]
    O --> W[web/ and cli.py]
    G --> W
    X --> W
    T --> W
    E --> W
```

## What it cannot do

- The benchmark uses synthetic data, generated by the same person who chose the methods. The
  real sales sample is one shop and 20 big sellers; it has no record of stockouts, suppliers,
  costs or delivery times, so those are assumed and the replay takes recorded sales as all of
  the demand.
- One warehouse, items planned one by one. Joint orders are only found on the day: an item
  is added to a supplier's order when it is nearly due, but the reorder levels do not plan for
  it and the replay does not count the delivery cost. No storage limits or substitute products.
- Shelf life only limits the order size. The replay does not age stock, so nothing spoils there,
  and stock older than its shelf life is not found.
- An open order is assumed to come complete on its due date; units on order without an
  `open_orders.csv` row are assumed to come today.
- Only `last_year` knows about the time of year, and it has one past year to learn from. Promotions
  and holidays are unknown to every method.
- In the replay, plans are remade from sales, as a real planner would see them. But on the
  Replay page the history before the replay was cleaned with all days known, so a stockout day
  shortly before the replay may be filled in with days that came after it.
- Delivery times in the replay are drawn from the supplier's record. The benchmark tests a
  supplier that becomes slower, but the planner does not notice it and learn. A delivery is
  never partial.
- The web pages are for one person on their own computer: no login, one data set at a time,
  Flask's development server.
