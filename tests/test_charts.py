import re
import unittest

try:
    from stockplan.web.charts import Scale, Series, line_chart, nice_top
except ImportError:
    raise unittest.SkipTest("Flask is not installed") from None


class ScaleTests(unittest.TestCase):
    def test_top_is_a_round_number_not_below_the_value(self):
        for value, top in ((0, 1), (0.3, 0.5), (1, 1), (7, 10), (19, 20), (21, 50),
                           (100, 100), (101, 200)):
            with self.subTest(value):
                self.assertAlmostEqual(nice_top(value), top)

    def test_corners(self):
        scale = Scale(11, 100)
        self.assertEqual((scale.x(0), scale.x(10)), (56, 744))
        self.assertEqual((scale.y(0), scale.y(100)), (212, 12))
        self.assertEqual(scale.y(50), 112)


class LineChartTests(unittest.TestCase):
    def test_points_are_where_the_values_say(self):
        text = line_chart("Sales", ["a", "b", "c"], [Series("units", [0, 5, 10])])
        self.assertIn('d="M56.0 212.0 L400.0 112.0 L744.0 12.0"', text)

    def test_gap_lifts_the_pen(self):
        text = line_chart("Sales", list("abcd"), [Series("units", [1, None, 1, 1])])
        path = re.search(r'class="series1" d="([^"]+)"', text).group(1)
        self.assertEqual([part[0] for part in re.findall(r"[ML][\d.]+", path)], ["M", "M", "L"])

    def test_legend_only_for_two_lines_or_more(self):
        one, two = Series("sales", [1, 2]), Series("forecast", [2, 3], "series2")
        self.assertNotIn("legend", line_chart("x", ["a", "b"], [one]))
        self.assertIn("legend", line_chart("x", ["a", "b"], [one, two]))

    def test_level_above_all_values_is_inside_the_drawing(self):
        text = line_chart("x", ["a", "b"], [Series("stock", [1, 2])], ("reorder", 40))
        self.assertIn("reorder: 40.0", text)
        y = float(re.search(r'class="level"[^>]*y1="([\d.]+)"', text).group(1))
        self.assertGreaterEqual(y, 12)

    def test_names_cannot_inject_markup(self):
        text = line_chart("<b>", ["<i>", "b"], [Series("<u>", [1, 2]), Series("y", [1, 2])])
        for tag in ("<b>", "<i>", "<u>"):
            self.assertNotIn(tag, text)

    def test_nothing_to_draw_and_a_single_point(self):
        self.assertIn("nothing to draw", line_chart("x", [], []))
        self.assertIn("nothing to draw", line_chart("x", ["a"], [Series("y", [None])]))
        self.assertIn("<path", line_chart("x", ["a"], [Series("y", [3])]))

    def test_value_without_neighbors_is_drawn_as_a_dot(self):
        text = line_chart("x", list("abc"), [Series("short", [None, 4, None])])
        self.assertIn('d="M400.0 52.0 h0"', text)


if __name__ == "__main__":
    unittest.main()
