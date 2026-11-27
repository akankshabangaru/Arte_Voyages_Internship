# Project Overview

Kenexoft AI/ML internship project. Two use cases, built separately, on public data only.
Last updated: 27 November 2026.

## 1. The two use cases

| | UC 2.2 Inquiry Extractor | UC 2.1 Hotel Rate Prediction |
|---|---|---|
| What it does | Turns a travel enquiry (English, French, German) into a checked client profile | Gives a reference nightly rate (EUR) and a price range for a hotel booking |
| Code | `src/uc2_extractor/` | `src/uc21_rates/` |
| Data | MASSIVE, Taskmaster-2 (both CC BY 4.0), 900 synthetic enquiries | Hotel Booking Demand (CC BY 4.0) |
| Results | `docs/uc2_results.md` | `docs/uc21_results.md` |
| Status | built | first version |

Attribution for all datasets is in `NOTICE`. Data and trained models are never stored in git.

## 2. How to run

```
.venv\Scripts\activate
python -m pytest
python app/home.py               (http://localhost:8004, links everything below)
python app/uc2_web_demo.py       (http://localhost:8000, extractor demo)
python app/uc2_api.py            (http://127.0.0.1:8001/docs, API for both use cases)
python app/uc2_demo_highlight.py (http://localhost:8002, highlighter)
python app/uc21_rate_demo.py     (http://localhost:8003, hotel rate demo)
```

Diagrams: `python docs/diagrams/make_use_cases.py` and `python docs/diagrams/make_shared_platform.py`.

## 3. UC 2.2 Inquiry Extractor

- Rules and word lists for every field, a multilingual date parser, flags for missing or unclear values.
- Two trained CRF taggers: v1 on public data, v2 also on synthetic enquiries (all 15 labels, 3 languages).
- Modes: rules only, rules + model, rules + tagger, rules + new tagger, rules + new tagger (field-selective).
- Real number (held-out set 1, rules only, scored once): F1 en 0.81 / fr 0.88 / de 0.86.
- All later results on the gold set and held-out set 1 are optimistic. Adding the taggers did not reduce errors (held-out set 1: rules 74, rules + v2 76 field errors).

## 4. UC 2.1 Hotel Rate Prediction

- Trained on 2015-2016 arrivals, tested once on a locked 2017 set (24,500 bookings).
- MAE: gradient boosting 21.14 EUR, baseline 24.76 EUR, Ridge 25.15 EUR.
- 10-90% price range, calibrated with conformalized quantile regression: held 71.0% of 2017 rates (target 80%).
- "Why this price?" what-if shows how each input moves a prediction.
- European data from two Portuguese hotels: this proves the method, not South Asian luxury prices.

## 5. Open items

See `docs/roadmap.md`. Main ones:
- Held-out set 2 from colleagues, scored once.
- Label checks, native French/German check, second annotator.
- XLM-RoBERTa tagger on Colab (waiting for approval).
- Demand (booking-pace) signals for hotel rates; price-level drift between years.
- Kenexoft's own data and real budget bands (current bands are placeholders).
