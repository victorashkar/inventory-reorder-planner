# How it works, in plain words

A shop must decide, for every product, when to reorder and how much. Too late and
customers leave without buying; too early and money sits on the shelf. This
program turns past sales into both numbers and shows its arithmetic.

## 1. Load the data (`loading.py`, `database.py`)

Three CSV files (items, sales, deliveries) and up to four optional ones (stock, open orders,
price breaks, supplier delivery costs) go into a small database. Every row is checked: no
negative units, no price below cost, no sale of an unknown item, no impossible date, open orders
that add up to what stock.csv says is on order. One wrong row stops the load and the message
names the file, the line and the reason. A day without a row counts as zero
sales, but only after the item's first row: before that it was not on sale yet.
`loading.py` reads and checks the files; `database.py` holds the tables and answers the
questions the planner asks, such as daily sales of one item or the delivery times of a supplier.

Where the sample data comes from (`synthetic.py`, `online_retail.py`): the synthetic sample is
made up. The real sales sample starts from every invoice line of a UK online gift shop. A
line is only demand if it is a product (not postage or a fee) with a price. An order that was
typed in and then cancelled was never demand, so each cancellation removes the earlier sale of
the same customer, product and quantity; a cancellation with no such sale is a return, which
does not undo the wish to buy. What is left is added up per product and day. The shop's sales
are real, but its suppliers, purchase prices and delivery times are not in the data, so they
are assumed: one supplier, cost 60% of the price, about nine days to deliver. Details in
[DATA.md](DATA.md).

## 2. From sales to demand (`cleaning.py`)

An empty shelf sells nothing, but people still wanted the product. For a day marked out of
stock the program uses the average of nearby days, the same weekday if it has at least four.
If some units were sold before the shelf was empty, the estimate is never below them.

## 3. Sort the items (`classify.py`)

- **ABC** by revenue: A items make the first 80%, B the next 15%, C the rest. More
  important items get a higher service target.
- **XYZ** by how much weekly sales vary around their average.
- **Pattern** by two numbers: days from one sale to the next (limit 1.32) and how much the
  size of a sale varies (limit 0.49). Often and similar is *smooth*, often and varying is
  *erratic*, rarely and similar is *intermittent*, rarely and varying is *lumpy*.

## 4. Forecast (`forecast.py`, `accuracy.py`)

Nine methods, each a few lines:

| Method | Idea | Right for |
|---|---|---|
| moving_average | average of the last 28 days | a baseline |
| last_week | repeat the last 7 days | a baseline with weekdays |
| smoothing | average in which recent days weigh more | most steady items |
| weekday_smoothing | the same, weekday pattern taken out and put back | strong weekdays |
| damped_trend | level plus trend, the trend fades out | growing or shrinking items |
| intermittent | size of a sale / days between sales | rare sales |
| fading_intermittent | size of a sale x chance of one, falls while nothing sells | rare sales that may stop |
| last_year | recent level, moved as demand moved a year ago | yearly peaks, needs over a year |
| combined | average of smoothing, weekday_smoothing and damped_trend | when no single method is clearly right |

Which one to use is tested on the past: stand on an old day, forecast with
only what was known, compare with what happened, repeat about twelve times. The smallest
typical error (RMSE) wins. The error is measured on the *total* of the days an order must last,
because that total is what the stock has to cover.

## 5. Safety stock (`safety_stock.py`)

An order must last the delivery time plus the time until the next check: the
protection period. Stock for the forecast alone would run out about half the time, so a
buffer is added for two risks: the forecast is wrong, and the delivery is late. They are
combined as square root of (a^2 + b^2), because both going wrong together is rare.

How big the buffer is depends on what is promised:

- **Cycle service**: no stockout in, say, 95% of order cycles. Buffer = 1.645 x risk.
- **Fill rate**: 95% of units come from the shelf. A weaker promise, needs less.
- **From costs**: keep one more unit as long as it saves more in lost sales than it costs to
  hold. Nobody has to invent a percentage, but someone must say what a lost sale costs: by
  default its margin, more if the customer buys less afterwards (a setting).
- **Resampling**: draw pieces of real history many times and read off the level that was enough
  in 95% of them. No bell curve needed.

## 6. Reorder point and order size (`policy.py`, `planner.py`, `discounts.py`)

Reorder point = forecast for the protection period + safety stock.

The order size is the EOQ: the size at which ordering costs and holding costs a year are equal.
It is at most 90 days of demand and is rounded up to whole packs. Two rules can change it:

- **Quantity discount.** If the supplier sells cheaper from a certain quantity on, the program
  also prices the smallest order that gets each lower price, adds up buying, ordering and
  holding for a year, and takes the cheapest.
- **Shelf life.** An item that spoils may not be ordered beyond what sells in time. The safety
  stock is sold first, so the limit is demand per day x shelf life - safety stock.

A *policy* is one combination of these choices. `explain.py` writes out every step for one
item. [WORKED_EXAMPLE.md](WORKED_EXAMPLE.md) does one by hand.

## 7. What to order today (`orders.py`, `joint.py`, `budget.py`)

Stock position = on hand + on order. At or below the reorder point: order. More than a year
of demand is reported as excess.

Then the shelf is followed day by day: it sells the forecast each day, and an open order
(`open_orders.csv`) is added on its due date, if the shelf has not run empty before. An order
placed today arrives after one delivery time. If the shelf is empty before that, the item is
*late*: order now and ask for speed. If enough is on order but it comes too late, or its due date
has passed, the item is *chase*: call the supplier about the open order. An order past its due
date is not counted on, because nobody knows when it will come.

A delivery from a supplier can have a cost of its own, shared by all items on it
(`suppliers.csv`). When a supplier gets an order today, an item of that supplier that would be
due within two weeks is *added* if holding its order for those extra days costs less than a
delivery of its own: order size x unit cost x holding rate x days early / 365.

When the money is not enough for every order, the most urgent are paid first. An order that does
not fit is cut to the whole packs that fit, but only if that still lifts the item above its
reorder level; a smaller order would cost a whole order line and the item would need ordering
again the next day. Otherwise it waits.

## 8. Stock that should not be there (`slow_stock.py`)

The opposite problem: money on the shelf that does not sell. *Dead* stock has not sold in 90
days. *Spoiling* stock is more than sells within its shelf life. *Slow* stock lasts more than
180 days. For every item the program also works out the most its reorder rule would ever hold
(reorder level + one order). Everything above that was bought before demand fell, or by
someone not following the rule, and its value is shown.

## 9. Does it work? (`simulate.py`, `evaluate.py`)

Hide the last months, plan with what was known before, and run the hidden days one by one: sell,
receive, check, order. Every four weeks the plan is made again from what was *sold* so far; on a
day the shelf ran empty, the lost demand is not known to the planner and is filled in as in
step 2. Count stockouts and costs. Every policy gets the same demand and the same random
delivery times, so the difference is the policy. `benchmark.py` does this for 120 synthetic
items and also asks two "what if" questions: a lost sale costs three times its margin, and
deliveries take half as long again as the planner learned.

`python -m stockplan results` does the same on the 20 real products, and also asks how far
off the forecasts were. It stands at the start of each 10-day stretch of the hidden months,
forecasts the units of those 10 days with only what was known by then, and compares with what
sold. Two numbers sum it up. WAPE adds up the misses, ignoring their sign, and divides by the
units sold: 46% means the forecasts were off by 46 units for every 100 sold. Bias adds the
misses with their sign: -9% means the forecasts were 9 units too low per 100 sold, so the shelf
was more likely to run empty than too full. On the real products almost every method was too
low because sales nearly doubled towards Christmas, and a forecast that follows recent sales
is always a little behind a rise.

## 10. What does service cost? (`tradeoff.py`, `compare.py`)

For each service level from 80% to 99%: money in safety stock, the yearly cost of holding it,
and the expected cost of lost sales. The first rises faster and faster, the second falls; the
lowest sum is the cheapest level.

Before new settings are saved, `compare.py` puts them next to the saved ones: money in safety
stock and in half an order (the average stock that is being sold), orders a year, and the
yearly holding and ordering cost, with the items that change most.

## 11. The web pages (`web/`)

`pages.py` has one function per page and calls the modules above; it has no formulas of its
own. `store.py` loads files into a separate database first and replaces the current data
only if everything is right. `charts.py` draws lines as SVG. The replay of all items takes
about half a minute, so `jobs.py` runs it in the background and its page reloads itself to show
how far it is. `portfolio.py` joins data and settings, and `plan_table.py` builds the plan
table, for both the pages and the command line.

What the pages look like is in the README under Screenshots. `scripts/screenshots.py` takes
those pictures: it starts the web pages on an empty database, presses "Load the real sales
sample", and asks Chrome, running without a window, to save each page as a picture. Because a
script takes them, they show what the program really prints, and anyone can take them again.
A test checks that every page in the script still works on the real sales and that every
picture it names is in the README.
