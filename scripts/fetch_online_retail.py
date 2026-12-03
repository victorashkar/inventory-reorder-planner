"""Download the UCI Online Retail II data set and turn it into CSV files for stockplan.

    python scripts/fetch_online_retail.py                 # 20 products into data/online_retail
    python scripts/fetch_online_retail.py --skus 50 --out data/retail50
    python scripts/fetch_online_retail.py --sample        # rewrite the packaged extract

The download (45 MB) is kept in data/raw/ and checked against the SHA-256 recorded in
stockplan/online_retail.py. Then:

    python -m stockplan load data/online_retail
    python -m stockplan plan

Source, licence and what is assumed: docs/DATA.md.
"""

import argparse
import hashlib
import sys
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from stockplan import online_retail as ret  # noqa: E402


def download(folder: Path) -> Path:
    """The zip file from UCI, downloaded once into `folder`."""
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "online_retail_ii.zip"
    if not target.exists():
        print(f"Downloading {ret.SOURCE_URL}")
        partial = target.with_suffix(".part")
        with urllib.request.urlopen(ret.SOURCE_URL, timeout=120) as answer, \
                partial.open("wb") as handle:
            while True:
                block = answer.read(1 << 20)
                if not block:
                    break
                handle.write(block)
        partial.rename(target)
    return target


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def workbook(archive: Path) -> Path:
    """The .xlsx file inside the zip, unpacked next to it."""
    with zipfile.ZipFile(archive) as outer:
        name = next(n for n in outer.namelist() if n.lower().endswith(".xlsx"))
        target = archive.parent / Path(name).name
        if not target.exists():
            outer.extract(name, archive.parent)
    return target


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--skus", type=int, default=20, help="number of products to keep")
    parser.add_argument("--out", default=str(ROOT / "data" / "online_retail"))
    parser.add_argument("--raw", default=str(ROOT / "data" / "raw"),
                        help="folder for the downloaded file")
    parser.add_argument("--sample", action="store_true",
                        help="write the extract packaged with stockplan instead of --out")
    parser.add_argument("--any-version", action="store_true",
                        help="go on when the download differs from the recorded one")
    args = parser.parse_args(argv)

    archive = download(Path(args.raw))
    found = sha256(archive)
    if found != ret.SOURCE_SHA256:
        print(f"The download has SHA-256 {found}, not the recorded {ret.SOURCE_SHA256}; "
              "UCI may have changed the file.", file=sys.stderr)
        if not args.any_version:
            return 1
    print("Reading the workbook (about a minute)")
    lines = ret.read_lines(ret.read_rows(workbook(archive)))
    cleaned = ret.clean(lines)
    codes = ret.choose_products(cleaned, args.skus)
    out = ret.SAMPLE_FOLDER if args.sample else Path(args.out)
    counts = ret.write_folder(cleaned, codes, out)
    kept = sum(len(prices) for prices in cleaned.prices.values())
    print(f"{len(lines):,} invoice lines, {kept:,} kept as demand for "
          f"{len(cleaned.units):,} products")
    for reason, count in sorted(cleaned.dropped.items()):
        print(f"  left out, {reason}: {count:,}")
    print(f"Wrote {', '.join(f'{n} {name}' for name, n in counts.items())} rows to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
