# Roadmap

What a person who plans inventory would still need from this project, most
important first. Done items stay listed so the order of work can be followed.

## 1. Trustworthy input

- [x] A day that sold something and then ran out is counted as too little demand.
- [x] A product launched halfway through the file gets months of false zeros.
- [x] CSV files saved by Excel (byte order mark), infinite prices, empty files.
- [x] Error messages in plain words instead of database constraints.

## 2. The question a planner asks every morning: what do I order today?

- [x] Stock on hand and on order per SKU (`stock.csv`).
- [x] Order proposal: stock position against the reorder point, the day the shelf
      runs empty, which orders are urgent, value of the order.
- [x] Reason for every number: each step of the calculation, with its inputs.
- [x] Worked example that can be checked by hand.

## 3. Right method for the item

- [x] Demand pattern by interval and size variation (smooth, erratic,
      intermittent, lumpy).
- [x] Forecast that knows the time of year.
- [x] Forecast for rare demand that fades when an item dies (TSB).
- [x] Error measures that work with zero-demand days (MASE) and that show drift
      (tracking signal).
- [x] Service level that follows from costs instead of being typed in.
- [x] What each extra percent of service costs (exchange curve).

## 4. Web pages

- [x] Load data or use the synthetic sample, with clear errors.
- [x] Change the targets, see the plan, the reasons and charts, export CSV.
- [x] Replay one item under every policy.

## 5. Purchasing rules

- [x] Due dates of open orders (`open_orders.csv`), so that a late one is noticed ("chase").
- [x] Quantity discounts (`price_breaks.csv`), all units cheaper from a break on.
- [x] Several items on one order to the same supplier: an item due within two weeks is
      added when that costs less than a delivery of its own (`suppliers.csv`).
- [x] Shelf life: never order more than sells before it spoils.
- [x] Budget: the most urgent orders first when the money is not enough.
- [ ] Joint orders inside the reorder levels themselves (a can-order level per item), and the
      delivery cost in the replay. Today the joint order is only a check on the day.
- [ ] Stock that has aged past its shelf life; the replay does not age stock.

## 6. Harder uncertainty

- [x] Average of several forecasts (`combined`). It tied with plain smoothing (17.3% error),
      so it is a safe middle, not an improvement.
- [x] Items that die out in the generated data (`fading`), so that TSB has its case. TSB
      still lost on them (97.4% error against 74.2% for damped trend).
- [x] Cost of a lost sale as a setting (more than the margin if customers leave), so that
      `cost_balance` can be tested when its assumption is wrong.
- [x] Suppliers that become slower: a benchmark section where deliveries take 1.5 times as
      long as the planner learned.
- [ ] Deliveries that arrive in parts; a planner that notices slower deliveries and learns.
- [x] Dead, slow and spoiling stock report.
- [x] Re-planning in the replay from sales only, not from true demand; stockout days in the
      replay are filled only with what was known on the planning day.

## 7. Web pages

- [x] Replay of all items, with progress, not one at a time.
- [x] Sort and filter the plan; export it.
- [x] Compare two settings side by side before saving (textbook yearly costs).

## 8. Next, learned from the results

- [ ] A planner that learns delivery times as orders arrive in the replay. With a supplier 50%
      slower than its record, every policy fell below 78% cycle service.
- [ ] Choose the forecast on recent backtest points only, or tune TSB's fading rate: on dying
      items, choosing on the whole history picked methods that were right when the item
      was healthy.
- [ ] Test the purchasing rules in the replay: delivery costs of joint orders, budgets and
      ageing stock are only checked on the day today.
- [x] Real sales data: 20 products of UCI Online Retail II, with the supplier, costs and
      delivery times assumed (docs/DATA.md). `resampled` reached 93.5% cycle service on it,
      `forecast_error` 74.9%.
- [ ] Real sales with recorded stockouts and real supplier deliveries. Online Retail II has
      neither, so the replay on it takes sales as all the demand and assumes the lead times.
- [ ] The benchmark on real sales across more products, not only the 20 biggest sellers.
