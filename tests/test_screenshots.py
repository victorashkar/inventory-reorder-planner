"""The README screenshots: each page in scripts/screenshots.py works, and each picture is there."""

import importlib.util
import re
import struct
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = (ROOT / "README.md").read_text(encoding="utf-8")

spec = importlib.util.spec_from_file_location("screenshots", ROOT / "scripts" / "screenshots.py")
screenshots = importlib.util.module_from_spec(spec)
spec.loader.exec_module(screenshots)


def png_size(path: Path):
    """Width and height from the PNG header: 8-byte signature, then the IHDR chunk."""
    head = path.read_bytes()[:24]
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise AssertionError(f"{path} is not a PNG file")
    return struct.unpack(">II", head[16:24])


class PictureTests(unittest.TestCase):
    def test_every_shot_is_a_committed_png_of_the_window_size(self):
        for name, _, height in screenshots.SHOTS:
            path = ROOT / "docs" / "screenshots" / name
            self.assertTrue(path.exists(), name)
            self.assertEqual(png_size(path), (1280, height), name)

    def test_readme_shows_every_shot_and_nothing_missing(self):
        shown = set(re.findall(r"\]\(docs/screenshots/([\w.]+)\)", README))
        self.assertEqual(shown, {name for name, _, _ in screenshots.SHOTS})

    def test_readme_has_problem_and_architecture_with_a_diagram(self):
        self.assertIn("\n## Problem\n", README)
        architecture = README.split("\n## Architecture\n", 1)[1].split("\n## ", 1)[0]
        self.assertIn("```mermaid", architecture)

    def test_a_free_port_is_a_port(self):
        self.assertTrue(1 <= screenshots.free_port() <= 65535)


class PageTests(unittest.TestCase):
    """The script loads the real sales sample; every page it takes must work on it."""

    def test_every_shot_page_works_on_the_real_sales(self):
        try:
            from stockplan.web import create_app
        except ImportError:
            self.skipTest("Flask is not installed")
        with tempfile.TemporaryDirectory() as folder:
            client = create_app(Path(folder) / "stock.db").test_client()
            self.assertEqual(client.post("/sample/real").status_code, 302)
            for name, page, _ in screenshots.SHOTS:
                answer = client.get(page)
                self.assertEqual(answer.status_code, 200, page)
                self.assertNotIn("That did not work", answer.text, page)

    def test_orders_needs_stock_so_it_is_not_shot(self):
        """The real sample has no stock.csv, which is why Orders is not in the README."""
        try:
            from stockplan.web import create_app
        except ImportError:
            self.skipTest("Flask is not installed")
        with tempfile.TemporaryDirectory() as folder:
            client = create_app(Path(folder) / "stock.db").test_client()
            client.post("/sample/real")
            self.assertIn("no stock on hand", client.get("/orders").text)
        self.assertNotIn("/orders", [page for _, page, _ in screenshots.SHOTS])


if __name__ == "__main__":
    unittest.main()
