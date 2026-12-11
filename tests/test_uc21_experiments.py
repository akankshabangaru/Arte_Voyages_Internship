"""Tests for the hotel rate follow-up experiments (booking pace, price level). No 2017 row is ever used."""

from pathlib import Path

import pandas as pd

from src.uc21_rates import experiments as X


def raw_rows(rows):
    base = {"hotel": "City Hotel", "arrival_date_year": 2016, "arrival_date_month": "March",
            "arrival_date_day_of_month": 10, "arrival_date_week_number": 11, "lead_time": 10,
            "stays_in_weekend_nights": 1, "stays_in_week_nights": 2, "adults": 2, "children": 0, "babies": 0,
            "meal": "BB", "is_canceled": 0, "reservation_status_date": "2016-03-13", "adr": 100.0}
    return pd.DataFrame([{**base, **r} for r in rows])


def test_2017_rows_are_dropped_first():
    raw = raw_rows([{}, {"arrival_date_year": 2017}])
    assert X.only_training_years(raw)["arrival_date_year"].tolist() == [2016]


def test_booking_pace_uses_only_what_was_known_on_the_booking_day():
    # same hotel and arrival day (10 March 2016); booked 20, 10 and 5 days ahead
    raw = raw_rows([
        {"lead_time": 20},                                                       # booked 19 Feb
        {"lead_time": 10, "is_canceled": 1, "reservation_status_date": "2016-03-02"},  # booked 29 Feb, cancelled 2 Mar
        {"lead_time": 5},                                                        # booked 5 Mar
        {"lead_time": 15, "is_canceled": 1, "reservation_status_date": "2016-03-01"},  # booked 24 Feb, cancelled 1 Mar
        {"lead_time": 5, "hotel": "Resort Hotel"},                               # other hotel: never counted
    ])
    prepared = X.D.prepare(raw)
    pace = X.booking_pace(prepared).tolist()
    # row 0 (19 Feb): only itself
    assert pace[0] == 1
    # row 3 (24 Feb): rows 0 and 3 are on the books; row 1 is booked later
    assert pace[3] == 2
    # row 1 (29 Feb): rows 0, 1, 3 booked by then, none cancelled yet (later cancellations still count)
    assert pace[1] == 3
    # row 2 (5 Mar): rows 0-3 booked; rows 1 and 3 cancelled before 5 Mar
    assert pace[2] == 2
    assert pace[4] == 1


def test_price_index_uses_july_august_of_both_years():
    rows = []
    for year, adr in ((2015, 100.0), (2016, 120.0)):
        for month in (7, 8):
            rows.append({"hotel": "City Hotel", "arrival_month": month, "arrival_date": pd.Timestamp(year, month, 1),
                         "adr": adr})
    rows.append({"hotel": "City Hotel", "arrival_month": 3, "arrival_date": pd.Timestamp(2016, 3, 1), "adr": 999.0})
    idx = X.price_index(pd.DataFrame(rows))
    assert idx == {"City Hotel": {2015: 1.0, 2016: 1.2}}


def test_experiment_code_never_reads_the_test_lock():
    src = Path(X.__file__).read_text(encoding="utf-8")
    assert "test_lock" not in src and "split(" not in src.replace("validation_split(", "")
