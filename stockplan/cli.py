"""Command line. Run `python -m stockplan --help`."""

import argparse
import sys
from pathlib import Path

from . import database as dbm
from .classify import abc_classes, xyz_class
from .cleaning import fill_stockout_days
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
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    try:
        args.function(args)
    except (dbm.DataError, FileNotFoundError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0
