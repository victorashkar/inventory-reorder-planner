# Roadmap

What a person who plans inventory would still need from this project, most
important first. Done items stay listed so the order of work can be followed.

## 1. Trustworthy input

- [ ] A day that sold something and then ran out is counted as too little demand.
- [ ] A product launched halfway through the file gets months of false zeros.
- [ ] CSV files saved by Excel (byte order mark), infinite prices, empty files.
- [ ] Error messages in plain words instead of database constraints.

## 2. The question a planner asks every morning: what do I order today?

- [ ] Stock on hand and on order per SKU (`stock.csv`).
- [ ] Order proposal: stock position against the reorder point, the day the shelf
      runs empty, which orders are urgent, value of the order.
- [ ] Reason for every number: each step of the calculation, with its inputs.
- [ ] Worked example that can be checked by hand.

## 3. Right method for the item

- [ ] Demand pattern by interval and size variation (smooth, erratic,
      intermittent, lumpy).
- [ ] Forecast that knows the time of year.
- [ ] Forecast for rare demand that fades when an item dies (TSB).
- [ ] Error measures that work with zero-demand days (MASE) and that show drift
      (tracking signal).
- [ ] Service level that follows from costs instead of being typed in.
- [ ] What each extra percent of service costs (exchange curve).

## 4. Web pages

- [ ] Load data or use the synthetic sample, with clear errors.
- [ ] Change the targets, see the plan, the reasons and charts, export CSV.
- [ ] Replay one item under every policy.

## 5. Purchasing rules

- [ ] Quantity discounts.
- [ ] Several items on one order to the same supplier.
- [ ] Shelf life: never order more than can be sold in time.
- [ ] Budget: which orders first when the money is not enough.

## 6. Harder uncertainty

- [ ] Deliveries that arrive in parts, suppliers that become slower.
- [ ] Dead and slow stock report.
- [ ] Forecast combination (average of several methods).
- [ ] Re-planning in the replay from sales only, not from true demand.
