"""Ask a running server for every page: python tests/smoke_web.py http://127.0.0.1:8000"""

import sys
import time
from urllib.error import URLError
from urllib.request import urlopen

PAGES = {"/": "Reorder plan", "/item/SKU001": "Why this reorder point", "/orders": "What to order",
         "/orders.csv": "order_quantity", "/orders?budget=5000": "Paid within",
         "/stock": "Slow, dead and spoiling stock", "/replay?days=120": "Lowest total cost",
         "/tradeoff": "What does more service cost", "/data": "Load data",
         "/settings": "Reorder policy"}


def wait_until_up(address, seconds=20):
    for _ in range(seconds * 2):
        try:
            return urlopen(address, timeout=10)
        except URLError:
            time.sleep(0.5)
    raise SystemExit(f"{address} did not answer in {seconds} seconds")


def main(address):
    wait_until_up(address)
    urlopen(address + "/sample", data=b"", timeout=60)
    for page, words in PAGES.items():
        with urlopen(address + page, timeout=60) as answer:
            text = answer.read().decode()
        if words not in text:
            raise SystemExit(f"{page}: {words!r} is not on the page")
        print(f"{page}: ok")
    with urlopen(address + "/replay/all", data=b"days=120", timeout=60) as answer:
        if "Replay of all 40 items" not in answer.read().decode():
            raise SystemExit("/replay/all did not start")
    print("/replay/all: ok")


if __name__ == "__main__":
    main(sys.argv[1])
