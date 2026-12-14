"""One look for all five graphics: a pixel canvas, a fixed palette (colorblind-checked blue and orange) and a header."""
from __future__ import annotations

import hashlib
import io
from dataclasses import dataclass, field
from datetime import date

import matplotlib

matplotlib.use("Agg")
from matplotlib.backends.backend_agg import FigureCanvasAgg   # noqa: E402
from matplotlib.figure import Figure          # noqa: E402
from matplotlib.patches import Rectangle      # noqa: E402
from matplotlib.text import Text              # noqa: E402

INK, MUTED, SURFACE = "#191919", "#666666", "#ffffff"
BLUE, ORANGE = "#257de0", "#f47230"
BLUE_TINT, ORANGE_TINT, ZEBRA, RULE = "#e3f0fd", "#fdeadf", "#f4f4f4", "#d9d9d9"
SOURCE = "Data: CollegeBasketballData.com"
DPI = 100
HEADER_H = 110


@dataclass
class Image:
    png: bytes
    texts: list[str]                                    # every string drawn, so tests can check the numbers against the rows
    lines: list[list[float]] = field(default_factory=list)   # y values of the plotted points (standouts)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.png).hexdigest()


def day_label(d: str | date) -> str:
    d = date.fromisoformat(d[:10]) if isinstance(d, str) else d
    return f"{d:%a} {d:%b} {d.day}"


def clock(tipoff_local: str | None, tbd: bool = False) -> str:
    if tbd or not tipoff_local:
        return "TBD"
    h, m = int(tipoff_local[11:13]), tipoff_local[14:16]
    return f"{h % 12 or 12}:{m} {'PM' if h >= 12 else 'AM'}"


def ranked(row: dict, side: str) -> str:
    rank = row.get(f"{side}_ap_rank")
    return f"No. {rank} {row[f'{side}_team']}" if rank else row[f"{side}_team"]


class Canvas:
    """Pixel coordinates with y running down from the top."""

    def __init__(self, width: int, height: int, title: str, as_of: date):
        self.width, self.height = width, height
        self.fig = Figure(figsize=(width / DPI, height / DPI), dpi=DPI, facecolor=SURFACE)
        FigureCanvasAgg(self.fig)
        self.ax = self.fig.add_axes((0, 0, 1, 1))
        self.ax.set_xlim(0, width)
        self.ax.set_ylim(height, 0)
        self.ax.axis("off")
        self.text(32, 44, title, 34, weight="bold", max_width=width - 64)
        self.text(32, 82, f"As of {as_of:%b} {as_of.day}, {as_of.year}  ·  {SOURCE}", 18, color=MUTED)

    def text(self, x, y, s, size, *, color=INK, weight="normal", ha="left", max_width=None):
        t = self.ax.text(x, y, s, fontsize=size * 72 / DPI, color=color, fontweight=weight, ha=ha, va="center", parse_math=False)
        if max_width:                                    # shrink to fit rather than run into a neighbour
            w = t.get_window_extent(self.fig.canvas.get_renderer()).width
            if w > max_width:
                t.set_fontsize(t.get_fontsize() * max_width / w)
        return t

    def rect(self, x, y, w, h, color, edge=None):
        self.ax.add_patch(Rectangle((x, y), w, h, facecolor=color, edgecolor=edge or color, linewidth=1 if edge else 0))

    def rule(self, x0, x1, y, color=RULE):
        self.ax.plot([x0, x1], [y, y], color=color, linewidth=1)

    def image(self) -> Image:
        buf = io.BytesIO()
        self.fig.savefig(buf, format="png", dpi=DPI, metadata={"Software": None})
        texts = [t.get_text() for t in self.fig.findobj(Text) if t.get_text()]
        lines = [[float(v) for v in ln.get_ydata()] for ax in self.fig.axes for ln in ax.lines if ln.get_gid() == "points"]
        return Image(buf.getvalue(), texts, lines)


def table(c: Canvas, x: int, y: int, columns: list[tuple[str, int, str]], rows: list[list], row_h: int, *, highlight: int | None = None):
    """columns: (header, width, 'left'|'right'). A cell is a string, or (first line, second line)."""
    total = sum(w for _, w, _ in columns)
    lefts = [x + sum(w for _, w, _ in columns[:i]) for i in range(len(columns))]
    for r in range(len(rows)):
        if r % 2:
            c.rect(x, y + 34 + r * row_h, total, row_h, ZEBRA)
    if highlight is not None:
        c.rect(lefts[highlight], y, columns[highlight][1], 34 + row_h * len(rows), BLUE_TINT)
    for (head, w, align), left in zip(columns, lefts):
        right = align == "right"
        c.text(left + w - 10 if right else left + 10, y + 17, head, 17, color=MUTED, weight="bold",
               ha="right" if right else "left", max_width=w - 16)
    c.rule(x, x + total, y + 34, INK)
    for r, cells in enumerate(rows):
        mid = y + 34 + r * row_h + row_h / 2
        for i, ((_, w, align), left) in enumerate(zip(columns, lefts)):
            right = align == "right"
            at, ha = (left + w - 10, "right") if right else (left + 10, "left")
            weight = "bold" if i == highlight else "normal"
            cell = cells[i]
            if isinstance(cell, tuple):
                c.text(at, mid - 12, cell[0], 20, weight="bold", ha=ha, max_width=w - 16)
                c.text(at, mid + 13, cell[1], 18, color=MUTED, ha=ha, max_width=w - 16)
            else:
                c.text(at, mid, cell, 20, weight=weight, ha=ha, max_width=w - 16)
