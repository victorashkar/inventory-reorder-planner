# inventory-reorder-planner

[![CI](https://github.com/victorashkar/inventory-reorder-planner/actions/workflows/ci.yml/badge.svg)](https://github.com/victorashkar/inventory-reorder-planner/actions/workflows/ci.yml)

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

## Problem

A shop has to decide, for every product, when to reorder and how much. Order too late and
customers leave without buying; order too early or too much and cash sits on the shelf. Many
small shops decide with a rule of thumb such as "keep a month of sales", which ignores how much
demand swings and how late the supplier can be. Spreadsheet tools that do better usually hide
the arithmetic, so the buyer cannot check why a number came out.

This program answers three questions from the sales history a shop already has:

- **When to reorder:** the stock level (reorder point) at which an order must go out so that the
  shelf is unlikely to run empty before the delivery arrives.
- **How much:** the order size that balances the cost of ordering against the cost of holding.
- **Is the rule any good:** a replay of past months, so the rule is tested on days it did not
  see before it is trusted.

On the 20 real products below, the "days of cover" rule of thumb kept the shelf stocked through
55.3% of order cycles; reading safety stock off past demand reached 93.5% at a lower total cost
(see Results).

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

## Screenshots

Taken with headless Chrome from the running app, after "Load the real sales sample"
(`python scripts/screenshots.py`).

The plan for all 20 real products: class, demand pattern, the forecast method each one won with,
safety stock, reorder level and order size.

![Reorder plan page](docs/screenshots/plan.png)

One product, the White Hanging Heart T-Light Holder: sales with the forecast, every step from
demand to order size, and the nine forecast methods compared on its own history.

![Item page](docs/screenshots/item.png)

The same product replayed over its last 240 days under each of the seven policies.

![Replay page](docs/screenshots/replay.png)

What each level of service would cost in safety stock and save in lost sales, over all items.

![Service cost page](docs/screenshots/service_cost.png)

The Orders page needs today's stock, which the real sample does not have; load the synthetic
sample to see it.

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
python -m stockplan results           # measured results on the real sales (README)
python -m stockplan --version         # the installed version (1.0.0, see CHANGELOG.md)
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
- [docs/RESULTS.md](docs/RESULTS.md): the synthetic benchmark in full.
- [docs/DATA.md](docs/DATA.md): both samples, the real source and its licence, what is assumed.
- [docs/ROADMAP.md](docs/ROADMAP.md): what is still missing.

## Results

### On the real sales

Measured with

```
python -m stockplan results     # about 30 seconds; prints the tables below
```

on the 20 real products. The last 240 days, 2011-04-14 to 2011-12-09, are hidden from the
planner. It forecasts the units of each 10-day window in them (the assumed 9-day delivery plus
one day to the next check), knowing only the days before the window: 24 windows per product,
480 in all. Then every policy is replayed over the same days with three random delivery-time
draws, the first 60 days not counted, at the default targets (98% cycle service for A items,
95% for B, 90% for C). `tests/test_results.py` checks the error arithmetic on a case worked by
hand and pins the forecast numbers below.

| Forecast | WAPE | Bias |
|---|---:|---:|
| last_week (repeat the last 7 days) | 59.9% | -2.9% |
| smoothing | 48.4% | -10.7% |
| weekday_smoothing (lowest error) | 46.0% | -22.1% |
| combined | 47.2% | -13.7% |
| last_year | 58.5% | +7.8% |
| chosen per product by backtest | 50.2% | -9.0% |

WAPE is the sum of the absolute misses divided by the units sold; bias is the signed sum of the
misses divided by the units sold, negative when forecasts were too low. All ten methods are in
the command's output.

| Policy | Fill rate | Cycle service | Product-days out of stock (of 3,600) | Holding cost | Lost sales | Total cost |
|---|---:|---:|---:|---:|---:|---:|
| days_of_cover | 86.3% | 55.3% | 283.0 | 3,959 | 28,415 | 35,715 |
| forecast_error (default) | 92.5% | 74.9% | 124.7 | 5,397 | 14,017 | 22,264 |
| cost_balance | 93.0% | 74.4% | 122.3 | 5,303 | 12,994 | 21,231 |
| resampled | 99.2% | 93.5% | 29.0 | 8,488 | 2,595 | 14,083 |
| weekly_review | 88.4% | 88.8% | 134.7 | 4,456 | 19,782 | 33,822 |

Costs are in pounds for 180 days per delivery draw, on the assumed unit costs; `demand_spread`
and `fill_rate` are in the command's output and fall between `days_of_cover` and
`forecast_error`.

What the numbers say:

- **A 10-day forecast of these products misses by about half.** The best method was off by
  46.0% of the units sold, against 59.9% for repeating last week: about a quarter less error,
  but not small. 14 of the 20 products have lumpy demand and 6 erratic; none is smooth.
- **Choosing a method per product did not help.** The backtest choice reached 50.2%, worse
  than smoothing for every product (48.4%). The same happened on the synthetic data.
- **Every forecast but one was too low, because of the Christmas season.** The last 60 hidden
  days sold 86,668 units, 1.8 times the first 60 (48,790). Methods that follow recent sales
  lag behind such a rise. `last_year` was too high (+7.8%) because the same days of 2010 sold
  more: 264,006 units against 236,780 (-10.3%).
- **No policy reached the targets.** The default `forecast_error` gave 74.9% cycle service and
  ran out on 124.7 product-days; it builds safety stock as if forecast errors were bell-shaped,
  and here they are not. `resampled`, which reads the level off past demand as it was, came
  closest: 93.5%, with 57% more holding cost than `forecast_error` (8,488 against 5,397) but
  lost sales of 2,595 instead of 14,017, so the lowest total cost.
- **The days-of-cover rule of thumb was worst:** 55.3% cycle service and the highest cost.

What this data cannot show:

- **Real lost sales.** The shop did not record stockouts, so the replay takes recorded sales as
  all of the demand. If the shop ran out in 2011, true demand was higher than these numbers.
- **Real costs and real service for this shop.** Supplier, purchase prices, order cost and
  delivery times are assumed (docs/DATA.md). The ranking of the policies is measured; the
  pound amounts and the exact service levels hold only for a supplier like the assumed one.
- **Whether it holds in other years or shops.** There is one replay window, spring to
  Christmas 2011, in one shop, so a difference of a few points between two policies could be
  chance. There is not enough history to repeat it on another year.
- **Slow sellers.** The 20 products are the biggest sellers with two full years of history.
- **Why demand fell 10.3% on the year.** Prices, product range and customers are not compared.

### On synthetic data

`python benchmark.py` measures the same things on 120 made-up item histories where the true
demand on stockout days is known ([docs/RESULTS.md](docs/RESULTS.md)). At a 95% target,
`forecast_error` reached 91.5% cycle service, `resampled` 95.4% and `days_of_cover` 85.6%.
`cost_balance` had the lowest cost, but the simulator charges lost sales the way this policy
assumes. Choosing a forecast per item, or averaging three, was not better than simple smoothing
for all (17.5% and 17.3% against 17.3% error). When deliveries became 50% slower, every policy
fell below 78% cycle service.

## Architecture

One Python package, `stockplan`. The planning code uses only the standard library and SQLite;
Flask is needed only for the web pages. The web pages and the command line call the same
functions, so a number on a page is the number the command prints.

How a request moves through the running app:

```mermaid
flowchart LR
    U[Browser] -->|HTTP, same computer| W[Flask app<br>web/app.py, web/pages.py]
    CLI[Command line<br>cli.py] --> PL
    W --> ST[web/store.py<br>load samples and uploads]
    ST --> DB[(SQLite file<br>stock.db)]
    W --> PL[Planning code<br>portfolio, planner, orders, evaluate]
    PL --> DB
    W --> J[web/jobs.py<br>background thread<br>for replaying all items]
    J --> PL
    W --> CH[web/charts.py<br>SVG charts drawn on the server]
    CH --> U
```

How the planning code is arranged, from CSV files to the pages:

```mermaid
flowchart LR
    R[online_retail.py<br>real sales extract] --> F
    F[CSV files] --> LD[loading.py<br>checks each row] --> D[(database.py)]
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

## What I learned

- **The order of events in a day decides the safety stock.** If stock is sold, then received,
  then reviewed, an order must cover the lead time plus the days to the next review, not the
  lead time alone. Getting this wrong by one day looks fine on paper and runs out in the
  replay. `tests/test_simulate.py` checks that exactly (L + R) days of demand is enough and
  one unit less is not.
- **Recorded sales are not demand.** A day that sold 3 units and then ran out says demand was
  at least 3, not 3, and a product launched in June has no sales in January because it did
  not exist. `cleaning.py` and `database.py` treat both, and the tests name each case.
- **The bell curve was the wrong shape for these products.** On the real sales, safety stock
  from forecast error and a normal distribution (`forecast_error`) reached 74.9% cycle
  service against targets of 90% to 98%. Reading the level off past demand as it was
  (`resampled`) reached 93.5% and had the lowest total cost, 14,083 against 22,264.
- **Choosing a forecast per item by backtest did not pay.** It was worse than smoothing for all
  on the real sales (50.2% against 48.4% error) and no better on the synthetic data (17.5%
  against 17.3%). With a dozen backtest points, part of each choice is luck.
- **A forecast method needs data shaped like its case.** TSB is made for items that die out,
  yet on the generated fading items it had 97.4% error against 74.2% for damped trend,
  because those items still sold now and then and each sale lifted its estimate again.
- **The cost of a lost sale matters more than the policy.** On the synthetic data, telling
  `cost_balance` that a lost sale costs three times the margin, instead of letting it assume
  the margin, cut its total cost from 33,287 to 24,254 and raised its cycle service to 96.2%.
- **The supplier's record is a planning input that can go stale.** With deliveries 50% slower
  than the planner learned, every policy fell below 78% cycle service.

## Next steps

These come from the results above; the full list is in [docs/ROADMAP.md](docs/ROADMAP.md).

1. **Learn delivery times during the replay.** Update each supplier's lead time and spread as
   orders arrive, then rerun section 6 of `benchmark.py` to see how much of the drop below 78%
   comes back.
2. **Make `resampled` the default for lumpy and erratic items,** if it also wins on more
   products. All 20 real products are lumpy or erratic, and there it beat `forecast_error`.
3. **Run `stockplan results` on more of Online Retail II,** not only the 20 biggest sellers,
   and on a second hidden window, so that a gap of a few points can be told apart from chance.
4. **Choose the forecast on recent backtest points only.** On dying items, choosing on the
   whole history picked methods that were right while the item was healthy.
5. **Put the purchasing rules into the replay:** the delivery cost of joint orders, the budget,
   and stock that ages past its shelf life are only checked on the day today.
6. **Find a data set with recorded stockouts and real deliveries,** so that lost sales and
   lead times are measured instead of assumed.
