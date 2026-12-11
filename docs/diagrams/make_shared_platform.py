"""Draw docs/diagrams/shared_platform_diagram.png: what the three tools share.

Run from the project root:
    python docs/diagrams/make_shared_platform.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

OUT = Path(__file__).with_name("shared_platform_diagram.png")
GREY, BLUE, GREEN, PURPLE, ORANGE = "#eeeeee", "#dbe8ff", "#d7f0dc", "#ece6f7", "#fde7c8"

BASE = [
    ("Data & licences", ["public datasets only, CC BY 4.0", "attribution in NOTICE", "data and models never in git",
                         "SHA-256 of every download"], GREY),
    ("Honest evaluation", ["locked test sets, scored once", "'real' vs 'optimistic' labels", "no tuning on test data",
                           "datasheets + model cards"], ORANGE),
    ("Engineering", ["Python 3.12, scikit-learn", "880+ automated tests", "small commits, reviewed pushes",
                     "runs on one laptop"], BLUE),
]
CORE = ("Shared Python code", ["src/uc2_extractor  (rules + trained taggers)",
                               "src/uc21_rates  (rate models + what-if)",
                               "src/common_occasion  (occasion planner, uses both)"], GREEN)
APPS = [
    ("Local API  (8001)", ["/extract, /extract/batch", "/rates/predict, /rates/options", "/occasion/plan"]),
    ("Extractor demo  (8000)", ["highlighted text, review", "& correct, CSV/JSON"]),
    ("Occasion planner  (8005)", ["suggestions, review", "price guide"]),
    ("Rate demo  (8003)", ["range, seasonality", "Why this price?"]),
]
HOME = ("Home page  (8004)", ["links all tools, live status", "numbers read from results files"])


def box(ax, x, y, w, h, title, lines, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=color, ec="#1f4e8c", lw=1.6))
    ax.text(x + w / 2, y + h - 0.18, title, ha="center", va="top", fontsize=12.5, weight="bold", color="#10305a")
    ax.text(x + w / 2, y + h - 0.6, "\n".join(lines), ha="center", va="top", fontsize=9.8, linespacing=1.4)


def arrow(ax, x1, y1, x2, y2):
    ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", lw=1.8, color="#1f4e8c"))


fig, ax = plt.subplots(figsize=(19, 10.5))
ax.set_xlim(0, 19)
ax.set_ylim(0, 10.5)
ax.axis("off")
ax.text(9.5, 10.1, "Shared platform used by the three tools", ha="center", fontsize=19, weight="bold")

for i, (title, lines, color) in enumerate(BASE):
    x = 0.4 + i * 6.4
    box(ax, x, 7.0, 5.4, 2.6, title, lines, color)
    arrow(ax, x + 2.7, 6.95, 9.5 + (i - 1) * 2.0, 5.85)

box(ax, 5.8, 4.0, 7.4, 1.8, *CORE)
for i, (title, lines) in enumerate(APPS):
    x = 0.4 + i * 4.6
    box(ax, x, 1.0, 4.2, 1.9, title, lines, PURPLE)
    arrow(ax, 9.5, 3.95, x + 2.1, 2.95)

box(ax, 13.6, 4.0, 5.0, 1.8, HOME[0], HOME[1], "#ffffff")
ax.text(9.5, 0.35, "The API and the demo pages all run the same code, so each tool behaves the same everywhere.",
        ha="center", fontsize=11, color="#555")
fig.savefig(OUT, dpi=150, bbox_inches="tight", facecolor="white")
print(f"saved {OUT}")
