"""Draw docs/diagrams/use_cases_diagram.png: the steps of the two specific use cases and the common one.

Run from the project root:
    python docs/diagrams/make_use_cases.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

OUT = Path(__file__).with_name("use_cases_diagram.png")
GREY, BLUE, GREEN, PURPLE, ORANGE = "#eeeeee", "#dbe8ff", "#d7f0dc", "#ece6f7", "#fde7c8"

UC22 = [
    ("1. Data", ["MASSIVE (CC BY 4.0)", "Taskmaster-2 (CC BY 4.0)", "900 synthetic enquiries", "test sets kept out"], GREY),
    ("2. Rules", ["regex + word lists", "date / number / currency", "normalisers, flags", "language detection"], BLUE),
    ("3. Trained taggers", ["CRF v1: public data", "CRF v2: + synthetic", "15 labels x 3 languages", "span-to-label classifier"], GREEN),
    ("4. Profile", ["validated JSON schema", "evidence for each value", "rule / crf / model tags", "missing & unclear flags"], PURPLE),
    ("5. Evaluation", ["held-out 1 (real): F1", "en 0.81 / fr 0.88 / de 0.86", "old vs new tagger", "later runs optimistic"], ORANGE),
]
UC21 = [
    ("1. Data", ["Hotel Booking Demand", "(CC BY 4.0), 119,390 rows", "73,280 after cleaning", "booking-time features only"], GREY),
    ("2. Time split", ["train 2015-2016", "test 2017, locked", "SHA-256 fingerprint", "scored once"], BLUE),
    ("3. Models", ["median baseline", "Ridge", "gradient boosting", "10% / 90% quantiles"], GREEN),
    ("4. Results", ["MAE 21.14 vs 24.76 EUR", "(boosting vs baseline)", "calibrated range (CQR)", "held 71.0% of 2017"], ORANGE),
    ("5. Explain + demo", ["rate + price range", "12-month seasonality", "Why this price? what-if", "top drivers"], PURPLE),
]
COMMON = [
    ("1. Input from UC 2.2", ["client profile", "occasion, places, dates", "travellers, interests", "evidence for each value"], GREY),
    ("2. Occasion details", ["milestone (50th, 25th)", "who it is for", "date of the occasion", "during the trip? which day"], BLUE),
    ("3. Experience list", ["checked format", "labels from UC 2.2", "ideas for every", "destination and occasion"], GREEN),
    ("4. Match + rank", ["occasion + place", "fixed points, not tuned", "reasons quote the enquiry", "draft for travel manager"], PURPLE),
    ("5. Review, price, results", ["review page + API", "price guide from UC 2.1", "test, scored once: F1 0.94",
                                   "timing 0.43 (improved later)"], ORANGE),
]


def box(ax, x, y, w, h, title, lines, color):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=color, ec="#1f4e8c", lw=1.6))
    ax.text(x + w / 2, y + h - 0.18, title, ha="center", va="top", fontsize=12.5, weight="bold", color="#10305a")
    ax.text(x + w / 2, y + h - 0.6, "\n".join(lines), ha="center", va="top", fontsize=9.6, linespacing=1.4)


def row(ax, top, label, steps):
    ax.text(0.2, top, label, fontsize=15, weight="bold", color="#10305a")
    x, w, h, gap = 0.2, 3.6, 2.2, 0.55
    y = top - 0.4 - h
    for i, (title, lines, color) in enumerate(steps):
        box(ax, x, y, w, h, title, lines, color)
        if i:
            ax.annotate("", xy=(x - 0.03, y + h / 2), xytext=(x - gap + 0.03, y + h / 2),
                        arrowprops=dict(arrowstyle="-|>", lw=1.8, color="#1f4e8c"))
        x += w + gap


fig, ax = plt.subplots(figsize=(21, 12))
ax.set_xlim(0, 21)
ax.set_ylim(0, 12)
ax.axis("off")
ax.text(10.5, 11.7, "Kenexoft AI/ML: two specific use cases and one common use case", ha="center", fontsize=19, weight="bold")
row(ax, 10.9, "UC 2.2  Inquiry Extractor (EN / FR / DE)", UC22)
row(ax, 7.4, "UC 2.1  Hotel Rate Prediction (first version)", UC21)
row(ax, 3.9, "Common Use Case  Special Occasion Journey Planner (C2), built on UC 2.2 and UC 2.1, all 8 steps done", COMMON)
ax.text(10.5, 0.2, "Public and synthetic data only, no client messages. Numbers come from the project's results files.",
        ha="center", fontsize=11, color="#555")
fig.savefig(OUT, dpi=150, bbox_inches="tight", facecolor="white")
print(f"saved {OUT}")
