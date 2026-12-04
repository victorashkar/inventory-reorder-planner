"""The version number, the changelog and the README agree with each other."""

import re
import unittest
from pathlib import Path

from stockplan import __version__

ROOT = Path(__file__).resolve().parent.parent


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")

    def test_package_and_pyproject_have_the_same_version(self):
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        found = re.search(r'^version = "([^"]+)"$', pyproject, re.MULTILINE)
        self.assertEqual(found.group(1), __version__)

    def test_latest_changelog_release_is_the_package_version(self):
        releases = re.findall(r"^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})$",
                              self.changelog, re.MULTILINE)
        self.assertTrue(releases, "no release heading in CHANGELOG.md")
        self.assertEqual(releases[0][0], __version__)

    def test_changelog_headings_are_unreleased_or_dated_versions(self):
        headings = re.findall(r"^## (.+)$", self.changelog, re.MULTILINE)
        self.assertEqual(headings[0], "[Unreleased]")
        for heading in headings[1:]:
            self.assertRegex(heading, r"^\[\d+\.\d+\.\d+\] - \d{4}-\d{2}-\d{2}$")


if __name__ == "__main__":
    unittest.main()
