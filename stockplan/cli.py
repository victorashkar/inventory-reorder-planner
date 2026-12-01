"""Command line. Run `python -m stockplan --help`."""

import argparse
import sys
from pathlib import Path

from . import database as dbm
from .classify import abc_classes, xyz_class
from .cleaning import fill_stockout_days
from .evaluate import combine, replay
from .planner import POLICIES, Situation
from .synthetic import write_dataset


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


def cleaned_demand(db, sku):
    return fill_stockout_days(*dbm.daily_sales(db, sku))


def cmd_generate(args):
    write_dataset(args.folder, args.skus, args.days, args.seed)
    print(f"Wrote synthetic data for {args.skus} SKUs and {args.days} days to {args.folder}")


def cmd_load(args):
    Path(args.db).unlink(missing_ok=True)
    db = dbm.connect(args.db)
    for table, count in dbm.load_folder(db, args.folder).items():
        print(f"{table}: {count} rows")
    db.close()


def cmd_classes(args):
    db = open_database(args)
    print_table(["sku", "revenue", "abc", "xyz"],
                [[sku, value, label, xyz_class(cleaned_demand(db, sku))]
                 for sku, value, label in abc_classes(db)])
    db.close()


CLASS_SERVICE = {"A": 0.98, "B": 0.95, "C": 0.90}  # used unless --service is given


def situations(db, service=None) -> list[Situation]:
    """One Situation per SKU, using all demand in the database."""
    leads, days = dbm.lead_times(db), dbm.delivery_days(db)
    classes = {sku: label for sku, _, label in abc_classes(db)}
    result = []
    for item in dbm.get_items(db):
        if item.supplier not in leads:
            raise ValueError(f"{item.sku}: no deliveries recorded for {item.supplier}")
        demand = cleaned_demand(db, item.sku)
        result.append(Situation(item, demand, leads[item.supplier], days[item.supplier],
                                CLASS_SERVICE[classes[item.sku]] if service is None else service))
    if not any(now.demand for now in result):
        raise ValueError("there are no sales to plan from")
    return result


def cmd_plan(args):
    db = open_database(args)
    rows = []
    for now in situations(db, args.service):
        plan = POLICIES[args.policy](now)
        fixed = hasattr(plan.rule, "quantity")
        rows.append([now.item.sku, plan.method, f"{now.service:.0%}", plan.daily_demand,
                     now.lead.mean, plan.safety_stock,
                     plan.rule.reorder_point if fixed else "-",
                     str(plan.rule.quantity) if fixed else f"up to {plan.rule.target:.0f}"])
    db.close()
    print_table(["sku", "forecast", "service", "per day", "lead days",
                 "safety stock", "reorder at", "order"], rows)


def cmd_simulate(args):
    db = open_database(args)
    cases = situations(db, args.service)
    db.close()
    cases = [now for now in cases if len(now.demand) >= args.days + 28]
    if not cases:
        raise ValueError("--days leaves under four weeks of history to plan from")
    rows = []
    for policy in POLICIES:
        total = combine([
            replay(Situation(now.item, now.demand[:-args.days], now.lead, now.lead_days,
                             now.service), now.demand[-args.days:], policy,
                   range(args.repeats))
            for now in cases])
        rows.append([policy, total.fill_rate * 100, total.cycle_service * 100,
                     total.stockout_days / args.repeats, total.holding_cost / args.repeats,
                     total.order_cost / args.repeats, total.lost_margin / args.repeats,
                     total.total_cost / args.repeats])
    print_table(["policy", "fill %", "cycle %", "stockout days", "holding", "ordering",
                 "lost margin", "total cost"], rows)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="stockplan", description=__doc__)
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
    sub = add("load", cmd_load, "load items, sales and deliveries CSV files")
    sub.add_argument("folder", nargs="?", default="data")
    add("classes", cmd_classes, "ABC/XYZ class of each SKU")
    sub = add("plan", cmd_plan, "safety stock, reorder point and order size per SKU")
    sub.add_argument("--policy", choices=POLICIES, default="forecast_error")
    sub.add_argument("--service", type=float, help="target such as 0.95 for all SKUs")
    sub = add("simulate", cmd_simulate, "replay recent demand under every policy")
    sub.add_argument("--days", type=int, default=240, help="length of the replay")
    sub.add_argument("--repeats", type=int, default=3, help="random delivery draws")
    sub.add_argument("--service", type=float)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.function(args)
    except (dbm.DataError, FileNotFoundError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0
