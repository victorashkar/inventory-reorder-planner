"""Take the README screenshots of the running web pages with headless Chrome.

    python scripts/screenshots.py [--chrome PATH] [--out docs/screenshots]

Starts `python -m stockplan web` on a new, empty database, loads the real sales sample
through the page's own button, and saves one PNG per page in SHOTS. Needs Flask and
Google Chrome or Chromium; nothing else.
"""

import argparse
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parent.parent

# file name, address, window height in pixels
SHOTS = [
    ("plan.png", "/", 1100),
    ("item.png", "/item/85123A", 1500),
    ("service_cost.png", "/tradeoff", 1300),
    ("replay.png", "/replay?sku=85123A&days=240", 1500),
]

CHROME_PLACES = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
]


def find_chrome(given=None) -> str:
    candidates = [given] if given else []
    candidates += CHROME_PLACES
    candidates += [shutil.which(name) for name in
                   ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser")]
    for path in candidates:
        if path and Path(path).exists():
            return path
    raise SystemExit("Chrome or Chromium not found; pass --chrome PATH")


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def wait_until_up(address, seconds=30):
    for _ in range(seconds * 2):
        try:
            return urlopen(address, timeout=10)
        except URLError:
            time.sleep(0.5)
    raise SystemExit(f"{address} did not answer in {seconds} seconds")


def shoot(chrome, url, path, height, width=1280):
    subprocess.run([chrome, "--headless=new", "--disable-gpu", "--hide-scrollbars",
                    "--no-first-run", "--no-default-browser-check",
                    f"--window-size={width},{height}", "--virtual-time-budget=5000",
                    f"--screenshot={path}", url],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    if not path.exists() or path.stat().st_size == 0:
        raise SystemExit(f"no screenshot was written for {url}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--chrome", help="path of the Chrome or Chromium program")
    parser.add_argument("--out", default=str(ROOT / "docs" / "screenshots"))
    parser.add_argument("--port", type=int, default=0, help="default: a free one")
    args = parser.parse_args(argv)
    chrome = find_chrome(args.chrome)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    port = args.port or free_port()
    address = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory() as folder:
        server = subprocess.Popen([sys.executable, "-m", "stockplan", "web", "--port",
                                   str(port), "--db", str(Path(folder) / "shots.db")],
                                  cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            wait_until_up(address)
            urlopen(address + "/sample/real", data=b"", timeout=120)
            for name, page, height in SHOTS:
                shoot(chrome, address + page, out / name, height)
                print(f"{page} -> {out / name}")
        finally:
            server.terminate()
            server.wait(timeout=10)


if __name__ == "__main__":
    main()
