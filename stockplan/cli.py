"""Command line. Run `python -m stockplan --help`."""

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from . import __version__
from . import database as dbm
from . import loading
from .accuracy import choose_method, compare_methods
from .budget import within_budget
from .classify import abc_classes, demand_pattern, xyz_class
from .evaluate import replay_all
from .explain import explain
from .forecast import METHODS
from .orders import write_csv
from .plan_table import plan_rows
from .plan_table import write_csv as write_plan_csv
from .planner import POLICIES, protection_days
from .portfolio import (cleaned_demand, find, proposals, situations, split_for_replay,
                        stock_health)
from .results import report
from .settings import load as load_settings
from .online_retail import SAMPLE_FOLDER, copy_sample
from .synthetic import write_dataset
from .tradeoff import cheapest, exchange_curve


def print_table(header: list[str], rows: list[list]) -> None:
    """Print rows in aligned columns: text to the left, numbers to the right."""
    text = [header] + [[f"{cell:,.1f}" if isinstance(cell, float) else str(cell)
                        for cell in row] for row in rows]
    widths = [max(len(row[k]) for row in text) for k in range(len(header))]
    for row_number, row in enumerate(text):
        cells = []
        for k, cell in enumerate(row):
            left = rows and isinstance(rows[0][k], str)
            cells.append(cell.ljust(widths[k]) if left else cell.rjust(widths[k]))
        print("  ".join(cells).rstrip())
        if row_number == 0:
            print("  ".join("-" * width for width in widths))


def open_database(args):
    if not Path(args.db).exists():
        raise FileNotFoundError(f"{args.db} not found; run `load` first")
    return dbm.connect(args.db)


def cmd_generate(args):
    write_dataset(args.folder, args.skus, args.days, args.seed)
    print(f"Wrote synthetic data for {args.skus} SKUs and {args.days} days to {args.folder}")


def cmd_retail(args):
    copy_sample(args.folder)
    print(f"Wrote the real-sales extract (UCI Online Retail II, 20 products) to {args.folder}; "
          "supplier, costs and deliveries in it are assumed, see docs/DATA.md")


def cmd_load(args):
    Path(args.db).unlink(missing_ok=True)
    db = dbm.connect(args.db)
    for table, count in loading.load_folder(db, args.folder).items():
        print(f"{table}: {count} rows")
    db.close()


def cmd_classes(args):
    db = open_database(args)
    rows = []
    for sku, value, label in abc_classes(db):
        demand = cleaned_demand(db, sku)
        rows.append([sku, value, label, xyz_class(demand), demand_pattern(demand).name])
    db.close()
    print_table(["sku", "revenue", "abc", "xyz", "pattern"], rows)


def read_settings(db, args):
    """The saved settings, or one service target for every SKU."""
    settings = load_settings(db)
    if args.service is not None:
        settings = replace(settings, service_a=args.service, service_b=args.service,
                           service_c=args.service)
    return settings


def read_situations(db, args):
    return situations(db, read_settings(db, args))


def cmd_plan(args):
    db = open_database(args)
    rows = plan_rows(db, replace(read_settings(db, args), policy=args.policy))
    db.close()
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as handle:
            write_plan_csv(rows, handle)
        print(f"Wrote {len(rows)} rows to {args.csv}")
        return
    print_table(["sku", "forecast", "service", "per day", "lead days", "safety stock", "level",
                 "order"],
                [[row.now.item.sku, row.plan.method, f"{row.now.service:.0%}",
                  row.plan.daily_demand, row.now.lead.mean, row.plan.safety_stock,
                  row.plan.rule.level, row.plan.rule.order_words] for row in rows])


def cmd_explain(args):
    db = open_database(args)
    settings = load_settings(db)
    now = find(situations(db, settings), args.sku)
    db.close()
    plan = POLICIES[settings.policy](now)
    print(f"{args.sku}, policy {settings.policy}, service target {now.service:.0%}")
    print_table(["step", "result", "calculation"],
                [[step.name, step.result, step.how]
                 for step in explain(now, plan, settings.policy)])


def cmd_orders(args):
    db = open_database(args)
    found = proposals(db, load_settings(db))
    db.close()
    funded = [] if args.budget is None else within_budget(found, args.budget)
    paid = [f.quantity for f in funded] if funded else None
    if args.csv:
        with open(args.csv, "w", newline="", encoding="utf-8") as handle:
            write_csv(found, handle, paid)
        print(f"Wrote {len(found)} rows to {args.csv}")
        return
    rows = [[p.item.sku, p.item.supplier, p.status, p.on_hand, p.on_order, p.overdue, p.level,
             p.quantity, p.value] + ([paid[row]] if paid else [])
            for row, p in enumerate(found) if p.quantity or p.status == "chase"]
    print_table(["sku", "supplier", "status", "on hand", "on order", "overdue", "reorder at",
                 "order", "value"] + (["in budget"] if paid else []), rows)
    print(f"{sum(1 for p in found if p.quantity)} of {len(found)} items to order, "
          f"{sum(p.value for p in found):,.2f} in total; "
          f"{sum(1 for p in found if p.status == 'chase')} open orders to chase")
    if funded:
        print(f"{sum(f.value for f in funded):,.2f} of the budget of {args.budget:,.2f} is spent")


def cmd_slow(args):
    db = open_database(args)
    found = stock_health(db, load_settings(db))
    db.close()
    rows = [[h.item.sku, h.label, h.on_hand, h.daily,
             "-" if h.cover is None else f"{h.cover:,.0f}",
             "never" if h.days_since_sale is None else str(h.days_since_sale),
             h.excess_value, h.spoiling] for h in found if h.label != "fine"]
    print_table(["sku", "label", "on hand", "per day", "cover days", "since sale",
                 "excess value", "will spoil"], rows)
    print(f"{len(rows)} of {len(found)} items; {sum(h.excess_value for h in found):,.2f} "
          "above what the rule would hold")


def cmd_forecasts(args):
    db = open_database(args)
    now = find(read_situations(db, args), args.sku)
    db.close()
    period = protection_days(now, review_days=1)
    scores = compare_methods(METHODS, now.demand, period)
    if not scores:
        raise ValueError(f"{now.item.sku} has {len(now.demand)} days of history, "
                         f"too few to test forecasts of {period} days")
    best, _ = choose_method(METHODS, now.demand, period)
    naive = scores["last_week"].mae
    pattern = demand_pattern(now.demand)
    print(f"{now.item.sku}: {pattern.name} demand, a sale every {pattern.interval:.1f} days. "
          f"Errors in units over {period} days.")
    print_table(["method", "rmse", "mae", "mae / last week", "bias %", "tracking", ""],
                [[name, score.rmse, score.mae, f"{score.mae / naive:.2f}" if naive else "-",
                  score.bias * 100, score.tracking_signal, "chosen" if name == best else ""]
                 for name, score in sorted(scores.items(), key=lambda pair: pair[1].rmse)])


def cmd_tradeoff(args):
    db = open_database(args)
    points = exchange_curve(situations(db, load_settings(db)))
    db.close()
    best = cheapest(points)
    print_table(["service", "safety stock value", "holding / year", "lost sales / year",
                 "sum", ""],
                [[f"{point.service:.1%}", point.stock_value, point.holding_cost,
                  point.lost_sales, point.cost, "lowest" if point is best else ""]
                 for point in points])


def cmd_simulate(args):
    db = open_database(args)
    cases = read_situations(db, args)
    db.close()
    pairs = split_for_replay(cases, args.days)
    rows = []
    for policy, total in replay_all(pairs, range(args.repeats)).items():
        rows.append([policy, total.fill_rate * 100, total.cycle_service * 100,
                     total.stockout_days / args.repeats, total.holding_cost / args.repeats,
                     total.order_cost / args.repeats, total.lost_sales / args.repeats,
                     total.discount / args.repeats, total.total_cost / args.repeats])
    print_table(["policy", "fill %", "cycle %", "stockout days", "holding", "ordering",
                 "lost sales", "discount", "total cost"], rows)


def cmd_results(args):
    report(Path(args.folder) if args.folder else SAMPLE_FOLDER, args.days, args.repeats)


def cmd_web(args):
    try:
        from .web import create_app
    except ImportError:
        raise ValueError("the web pages need Flask: "
                         "pip install -r requirements.txt") from None
    create_app(args.db).run(port=args.port)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="stockplan", description=__doc__)
    parser.add_argument("--version", action="version", version=f"stockplan {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)

    def add(name, function, help_text, db=True):
        sub = commands.add_parser(name, help=help_text)
        sub.set_defaults(function=function)
        if db:
            sub.add_argument("--db", default="stock.db", help="SQLite file")
        return sub

    sub = add("generate", cmd_generate, "write a synthetic data set", db=False)
    sub.add_argument("folder", nargs="?", default="data")
    sub.add_argument("--skus", type=int, default=40)
    sub.add_argument("--days", type=int, default=731)
    sub.add_argument("--seed", type=int, default=7)
    sub = add("retail", cmd_retail, "write the extract of real sales (docs/DATA.md)", db=False)
    sub.add_argument("folder", nargs="?", default="data_retail")
    sub = add("load", cmd_load, "load items, sales and deliveries CSV files")
    sub.add_argument("folder", nargs="?", default="data")
    add("classes", cmd_classes, "ABC/XYZ class of each SKU")
    sub = add("plan", cmd_plan, "safety stock, reorder point and order size per SKU")
    sub.add_argument("--policy", choices=POLICIES, default="forecast_error")
    sub.add_argument("--service", type=float, help="target such as 0.95 for all SKUs")
    sub.add_argument("--csv", help="write the plan to this CSV file instead")
    sub = add("orders", cmd_orders, "what to order today, most urgent first")
    sub.add_argument("--csv", help="write every item to this CSV file instead")
    sub.add_argument("--budget", type=float, help="money available; the most urgent are paid first")
    add("slow", cmd_slow, "slow, dead and spoiling stock, worst first")
    sub = add("explain", cmd_explain, "how the plan of one SKU came out, step by step")
    sub.add_argument("sku")
    sub = add("forecasts", cmd_forecasts, "compare every forecast method for one SKU")
    sub.add_argument("sku")
    sub.set_defaults(service=None)
    add("tradeoff", cmd_tradeoff, "what each step of service costs and saves")
    sub = add("simulate", cmd_simulate, "replay recent demand under every policy")
    sub.add_argument("--days", type=int, default=240, help="length of the replay")
    sub.add_argument("--repeats", type=int, default=3, help="random delivery draws")
    sub.add_argument("--service", type=float)
    sub = add("results", cmd_results, "measured results on the real sales sample (README)",
              db=False)
    sub.add_argument("--folder", help="CSV files to use instead of the real sales extract")
    sub.add_argument("--days", type=int, default=240, help="days hidden from the planner")
    sub.add_argument("--repeats", type=int, default=3, help="random delivery draws")
    sub = add("web", cmd_web, "start the web pages on this computer")
    sub.add_argument("--port", type=int, default=8000)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.function(args)
    except (loading.DataError, FileNotFoundError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0
