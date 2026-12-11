"""Draw one final-implementation diagram per use case:
    docs/diagrams/final_uc22_extractor.png
    docs/diagrams/final_uc21_rates.png
    docs/diagrams/final_c2_occasion.png

Run from the project root:
    python docs/diagrams/make_final_diagrams.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

HERE = Path(__file__).parent
GREY, BLUE, GREEN, PURPLE, ORANGE, YELLOW = "#eeeeee", "#dbe8ff", "#d7f0dc", "#ece6f7", "#fde7c8", "#fff6c9"
EDGE, DARK = "#1f4e8c", "#10305a"

DIAGRAMS = {
    "final_uc22_extractor.png": {
        "title": "UC 2.2  Inquiry Extractor (EN / FR / DE): final implementation",
        "flow": [
            ("Client enquiry", ["free text email", "English, French", "or German"], GREY),
            ("Rules", ["dates, numbers, money", "word lists per language", "unclear dates flagged"], BLUE),
            ("Trained taggers", ["CRF v1 (public data)", "CRF v2 (+ synthetic)", "fill only empty fields"], GREEN),
            ("Client profile", ["validated JSON, schema 1.0", "source text for each value", "missing / unclear flags"], PURPLE),
        ],
        "use": ("Where it runs", ["Demo page (port 8000): review & correct, export",
                                  "Highlighter (port 8002): shows the source text",
                                  "API (port 8001): /extract, /extract/batch",
                                  "Docker image for the API, GitHub test workflow"], YELLOW),
        "results": ("Results (real runs)", ["Held-out set 1, scored once, blind:",
                                            "F1  en 0.81  /  fr 0.88  /  de 0.86",
                                            "15 labels, 3 languages",
                                            "Public + synthetic data only"], ORANGE),
    },
    "final_uc21_rates.png": {
        "title": "UC 2.1  Hotel Rate Prediction (first version): final implementation",
        "flow": [
            ("Booking details", ["hotel, room, meal", "arrival week, nights", "guests, market segment"], GREY),
            ("Prepare", ["booking-time features only", "119,390 -> 73,280 rows", "train 2015-16, test 2017"], BLUE),
            ("Models", ["gradient boosting", "10% / 90% quantile models", "calibrated range (CQR)"], GREEN),
            ("Answer", ["nightly rate (EUR)", "likely price range", "Why this price? + seasonality"], PURPLE),
        ],
        "use": ("Where it runs", ["Rate demo (port 8003): rate, range, seasonality",
                                  "Why this price? and what-if",
                                  "API (port 8001): /rates/predict, /rates/options",
                                  "Also gives the price guide in the occasion planner"], YELLOW),
        "results": ("Results (locked 2017 test, scored once)", ["MAE 21.14 EUR (baseline 24.76, Ridge 25.15)",
                                                                "MAPE 17.9%",
                                                                "Calibrated range held 71.0% of 2017 rates",
                                                                "Top drivers: arrival week, hotel, room type"], ORANGE),
    },
    "final_c2_occasion.png": {
        "title": "Common Use Case  Special Occasion Journey Planner (C2): final implementation",
        "flow": [
            ("Enquiry -> UC 2.2", ["client profile", "occasion words found", "places, dates, travellers"], GREY),
            ("Occasion details", ["milestone (50th, 25th)", "who it is for", "date and trip day"], BLUE),
            ("Match ideas", ["51 experience ideas", "fixed points, reasons", "quote the enquiry"], GREEN),
            ("Price from UC 2.1", ["hotel-linked ideas", "rough nightly rate", "inputs and caveat shown"], PURPLE),
        ],
        "use": ("Where it runs", ["Planner + review page (port 8005)",
                                  "Travel manager approves before the client sees it",
                                  "Draft message for the client",
                                  "API (port 8001): /occasion/plan"], YELLOW),
        "results": ("Results (test set of 36, scored once)", ["Occasion found: F1 0.94 (precision 1.00)",
                                                              "Milestone 0.93, trip day 0.90",
                                                              "0 rule violations",
                                                              "All 8 planned steps built"], ORANGE),
    },
}


def box(ax, x, y, w, h, title, lines, color, size=11.5):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.08",
                                fc=color, ec=EDGE, lw=1.6))
    ax.text(x + w / 2, y + h - 0.2, title, ha="center", va="top", fontsize=size + 2, weight="bold", color=DARK)
    ax.text(x + w / 2, y + h - 0.7, "\n".join(lines), ha="center", va="top", fontsize=size, linespacing=1.5)


def draw(name: str, spec: dict) -> Path:
    fig, ax = plt.subplots(figsize=(16, 8.4))
    ax.set_xlim(0, 16)
    ax.set_ylim(0, 8.4)
    ax.axis("off")
    ax.text(8, 8.05, spec["title"], ha="center", fontsize=17, weight="bold", color=DARK)
    x, w, h, gap, y = 0.2, 3.5, 2.4, 0.5, 4.9
    for i, (title, lines, color) in enumerate(spec["flow"]):
        box(ax, x, y, w, h, title, lines, color)
        if i:
            ax.annotate("", xy=(x - 0.03, y + h / 2), xytext=(x - gap + 0.03, y + h / 2),
                        arrowprops=dict(arrowstyle="-|>", lw=2, color=EDGE))
        x += w + gap
    for (title, lines, color), bx in ((spec["use"], 0.2), (spec["results"], 8.1)):
        box(ax, bx, 0.7, 7.7, 3.4, title, lines, color, size=12)
    ax.annotate("", xy=(4.05, 4.15), xytext=(4.05, 4.85), arrowprops=dict(arrowstyle="-|>", lw=2, color=EDGE))
    ax.annotate("", xy=(11.95, 4.15), xytext=(11.95, 4.85), arrowprops=dict(arrowstyle="-|>", lw=2, color=EDGE))
    ax.text(8, 0.25, "Public and synthetic data only. Numbers come from runs recorded in the project's results files.",
            ha="center", fontsize=10.5, color="#555")
    out = HERE / name
    fig.savefig(out, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out


if __name__ == "__main__":
    for name, spec in DIAGRAMS.items():
        print(f"saved {draw(name, spec)}")
