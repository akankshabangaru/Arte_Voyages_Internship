# Project Overview

Kenexoft AI/ML internship project. Two specific use cases, built separately, and one common use case built on top of them. Public and synthetic data only.
Last updated: 7 December 2026.

## 1. The use cases

| | UC 2.2 Inquiry Extractor (EN / FR / DE) | UC 2.1 Hotel Rate Prediction (first version) | Common Use Case: Special Occasion Journey Planner (C2) |
|---|---|---|---|
| What it does | Turns a travel enquiry (English, French, German) into a checked client profile | Gives a reference nightly rate (EUR) and a price range for a hotel booking | Finds the occasion in an enquiry (birthday, anniversary...) and drafts matching experiences for the travel manager to review |
| Code | `src/uc2_extractor/` | `src/uc21_rates/` | `src/common_occasion/` |
| Data | MASSIVE, Taskmaster-2 (both CC BY 4.0), 900 synthetic enquiries | Hotel Booking Demand (CC BY 4.0) | Uses UC 2.2's output; its own experience list |
| Results | `docs/uc2_results.md` | `docs/uc21_results.md` | `docs/common_occasion_planner.md` |
| Status | built | first version complete | done (all 8 steps) |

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
python app/common_occasion_demo.py (http://localhost:8005, special occasion planner and review)
```

Diagrams: `python docs/diagrams/make_use_cases.py` and `python docs/diagrams/make_shared_platform.py`.

## 3. UC 2.2 Inquiry Extractor

- Rules and word lists for every field, a multilingual date parser, flags for missing or unclear values.
- Two trained CRF taggers: v1 on public data, v2 also on synthetic enquiries (all 15 labels, 3 languages).
- Modes on the extractor page: rules only, rules + trained tagger (CRF v2) and rules + transformer (shown when its model files are installed). The API also keeps the older modes.
- Real number (held-out set 1, rules only, scored once): F1 en 0.81 / fr 0.88 / de 0.86.
- All later results on the gold set and held-out set 1 are optimistic. Adding the taggers did not reduce errors (held-out set 1: rules 74, rules + v2 76 field errors).
- December 2026: trip dates across months ("from March to May", "28 March to 6 April" next to a birthday date) and missed occasion wordings ("noces de perle", "aura 18 ans"). Gold set unchanged; checked on 22 new example sentences (new examples, not blind): trip start 9 -> 18, trip end 13 -> 22, occasion 14 -> 22 of 22. Held-out set 1 was not used.
- Profile format frozen as schema 1.0 (`docs/uc2_profile_schema_1.0.json`); API Dockerfile; test workflow for GitHub; PostgreSQL design note (not built).
- XLM-RoBERTa transformer tagger, trained on a CPU (3 epochs): dev span F1 0.845, about the same as CRF tagger v2 (0.849). Optional mode "rules + transformer" in the API and on the extractor page. On the seen sets (optimistic) it did not add errors: held-out set 1 rules 73, rules + v2 75, rules + transformer 69 field errors.

## 4. UC 2.1 Hotel Rate Prediction

- Trained on 2015-2016 arrivals, tested once on a locked 2017 set (24,500 bookings).
- MAE: gradient boosting 21.14 EUR, baseline 24.76 EUR, Ridge 25.15 EUR.
- 10-90% price range, calibrated with conformalized quantile regression: held 71.0% of 2017 rates (target 80%).
- "Why this price?" what-if shows how each input moves a prediction.
- European data from two Portuguese hotels: this proves the method, not South Asian luxury prices.
- Follow-up tests on the 2016 validation slice only (not the 2017 test set): booking-pace signals (MAE 19.01 against 18.96 EUR) and a price-level adjustment between years (23.73 EUR) did not help, so the model is unchanged.
- The first version is complete. Used by the occasion planner for its price guide.

## 5. Common Use Case: Special Occasion Journey Planner (C2)

- Built on UC 2.2: reads the occasion, destinations, dates and travellers from the extractor's output.
- Works out the milestone (50th birthday, 25th anniversary), who the occasion is for, its date and whether it falls during the trip.
- Suggests experiences where the client is going, with the reasons for each, quoting the enquiry. Adults-only experiences are left out when children travel.
- Always a draft for the travel manager. The occasion can be set by hand, because UC 2.2 misses many occasions (real recall for the occasion field: 0.40).
- Demo and review page on port 8005; API endpoint POST /occasion/plan.
- Synthetic test set (36 enquiries), scored once, not blind: occasion found P 1.00 / R 0.88 / F1 0.94; milestone 0.93, date 0.77, who 0.73, timing 0.43 (the weakest part).
- After that scoring, timing and "who" were improved ("we'll celebrate it in Goa", a proposal or surprise on the trip, family reunion, Christmas and New Year inside the trip dates; "I", "his/her", girlfriend, Freundin). Checked only on 38 new example sentences (new examples, not blind, optimistic): timing 15 -> 36 of 38, who 28 -> 36 of 38. The frozen test set was not scored again.
- Uses UC 2.1 too: suggestions linked to a hotel stay show a rough nightly rate and range in EUR, built from the enquiry, with the defaults listed. The model learned from two Portuguese hotels, so it is a guide, not a quote; without the model files it says "price not available".
- All 8 steps are done. Details, limits and open items: `docs/common_occasion_planner.md`.

## 6. Open items

See `docs/roadmap.md`. Main ones:
- Held-out set 2 from colleagues, scored once.
- Label checks, native French/German check, second annotator.
- Demand (booking-pace) signals for hotel rates; price-level drift between years.
- Kenexoft's own data and real budget bands (current bands are placeholders).
- Common use case: a blind check on enquiries written by colleagues; Kenexoft hotel rates for the price guide.
