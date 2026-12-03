# Data

The program can run on two data sets. Neither is the data of a business that uses it.

| | Synthetic sample | Real sales sample |
|---|---|---|
| Made by | `stockplan/synthetic.py` | `scripts/fetch_online_retail.py` from UCI Online Retail II |
| Items | 40 made-up SKUs, six demand patterns | 20 real products of one online shop |
| Days | 731 from 2024-01-01 | 739, 2009-12-01 to 2011-12-09 |
| Sales | made up | **real** |
| Selling price | made up | **real** (median price paid) |
| Stockout days | made up, and the true demand is known | not recorded: every day counts as in stock |
| Supplier, unit cost, order cost, packs | made up | **assumed**, see below |
| Delivery times | made up | **assumed**, see below |
| Stock on hand, open orders, price breaks | made up | none |

## The real sales sample

**Source:** Online Retail II, UCI Machine Learning Repository, creator Daqing Chen.
<https://archive.ics.uci.edu/dataset/502/online+retail+ii>, DOI 10.24432/C5CG6D.
Downloaded file: <https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip>
(45,622,418 bytes, SHA-256 `572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb`).

**Licence:** Creative Commons Attribution 4.0 International (CC BY 4.0), as stated on the
UCI page. The extract in this repository is a changed subset of it: cleaned as described below
and limited to 20 products.

**Retrieved:** 2026-12-03.

**What it is:** every invoice line of a UK online shop that sells giftware, many of its
customers wholesalers, from 2009-12-01 to 2011-12-09: invoice, product code, description,
quantity, date and time, unit price in pounds sterling, customer number and country. Two
sheets, 1,067,371 lines.

### Get it again

```
python scripts/fetch_online_retail.py            # 20 products into data/online_retail
python scripts/fetch_online_retail.py --skus 50  # more products
python -m stockplan load data/online_retail
```

The script downloads the zip once into `data/raw/` (not committed), refuses a file whose
SHA-256 differs from the one above unless `--any-version` is given, and reads the workbook with
the standard library (about 20 seconds). `--sample` rewrites the packaged extract in
`stockplan/sample_data/online_retail/`, which is what `python -m stockplan retail`, the
"Load the real sales sample" button and the tests use, so nothing needs the network.

### How invoice lines become daily demand

Counts from the run on 2026-12-03:

| Lines | Count | Why |
|---|---:|---|
| in the workbook | 1,067,371 | |
| kept as demand | 1,030,567 | for 4,699 products |
| not a product | 6,093 | postage, bank charges, fees, manual corrections: the code is not five digits and up to two letters |
| no price or no units | 2,690 | price 0: samples, damages, stock corrections |
| cancelled order and its cancellation | 12,620 | a cancellation line (invoice starting with C) removes the earliest earlier sale with the same customer, product and quantity; both lines go |
| return or unmatched cancellation | 15,401 | a cancellation that matches no sale is a return. It does not lower demand: the customer wanted the goods when they bought them |

The pairing matters. On 2011-01-18 one customer ordered 74,215 units of product 23166 and
cancelled 16 minutes later; the biggest real day of that product is 289 units. On 2011-12-09
another ordered 80,995 units of 23843 and cancelled 12 minutes later; that product has no
other sale at all.

Units are then added up per product and calendar day. A day without a sale is a day of zero
demand, as in the synthetic data.

### Which 20 products

The 20 with the highest revenue (units x median price) among the products that sold in the
first 30 days and the last 30 days of the file, so that each has close to two full years of
history. Product codes are kept as SKUs; `products.csv` has their descriptions.

The choice favours big sellers, yet the `classes` command finds all 20 erratic or lumpy, none
smooth. Most invoice lines of these products are small (median 6 units), but 3.9% are 100 units
or more, so one wholesaler's order can be a week of normal sales. The prices are in pounds
sterling.

### What is assumed

The data set records only sales. For the planner to run, the extract adds:

| Field | Value | Reason |
|---|---|---|
| supplier | `ASSUMED`, one for all | suppliers are not in the data |
| unit_cost | 60% of the median selling price | gives a 40% gross margin; purchase prices are not in the data |
| order_cost | 25.00 | the middle of the synthetic values |
| pack_size, min_order | 1 | not in the data |
| deliveries | 60 drawn with the synthetic `COAST` supplier, about 9 days on average, spread 2 days | no purchase orders in the data |
| in_stock | 1 on every day | the shop did not record stockouts |

So reorder levels and order sizes on this sample answer "what if this shop bought from a
supplier like that", not what the shop did. Safety stock and the forecasts depend on the real
sales; holding cost, lost sale cost and lead times depend on the assumptions.

### What the program finds on it

`python -m stockplan results` measures the forecasts and policies on the extract; the README
Results section reports and explains its output, with forecast errors. The replay part,
also given by `python -m stockplan simulate` on the extract (last 240 days, three delivery
draws, the saved default targets of 98%, 95% and 90% for A, B and C items):

| Policy | Fill % | Cycle service % | Stockout days | Total cost |
|---|---:|---:|---:|---:|
| days_of_cover | 86.3 | 55.3 | 283.0 | 35,715.5 |
| demand_spread | 92.2 | 73.3 | 142.7 | 24,377.4 |
| forecast_error | 92.5 | 74.9 | 124.7 | 22,264.3 |
| fill_rate | 88.2 | 60.2 | 207.0 | 29,410.0 |
| cost_balance | 93.0 | 74.4 | 122.3 | 21,231.0 |
| resampled | 99.2 | 93.5 | 29.0 | 14,083.1 |
| weekly_review | 88.4 | 88.8 | 134.7 | 33,821.7 |

On these 20 products the policies that assume a bell-shaped forecast error fell far short of
their targets, and `resampled`, which draws from past demand as it was, came closest. The
replay window, 2011-04-14 to 2011-12-09, ends with the shop's autumn and Christmas season.
Two cautions: the replay treats recorded sales as the whole demand
(stockouts are unknown), and the costs rest on the assumed unit cost and lead times.

## The synthetic sample

Made by `python -m stockplan generate` or the "Load the synthetic sample" button. Everything
in it is made up by `stockplan/synthetic.py` with a fixed seed; see the top of that file for
the six demand patterns. It has what the real sample lacks: true demand on stockout days
(`true_demand.csv`), several suppliers, stock, open orders and price breaks. `benchmark.py` and
[RESULTS.md](RESULTS.md) use only synthetic data.
