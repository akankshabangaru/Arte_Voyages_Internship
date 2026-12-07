"""Two follow-up experiments for the rate model, on the 2016 validation slice only.

    python -m src.uc21_rates.experiments

The locked 2017 test set is never loaded here: rows are cut to arrivals in 2015-2016 before
anything else, and the run stops if a 2017 row gets through. Every model is fitted on arrivals
before 2016-09-01 and checked on 2016-09-01..2016-12-31, the same validation slice that was used
to choose the settings in train.py (so these are validation numbers, not test numbers).

1. Booking pace (demand): how many bookings the hotel already held for the same arrival date at
   the moment this booking was made. It uses only what was known on the booking date: bookings
   made on or before that day, minus those already cancelled by then (reservation_status_date).
   Cancelled bookings are counted while they were still on the books.
2. Price drift between years: the model has no year input, so it predicts a mix of 2015 and 2016
   price levels. Here the rates are divided by a per-hotel price index (2015 = 1, 2016 = the ratio
   of median rates in July-August 2016 and July-August 2015, the only months seen in both years
   before the validation slice), the model learns on that common level, and its predictions are
   multiplied back by the latest index.

The served model (models/uc21_rates/) is not changed by this script. The result is written to
models/uc21_rates/experiments.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from . import data as D
from .metrics import coverage, mae
from .models import CATEGORICAL, NUMERIC, make_hgb

OUT = D.MODEL_DIR / "experiments.json"
HGB_PARAMS = {"learning_rate": 0.05, "max_leaf_nodes": 15, "max_iter": 100}   # chosen in train.py (metrics.json)
PACE = "on_books_same_day"
INDEX_MONTHS = (7, 8)       # July-August: the only months in both 2015 and 2016 before the validation slice


def only_training_years(raw: pd.DataFrame) -> pd.DataFrame:
    """Keep arrivals in 2015-2016 only. The 2017 test rows are dropped before any other step."""
    out = raw[raw["arrival_date_year"].isin(D.TRAIN_YEARS)].copy()
    if (out["arrival_date_year"] >= D.TEST_YEAR).any():
        raise RuntimeError("a 2017 row reached the experiment")
    return out


def booking_pace(prepared: pd.DataFrame) -> pd.Series:
    """For each booking: bookings on the books for the same hotel and arrival date on its booking date.

    Counts rows (cancelled ones included) booked on or before that day, minus rows already cancelled
    before that day. The booking itself is counted.
    """
    booked = prepared["arrival_date"] - pd.to_timedelta(prepared["lead_time"], unit="D")
    cancelled_on = pd.to_datetime(prepared["reservation_status_date"]).where(prepared["is_canceled"] == 1)
    out = pd.Series(0, index=prepared.index, dtype=int)
    for _, idx in prepared.groupby(["hotel", "arrival_date"]).groups.items():
        b = booked.loc[idx].to_numpy(dtype="datetime64[ns]")
        c = cancelled_on.loc[idx].dropna().to_numpy(dtype="datetime64[ns]")
        b_sorted, c_sorted = np.sort(b), np.sort(c)
        made = np.searchsorted(b_sorted, b, side="right")
        gone = np.searchsorted(c_sorted, b, side="left")        # cancelled strictly before the booking day
        out.loc[idx] = made - gone
    return out


def _fit_predict(fit: pd.DataFrame, valid: pd.DataFrame, cats: list[str], nums: list[str],
                 target_fit: pd.Series) -> dict:
    import src.uc21_rates.models as M
    old = (M.CATEGORICAL, M.NUMERIC)
    M.CATEGORICAL, M.NUMERIC = cats, nums                    # make_hgb reads the column lists
    try:
        cols = cats + nums
        point = make_hgb(HGB_PARAMS).fit(fit[cols], target_fit).predict(valid[cols])
        q10 = make_hgb(HGB_PARAMS, "quantile", 0.1).fit(fit[cols], target_fit).predict(valid[cols])
        q90 = make_hgb(HGB_PARAMS, "quantile", 0.9).fit(fit[cols], target_fit).predict(valid[cols])
    finally:
        M.CATEGORICAL, M.NUMERIC = old
    return {"point": point, "low": np.minimum(q10, q90), "high": np.maximum(q10, q90)}


def _report(y: pd.Series, p: dict, hotel: pd.Series) -> dict:
    out = {"mae": round(mae(y, p["point"]), 2),
           "mean_error": round(float(np.mean(y - p["point"])), 2),       # > 0: predictions too low
           "range_coverage": round(coverage(y, p["low"], p["high"]), 3)}
    out["mae_by_hotel"] = {h: round(mae(y[hotel == h], p["point"][(hotel == h).to_numpy()]), 2)
                           for h in sorted(hotel.unique())}
    return out


def price_index(fit: pd.DataFrame) -> dict[str, dict[int, float]]:
    """Per hotel: {2015: 1.0, 2016: median adr Jul-Aug 2016 / median adr Jul-Aug 2015} (fit rows only)."""
    out = {}
    for hotel, rows in fit.groupby("hotel"):
        months = rows[rows["arrival_month"].isin(INDEX_MONTHS)]
        year = months["arrival_date"].dt.year
        ratio = float(months.loc[year == 2016, D.TARGET].median() / months.loc[year == 2015, D.TARGET].median())
        out[hotel] = {2015: 1.0, 2016: round(ratio, 4)}
    return out


def run(raw: pd.DataFrame) -> dict:
    prepared = D.prepare(only_training_years(raw))
    prepared[PACE] = booking_pace(prepared)
    cleaned, _ = D.clean(prepared)
    fit, valid = D.validation_split(cleaned)
    y = valid[D.TARGET]
    result = {"what": "validation slice only (fit on arrivals before 2016-09-01, check 2016-09-01..2016-12-31); "
                      "the 2017 test set is not used",
              "fit_rows": int(len(fit)), "valid_rows": int(len(valid)), "hgb_params": HGB_PARAMS}

    base = _fit_predict(fit, valid, CATEGORICAL, NUMERIC, fit[D.TARGET])
    result["current_features"] = _report(y, base, valid["hotel"])

    pace = _fit_predict(fit, valid, CATEGORICAL, NUMERIC + [PACE], fit[D.TARGET])
    result["with_booking_pace"] = _report(y, pace, valid["hotel"])
    result["booking_pace_summary"] = {"median": float(cleaned[PACE].median()), "max": int(cleaned[PACE].max())}

    index = price_index(fit)
    level = lambda rows: np.array([index[h][d.year] for h, d in zip(rows["hotel"], rows["arrival_date"])])  # noqa: E731
    adjusted = _fit_predict(fit, valid, CATEGORICAL, NUMERIC, fit[D.TARGET] / level(fit))
    latest = level(valid)                                     # validation rows are all 2016
    adjusted = {k: v * latest for k, v in adjusted.items()}
    result["price_index"] = index
    result["with_price_level_adjustment"] = _report(y, adjusted, valid["hotel"])
    return result


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    result = run(D.load_raw())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items()}, indent=2))
    print(f"saved {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
