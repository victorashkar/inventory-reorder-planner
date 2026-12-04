"""The 'What I learned' and 'Next steps' sections of the README quote only measured numbers."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NUMBER = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?%?")


def section(text, heading):
    start = text.index("\n## " + heading + "\n")
    end = text.find("\n## ", start + 1)
    return text[start:] if end == -1 else text[start:end]


class ReadmeLessonsTests(unittest.TestCase):
    def setUp(self):
        self.readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.learned = section(self.readme, "What I learned")
        self.next_steps = section(self.readme, "Next steps")
        results = section(self.readme, "Results")
        measured = results + (ROOT / "docs" / "RESULTS.md").read_text(encoding="utf-8")
        self.measured = set(NUMBER.findall(measured))

    def test_both_sections_have_points(self):
        self.assertGreaterEqual(self.learned.count("\n- **"), 5)
        self.assertGreaterEqual(len(re.findall(r"(?m)^\d+\. \*\*", self.next_steps)), 4)

    def test_every_measured_number_in_what_i_learned_was_measured(self):
        # Numbers with a percent sign, a decimal point or a thousands comma are results;
        # small whole numbers ("3 units", "20 products") are counts in the text.
        for number in NUMBER.findall(self.learned + self.next_steps):
            if "%" in number or "." in number or "," in number:
                self.assertIn(number, self.measured, number + " is not in the results")

    def test_hand_checked_example_numbers(self):
        # Copied by hand from the output of `python -m stockplan results`.
        for number in ["74.9%", "93.5%", "14,083", "22,264", "50.2%", "48.4%"]:
            self.assertIn(number, self.learned)

    def test_files_named_in_the_sections_exist(self):
        for path in re.findall(r"`((?:tests|docs)/[\w/.]+|[\w]+\.py)`",
                               self.learned + self.next_steps):
            candidates = [ROOT / path, ROOT / "stockplan" / path]
            self.assertTrue(any(p.exists() for p in candidates), path)

    def test_the_protection_period_test_it_points_to_exists(self):
        text = (ROOT / "tests" / "test_simulate.py").read_text(encoding="utf-8")
        self.assertIn("def test_protection_period_is_exactly_lead_plus_review", text)


if __name__ == "__main__":
    unittest.main()
