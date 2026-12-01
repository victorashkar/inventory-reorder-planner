"""Line charts drawn as SVG on the server. Colors come from the style sheet."""

import math
from dataclasses import dataclass
from typing import Optional

from markupsafe import Markup, escape

WIDTH, HEIGHT = 760, 240
LEFT, RIGHT, TOP, BOTTOM = 56, 16, 12, 28


@dataclass(frozen=True)
class Series:
    name: str
    values: list            # one number per x label; None leaves a gap
    style: str = "series1"  # class in the style sheet


def nice_top(value: float) -> float:
    """The smallest of 1, 2, 5 x a power of ten that is not below value."""
    if value <= 0:
        return 1.0
    power = 10.0 ** math.floor(math.log10(value))
    return next(step * power for step in (1, 2, 5, 10) if step * power >= value * (1 - 1e-9))


class Scale:
    """Where a value (from 0 to top) and a position go on the drawing."""

    def __init__(self, count: int, top: float):
        self.count, self.top = count, top

    def x(self, index: float) -> float:
        return LEFT + (WIDTH - LEFT - RIGHT) * (index / max(1, self.count - 1))

    def y(self, value: float) -> float:
        return HEIGHT - BOTTOM - (HEIGHT - TOP - BOTTOM) * value / self.top


def _path(values: list, scale: Scale) -> str:
    """A zero-length stroke ("h0") makes a value without neighbors visible as a dot."""
    parts, pen_down = [], False
    for index, value in enumerate(values):
        if value is not None:
            parts.append(f"{'L' if pen_down else 'M'}{scale.x(index):.1f} {scale.y(value):.1f}")
            if not pen_down and (index + 1 == len(values) or values[index + 1] is None):
                parts.append("h0")
        pen_down = value is not None
    return " ".join(parts)


def line_chart(title: str, labels: list, series: list, level: Optional[tuple] = None) -> Markup:
    """Lines over the same labels; `level` = (name, value) adds a dashed line.

    Moving the pointer over the chart shows the label and every value there.
    """
    numbers = [v for line in series for v in line.values if v is not None]
    if not numbers:
        return Markup('<p class="note">There is nothing to draw.</p>')
    scale = Scale(len(labels), nice_top(max(numbers + ([level[1]] if level else []))))
    parts = [f'<svg class="chart" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" '
             f'aria-label="{escape(title)}">']
    for share in (0, 0.5, 1):
        y = scale.y(scale.top * share)
        parts.append(f'<line class="grid" x1="{LEFT}" x2="{WIDTH - RIGHT}" y1="{y:.1f}" '
                     f'y2="{y:.1f}"/><text x="{LEFT - 8}" y="{y + 4:.1f}" '
                     f'text-anchor="end">{scale.top * share:,g}</text>')
    if level:
        y = scale.y(level[1])
        parts.append(f'<line class="level" x1="{LEFT}" x2="{WIDTH - RIGHT}" y1="{y:.1f}" '
                     f'y2="{y:.1f}"/><text x="{WIDTH - RIGHT}" y="{y - 4:.1f}" '
                     f'text-anchor="end">{escape(level[0])}: {level[1]:,.1f}</text>')
    for line in series:
        parts.append(f'<path class="{line.style}" d="{_path(line.values, scale)}"/>')
    parts.append(_hover(labels, series, scale))
    for index, anchor in ((0, "start"), (len(labels) - 1, "end")):
        parts.append(f'<text x="{scale.x(index):.1f}" y="{HEIGHT - 8}" '
                     f'text-anchor="{anchor}">{escape(labels[index])}</text>')
    parts.append("</svg>")
    return Markup(f"<figure><figcaption>{escape(title)}</figcaption>"
                  f"{_legend(series)}{''.join(parts)}</figure>")


def _hover(labels: list, series: list, scale: Scale) -> str:
    """Invisible columns, one per label, each with the values as its tooltip."""
    width = (WIDTH - LEFT - RIGHT) / max(1, len(labels) - 1)
    columns = []
    for index, label in enumerate(labels):
        values = "; ".join(f"{line.name} {line.values[index]:,.1f}" for line in series
                           if line.values[index] is not None)
        columns.append(f'<rect class="hover" x="{scale.x(index) - width / 2:.1f}" y="{TOP}" '
                       f'width="{width:.1f}" height="{HEIGHT - TOP - BOTTOM}">'
                       f"<title>{escape(label)}: {escape(values)}</title></rect>")
    return "".join(columns)


def _legend(series: list) -> str:
    if len(series) < 2:
        return ""
    return '<p class="legend">' + "".join(
        f'<span><svg width="20" height="8"><path class="{line.style}" d="M0 4 L20 4"/></svg> '
        f"{escape(line.name)}</span>" for line in series) + "</p>"
