"""Measure the planner on synthetic data. Run: python benchmark.py

Prints Markdown tables; everything except the timings is the same on each run.
  1. Do the safety stock formulas give the service they promise?
  2. How accurate are the forecasts on days they have not seen?
  3. Does filling in stockout days bring the estimate closer to true demand?
  4. Which policy has the fewest stockouts and the lowest cost?
  5. What if a lost sale costs more than its margin?
  6. What if a supplier becomes slower than its record?
  7. How fast is it?
"""

import argparse
import csv
import random
import tempfile
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path
from statistics import mean, pstdev

from stockplan import database as dbm
from stockplan import loading
from stockplan import safety_stock as ss
from stockplan.accuracy import choose_method
from stockplan.cleaning import fill_stockout_days
from stockplan.evaluate import combine, replay
from stockplan.forecast import METHODS
from stockplan.models import Item
from stockplan.planner import POLICIES, Situation
from stockplan.policy import FixedQuantity, OrderUpTo
from stockplan.simulate import simulate
from stockplan.synthetic import PATTERNS, noisy_count, write_dataset

TEST_DAYS = 240   # end of the data, hidden from the planner
WARMUP = 60       # simulated but not counted
HORIZON = 14      # days ahead in the forecast test


def table(title, header, rows):
    print(f"\n### {title}\n")
    print("| " + " | ".join(header) + " |")
    print("|" + "---|" * len(header))
    for row in rows:
        print("| " + " | ".join(str(cell) for cell in row) + " |")


def service_check(days):
    """Stable demand, so the formulas' assumptions hold: target vs. achieved."""
    rng = random.Random(21)
    item = Item("X", "S", 10, 16, 20)
    sample = [noisy_count(rng, 20) for _ in range(5000)]
    demand = [noisy_count(rng, 20) for _ in range(days)]
    daily, daily_std, lead, lead_std, size = mean(sample), pstdev(sample), 10, 2, 150

    def draw_lead():
        return max(1, round(rng.gauss(lead, lead_std)))

    def spread(review):
        return ss.add_lead_time_risk(ss.spread_from_daily(daily_std, lead + review),
                                     daily, lead_std)

    rows = []
    for target in (0.90, 0.95, 0.98):
        safety = ss.for_cycle_service(spread(1), target)
        fixed = FixedQuantity(daily * (lead + 1) + safety, size)
        safety = ss.for_cycle_service(spread(7), target)
        up_to = OrderUpTo(daily * (lead + 7) + safety, 7)
        safety = ss.for_fill_rate(spread(1), size, target)
        filled = FixedQuantity(daily * (lead + 1) + safety, size)
        for name, rule, measure in (
                ("cycle service, checked daily", fixed, "cycle_service"),
                ("cycle service, checked weekly", up_to, "cycle_service"),
                ("fill rate, checked daily", filled, "fill_rate")):
            result = simulate(item, demand, lambda day: rule, draw_lead, 400, backorders=True)
            rows.append([name, f"{target:.0%}", f"{getattr(result, measure):.1%}",
                         result.cycles])
    table(f"1. Service promised vs. achieved ({days:,} simulated days each)",
          ["Formula", "Target", "Achieved", "Cycles"], rows)


def load(seed, skus):
    """One generated data set: the planner's view, and the true demand."""
    with tempfile.TemporaryDirectory() as folder:
        write_dataset(folder, skus=skus, seed=seed)
        db = dbm.connect()
        loading.load_folder(db, folder)
        truth = {}
        with open(Path(folder) / "true_demand.csv", newline="") as handle:
            for row in csv.DictReader(handle):
                truth.setdefault(row["sku"], []).append(int(row["units"]))
    leads, days = dbm.lead_times(db), dbm.delivery_days(db)
    cases = []
    for item in dbm.get_items(db):
        units, in_stock = dbm.daily_sales(db, item.sku)
        past = fill_stockout_days(units[:-TEST_DAYS], in_stock[:-TEST_DAYS])
        now = Situation(item, past, leads[item.supplier], days[item.supplier])
        cases.append((now, truth[item.sku], units, in_stock))
    db.close()
    return cases


def made_as(sku):
    """The demand pattern the generator used for this SKU."""
    return PATTERNS[(int(sku[3:]) - 1) % len(PATTERNS)]


def forecast_check(cases):
    """Forecast 14 days at a time through the hidden test period, in total and for
    each way demand was made. The method for each SKU is chosen on the past only."""
    names = list(METHODS) + ["chosen per SKU"]
    off, signed, total = Counter(), Counter(), Counter()
    for now, truth, _, _ in cases:
        pattern = made_as(now.item.sku)
        split = len(now.demand)
        best, _ = choose_method(METHODS, now.demand, HORIZON)
        for start in range(0, TEST_DAYS - HORIZON + 1, HORIZON):
            known = now.demand + truth[split:split + start]
            actual = sum(truth[split + start:split + start + HORIZON])
            total[pattern] += actual
            for name, method in METHODS.items():
                miss = sum(method(known, HORIZON)) - actual
                for label in (name, "chosen per SKU") if name == best else (name,):
                    off[label, pattern] += abs(miss)
                    signed[label] += miss
    everything = sum(total.values())
    table(f"2. Forecast error on unseen {HORIZON}-day totals ({len(cases)} SKU histories)",
          ["Method", "Bias", "WAPE"] + [f"WAPE {pattern}" for pattern in PATTERNS],
          [[name, f"{signed[name] / everything:+.1%}",
            f"{sum(off[name, pattern] for pattern in PATTERNS) / everything:.1%}"]
           + [f"{off[name, pattern] / total[pattern]:.1%}" for pattern in PATTERNS]
           for name in names])


def cleaning_check(cases):
    """Compare demand estimates with the truth on out-of-stock days only."""
    true_units = raw = filled = days = 0
    for _, truth, units, in_stock in cases:
        estimate = fill_stockout_days(units, in_stock)
        for day, available in enumerate(in_stock):
            if not available:
                days += 1
                true_units += truth[day]
                raw += units[day]
                filled += estimate[day]
    table("3. Demand on out-of-stock days", ["", "Units", "Share of true demand"],
          [["True demand", f"{true_units:,}", "100.0%"],
           ["Raw sales", f"{raw:,}", f"{raw / true_units:.1%}"],
           ["After filling in", f"{filled:,.0f}", f"{filled / true_units:.1%}"]])
    print(f"\n{days:,} out-of-stock SKU-days.")


def policy_check(cases, repeats):
    """Returns the number of SKU-days simulated."""
    rows, simulated = [], 0
    for policy in POLICIES:
        total = combine([replay(replace(now, service=0.95), truth[-TEST_DAYS:], policy,
                                range(repeats), warmup=WARMUP)
                         for now, truth, _, _ in cases])
        simulated += TEST_DAYS * len(cases) * repeats
        rows.append([policy, f"{total.fill_rate:.1%}", f"{total.cycle_service:.1%}",
                     f"{total.stockout_days / total.days:.2%}"]
                    + [f"{value / repeats:,.0f}" for value in (
                        total.holding_cost, total.order_cost, total.lost_sales,
                        total.discount, total.total_cost)])
    table(f"4. Policies at a 95% target ({TEST_DAYS - WARMUP} counted days, "
          f"{len(cases)} SKU histories, {repeats} delivery draws)",
          ["Policy", "Fill rate", "Cycle service", "Days with a stockout", "Holding cost",
           "Ordering cost", "Lost sales", "Discount", "Total cost"], rows)
    return simulated


def wrong_cost_check(cases, repeats, multiple=3):
    """Lost sales are charged `multiple` times the margin. cost_balance is run once
    believing it is the margin and once knowing the truth."""
    runs = [("forecast_error at 95%", "forecast_error", 1), ("cost_balance, assumes 1x margin",
             "cost_balance", 1), (f"cost_balance, knows {multiple}x margin", "cost_balance",
                                  multiple)]
    rows = []
    for label, policy, believed in runs:
        total = combine([replay(replace(now, service=0.95, lost_sale_multiple=believed),
                                truth[-TEST_DAYS:], policy, range(repeats), warmup=WARMUP,
                                lost_sale_cost=now.item.unit_margin * multiple)
                         for now, truth, _, _ in cases])
        rows.append([label, f"{total.fill_rate:.1%}", f"{total.cycle_service:.1%}"]
                    + [f"{value / repeats:,.0f}" for value in (
                        total.holding_cost, total.lost_sales, total.total_cost)])
    table(f"5. When a lost sale costs {multiple} times its margin",
          ["Planner", "Fill rate", "Cycle service", "Holding cost", "Lost sales", "Total cost"],
          rows)


def slower_supplier_check(cases, repeats, slower=1.5):
    """Every delivery takes `slower` times as long as the planner learned from."""
    rows = []
    for policy in ("days_of_cover", "forecast_error", "resampled", "weekly_review"):
        results = [combine([replay(replace(now, service=0.95), truth[-TEST_DAYS:], policy,
                                   range(repeats), warmup=WARMUP, slower=factor)
                            for now, truth, _, _ in cases]) for factor in (1.0, slower)]
        rows.append([policy] + [f"{result.cycle_service:.1%}" for result in results]
                    + [f"{result.fill_rate:.1%}" for result in results])
    table(f"6. When deliveries take {slower:g} times as long as before",
          ["Policy", "Cycle service, as before", "Cycle service, slower", "Fill rate, as before",
           "Fill rate, slower"], rows)


def speed_check(cases):
    now = cases[0][0]
    start = time.perf_counter()
    for case, _, _, _ in cases:
        POLICIES["forecast_error"](case)
    per_sku = (time.perf_counter() - start) / len(cases)
    rule = FixedQuantity(60, 100)
    demand = (now.demand * 250)[:100_000]
    start = time.perf_counter()
    simulate(now.item, demand, lambda day: rule, lambda: 7, 100)
    rate = len(demand) / (time.perf_counter() - start)
    table("7. Speed on this machine (one process)", ["Measure", "Result"],
          [[f"Plan one SKU ({len(METHODS)} forecasts, 12-fold backtest)", f"{per_sku * 1000:.1f} ms"],
           ["Simulation", f"{rate:,.0f} SKU-days per second"]])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--quick", action="store_true", help="small run for CI")
    quick = parser.parse_args().quick
    start = time.perf_counter()
    service_check(20_000 if quick else 200_000)
    seeds, skus, repeats = ([7], 10, 2) if quick else ([7, 8, 9], 40, 5)
    cases = [case for seed in seeds for case in load(seed, skus)]
    forecast_check(cases)
    cleaning_check(cases)
    simulated = policy_check(cases, repeats)
    wrong_cost_check(cases, repeats)
    slower_supplier_check(cases, repeats)
    speed_check(cases)
    print(f"\n{simulated:,} SKU-days simulated in section 4. "
          f"Whole run: {time.perf_counter() - start:.0f} s.")


if __name__ == "__main__":
    main()
