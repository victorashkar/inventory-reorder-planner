# Worked example

One invented item, small enough to check with a calculator. The test
`tests/test_worked_example.py` computes the same numbers with the code of this
project, so this page cannot silently become wrong.

**The item.** Costs 8.00, sells for 12.00, one order costs 20.00, packs of 12,
holding stock costs 25% of its value a year. It sells 10 units every day, except
that the forecast for a whole protection period has typically been wrong by 24
units. The supplier delivered five times, in 7, 8, 9, 10 and 11 days.

## 1. Lead time

Mean = (7 + 8 + 9 + 10 + 11) / 5 = **9 days**.
Distances from the mean: -2, -1, 0, 1, 2. Squares add up to 10; divided by
(5 - 1) that is 2.5. Standard deviation = square root of 2.5 = **1.58 days**.

## 2. Protection period

Stock is checked daily, so an order must last 9 + 1 = **10 days**. Expected demand
in that time is 10 x 10 = **100 units**.

## 3. Risk

- Demand risk: **24** units (the forecast error above).
- Delivery risk: 10 a day x 1.58 days = **15.81** units.
- Together: square root of (24^2 + 15.81^2) = square root of (576 + 250)
  = **28.74** units. Variances add up; 24 + 15.81 = 39.81 would be too much, because
  high demand and a late delivery rarely come together.

## 4. Safety stock, three ways

**Cycle service 95%** (no stockout in 95% of order cycles). The normal table gives
z = 1.645. Safety stock = 1.645 x 28.74 = **47.3**.

**Fill rate 95%** (95% of units sold from the shelf). The order is 276 units (step 5),
so a shortage of 5% x 276 = 13.8 units per cycle is allowed. With no safety
stock at all the average shortage is 0.3989 x 28.74 = 11.5, already less. Safety
stock = **0**.

**From costs.** Holding one unit for a year costs 8 x 0.25 = 2. One order of 276 at a
time: 276 x 2 = 552. Margin at risk: 4 x 3,650 = 14,600. Service level =
1 - 552 / (552 + 14,600) = **96.4%**, z = 1.794, safety stock = **51.6**.

The same item needs 47, 0 or 52 units of safety stock, depending on what is
promised. "95%" without saying which kind is not a target.

## 5. Order size

EOQ = square root of (2 x 3,650 x 20 / 2) = square root of 73,000 = **270.2**.
In packs of 12 that is 22.5 packs, so 23 packs = **276 units**. Check of the balance at
270.2: ordering costs 3,650 / 270.2 x 20 = 270 a year, holding costs
270.2 / 2 x 2 = 270 a year.

## 6. Reorder point, and what to do today

Reorder point at 95% cycle service = 100 + 47.3 = **147.3**.

| On hand | On order | Position | What to do |
|---|---|---|---|
| 160 | 0 | 160 | wait: 160 is above 147.3 |
| 90 | 100 | 190 | wait: the open order counts |
| 120 | 0 | 120 | order 276 |
| 80 | 0 | 80 | order 276, late: 9 days need 90 units, the shelf is empty first |

## 7. A quantity discount

The supplier now offers 7.80 instead of 8.00 for every unit of an order of 500 or more.
Is the bigger order worth it? Compare the yearly cost of buying, ordering and holding:

| Order | Price | Buying | Ordering | Holding | Year |
|---|---|---|---|---|---|
| 276 (the EOQ above) | 8.00 | 3,650 x 8 = 29,200 | 3,650 / 276 x 20 = 264.49 | 276 / 2 x 2 = 276.00 | **29,740.49** |
| 504 (500 in packs of 12) | 7.80 | 3,650 x 7.8 = 28,470 | 3,650 / 504 x 20 = 144.84 | 504 / 2 x 1.95 = 491.40 | **29,106.24** |

The EOQ at 7.80 is square root of (2 x 3,650 x 20 / 1.95) = 273.6, below 500, so the
cheapest order at that price is the smallest one that gets it. Holding more stock costs
215.40 a year more, ordering less often saves 119.65, and the lower price saves 730.
The order becomes **504 units**; the reorder point does not change, because it depends
on demand during the delivery time, not on the order size.
