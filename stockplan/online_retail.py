"""Turn the UCI "Online Retail II" data set into the CSV files this program reads.

The source is every invoice line of a UK online shop that sells giftware, mostly to
wholesalers, from 2009-12-01 to 2011-12-09. See docs/DATA.md for the source and licence.

What is real and what is not:

  real       units sold per product and day (sales.csv), the selling price
             (unit_price in items.csv), the product descriptions (products.csv)
  assumed    supplier, unit cost, order cost, pack size and minimum order in items.csv,
             and every delivery in deliveries.csv. The data set has no purchase side.
  unknown    stockouts: the shop did not record them, so in_stock is always 1.

Standard library only: the workbook is read as the zip of XML files it is.
"""

import csv
import random
import re
import statistics
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from .synthetic import make_lead_time

SOURCE_URL = "https://archive.ics.uci.edu/static/public/502/online+retail+ii.zip"
SOURCE_PAGE = "https://archive.ics.uci.edu/dataset/502/online+retail+ii"
# SHA-256 of the zip file as downloaded on 2026-12-03, to notice if it ever changes.
SOURCE_SHA256 = "572e36277c2390fbfde10664750731e0a86f55e33470d91919085f0408e67bfb"
SOURCE_NAME = "UCI Online Retail II (real sales of a UK online shop, 2009-2011)"

# The packaged extract that the app and the tests use without a download.
SAMPLE_FOLDER = Path(__file__).parent / "sample_data" / "online_retail"

# Products have a five-digit code, sometimes followed by letters for a colour or size
# (85123A). Other codes are postage, bank charges, manual corrections and fees.
PRODUCT_CODE = re.compile(r"^\d{5}[A-Z]{0,2}$")

# Assumptions for the purchase side, which the data set does not have.
ASSUMED_SUPPLIER = "ASSUMED"
ASSUMED_LEAD_TIME = "COAST"  # synthetic.py: 9 days on average, 2 days spread
ASSUMED_COST_SHARE = 0.6     # unit cost = 60% of the usual selling price
ASSUMED_ORDER_COST = 25.0

_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_EXCEL_DAY_ZERO = datetime(1899, 12, 30)  # serial 1 is 1900-01-01 after Excel's leap bug


@dataclass(frozen=True)
class Line:
    """One invoice line."""
    invoice: str
    code: str
    description: str
    quantity: int
    when: datetime
    price: float
    customer: str


def excel_time(serial: float) -> datetime:
    """Date and time of an Excel serial number (1900 date system)."""
    return _EXCEL_DAY_ZERO + timedelta(days=serial)


def _column(reference: str) -> int:
    """0 for column A of "A12", 1 for B, 26 for AA."""
    number = 0
    for letter in reference:
        if not letter.isalpha():
            break
        number = number * 26 + ord(letter) - ord("A") + 1
    return number - 1


def _shared_strings(book: zipfile.ZipFile) -> list[str]:
    if "xl/sharedStrings.xml" not in book.namelist():
        return []
    with book.open("xl/sharedStrings.xml") as handle:
        return ["".join(text.text or "" for text in item.iter(f"{_MAIN}t"))
                for item in ET.parse(handle).getroot().iter(f"{_MAIN}si")]


def _sheet_names(book: zipfile.ZipFile) -> list[str]:
    return sorted((name for name in book.namelist()
                   if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", name)),
                  key=lambda name: int(re.search(r"\d+", name.rsplit("/", 1)[1]).group()))


def read_rows(path):
    """Every row of every sheet of an .xlsx file, as lists of text or numbers.

    Read piece by piece, so a sheet of 500,000 rows does not fill the memory.
    """
    with zipfile.ZipFile(path) as book:
        strings = _shared_strings(book)
        for sheet in _sheet_names(book):
            with book.open(sheet) as handle:
                for _, row in ET.iterparse(handle):
                    if row.tag != f"{_MAIN}row":
                        continue
                    cells = {}
                    for cell in row.iter(f"{_MAIN}c"):
                        kind, value = cell.get("t"), cell.find(f"{_MAIN}v")
                        if kind == "inlineStr":
                            text = "".join(t.text or "" for t in cell.iter(f"{_MAIN}t"))
                        elif value is None or value.text is None:
                            continue
                        elif kind == "s":
                            text = strings[int(value.text)]
                        elif kind in ("str", "b", "e"):
                            text = value.text
                        else:
                            number = float(value.text)
                            text = int(number) if number.is_integer() else number
                        cells[_column(cell.get("r", "A"))] = text
                    row.clear()
                    if cells:
                        yield [cells.get(k, "") for k in range(max(cells) + 1)]


HEADER = ["Invoice", "StockCode", "Description", "Quantity", "InvoiceDate", "Price",
          "Customer ID", "Country"]


def read_lines(rows) -> list[Line]:
    """Invoice lines from the rows of the workbook; the header of each sheet is skipped."""
    lines = []
    for row in rows:
        row = list(row) + [""] * (len(HEADER) - len(row))
        if row[0] == HEADER[0]:
            continue
        invoice, code, description, quantity, when, price, customer = row[:7]
        lines.append(Line(str(invoice).strip(), str(code).strip().upper(),
                          str(description).strip(), int(quantity), excel_time(float(when)),
                          float(price), str(customer).strip()))
    return lines


@dataclass
class Cleaned:
    """Daily units and selling prices of each product, and what was left out."""
    units: dict  # code -> {date: units}
    prices: dict  # code -> [price of each line]
    descriptions: dict  # code -> most common description
    dropped: Counter  # reason -> number of lines


def clean(lines: list[Line]) -> Cleaned:
    """Keep the lines that are demand for a product.

    Left out, with the count of each in `dropped`:
      - lines that are not products (postage, fees, manual corrections),
      - lines with no price (samples, damages, stock corrections),
      - cancelled orders: a cancellation line ("C" invoice, negative quantity) removes the
        earliest earlier sale with the same customer, product and quantity. An order typed
        in and then cancelled was never demand. Cancellations that match no sale are
        returns of goods; they do not reduce demand either, since the customer wanted
        the goods at the time.
    """
    dropped = Counter()
    sales, cancels = [], []
    for line in lines:
        if not PRODUCT_CODE.match(line.code):
            dropped["not a product"] += 1
        elif line.invoice.startswith("C") or line.quantity < 0:
            cancels.append(line)
        elif line.quantity == 0 or line.price <= 0:
            dropped["no price or no units"] += 1
        else:
            sales.append(line)
    open_sales = defaultdict(list)  # (customer, code, quantity) -> sales, oldest first
    for number, line in enumerate(sales):
        open_sales[(line.customer, line.code, line.quantity)].append(number)
    removed = set()
    for cancel in cancels:
        key = (cancel.customer, cancel.code, -cancel.quantity)
        match = next((n for n in open_sales.get(key, ())
                      if n not in removed and sales[n].when <= cancel.when), None)
        if match is None or not cancel.customer:
            dropped["return or unmatched cancellation"] += 1
        else:
            removed.add(match)
            dropped["cancelled order and its cancellation"] += 2
    units = defaultdict(lambda: defaultdict(int))
    prices, names = defaultdict(list), defaultdict(Counter)
    for number, line in enumerate(sales):
        if number in removed:
            continue
        units[line.code][line.when.date()] += line.quantity
        prices[line.code].append(line.price)
        if line.description:
            names[line.code][line.description] += 1
    descriptions = {code: names[code].most_common(1)[0][0] if names[code] else ""
                    for code in units}
    return Cleaned({code: dict(days) for code, days in units.items()}, dict(prices),
                   descriptions, dropped)


def choose_products(cleaned: Cleaned, count: int) -> list[str]:
    """The `count` products with the highest revenue that sold in the first and the last
    month of the file, so each has the full two years of history."""
    first = min(day for days in cleaned.units.values() for day in days)
    last = max(day for days in cleaned.units.values() for day in days)
    revenue = {}
    for code, days in cleaned.units.items():
        if min(days) - first <= timedelta(days=30) and last - max(days) <= timedelta(days=30):
            revenue[code] = sum(days.values()) * statistics.median(cleaned.prices[code])
    return sorted(sorted(revenue, key=lambda code: (-revenue[code], code))[:count])


def write_folder(cleaned: Cleaned, codes: list[str], folder, seed: int = 7) -> dict[str, int]:
    """Write items, sales, deliveries and product names of `codes` into `folder`.

    Returns the number of rows of each file.
    """
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    first = min(min(cleaned.units[code]) for code in codes)
    last = max(max(cleaned.units[code]) for code in codes)
    items, sales, products = [], [], []
    for code in codes:
        price = round(statistics.median(cleaned.prices[code]), 2)
        cost = round(price * ASSUMED_COST_SHARE, 2)
        items.append([code, ASSUMED_SUPPLIER, cost, price, ASSUMED_ORDER_COST, 1, 1, ""])
        products.append([code, cleaned.descriptions[code]])
        for day in sorted(cleaned.units[code]):
            sales.append([day.isoformat(), code, cleaned.units[code][day], 1])
    rng = random.Random(seed)
    deliveries = []
    span = (last - first).days
    for _ in range(60):
        ordered = first + timedelta(days=rng.randrange(max(1, span - 60)))
        received = ordered + timedelta(days=make_lead_time(rng, ASSUMED_LEAD_TIME))
        deliveries.append([ASSUMED_SUPPLIER, ordered.isoformat(), received.isoformat()])
    deliveries.sort()
    files = {
        "items": (["sku", "supplier", "unit_cost", "unit_price", "order_cost", "pack_size",
                   "min_order", "shelf_life"], items),
        "sales": (["date", "sku", "units", "in_stock"], sales),
        "deliveries": (["supplier", "ordered", "received"], deliveries),
        "products": (["sku", "description"], products),
    }
    for name, (header, rows) in files.items():
        with (folder / f"{name}.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, lineterminator="\n")
            writer.writerow(header)
            writer.writerows(rows)
    return {name: len(rows) for name, (_, rows) in files.items()}


def copy_sample(folder) -> None:
    """Copy the packaged extract into `folder`."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for path in sorted(SAMPLE_FOLDER.glob("*.csv")):
        (folder / path.name).write_bytes(path.read_bytes())


def product_names(folder=SAMPLE_FOLDER) -> dict[str, str]:
    """Description of each product of an extract."""
    path = Path(folder) / "products.csv"
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as handle:
        return {row["sku"]: row["description"] for row in csv.DictReader(handle)}
