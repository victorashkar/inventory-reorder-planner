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

- [x] Average of several forecasts (`combined`). The benchmark shows that choosing one per item is not
      better than smoothing for all, so averaging is the next thing to try.
- [x] Items that die out in the generated data (`fading`), so that TSB has its case.
- [x] Cost of a lost sale as a setting (more than the margin if customers leave), so that
      `cost_balance` can be tested when its assumption is wrong.
- [x] Suppliers that become slower: a benchmark section where deliveries take 1.5 times as
      long as the planner learned.
- [ ] Deliveries that arrive in parts; a planner that notices slower deliveries and learns.
- [x] Dead, slow and spoiling stock report.
- [x] Re-planning in the replay from sales only, not from true demand; stockout days in the
      replay are filled only with what was known on the planning day.

## 7. Web pages

- [ ] Replay of all items, with progress, not one at a time.
- [x] Sort and filter the plan; export it.
- [x] Compare two settings side by side before saving (textbook yearly costs).
