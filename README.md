# Luxury Travel Tools

Three machine learning tools for a luxury South Asia travel business. The Inquiry Extractor and Hotel Rate Prediction are independent of each other; the Special Occasion Journey Planner is built on top of both. All data used is public or synthetic.

A step-by-step user guide for all three tools is in `Help_Guide.pdf`.

| Tool | What it does | Demo page |
|---|---|---|
| Inquiry Extractor (English, French, German) | Turns a free-text travel enquiry into a structured client profile (rules, two CRF taggers and an XLM-RoBERTa tagger) | http://localhost:8000 |
| Hotel Rate Prediction | Estimates a reference nightly hotel rate with a price range | http://localhost:8003 |
| Special Occasion Journey Planner | Finds birthdays, anniversaries and other milestones in an enquiry and drafts personal experiences for review | http://localhost:8005 |

The home page (`python app/home.py`, then http://localhost:8004) links to all three and shows whether each one is running.

## Hotel Rate Prediction

Builds a reference hotel nightly rate from historical booking data and tests whether booking-demand signals make that reference rate more accurate. It uses the public Hotel Booking Demand dataset, which covers two hotels in Portugal from 2015 to 2017.

The recorded rate (adr) is not a live quote. Results on this dataset say nothing about how the model would perform on South Asian luxury hotels.

The code (in `src/uc21_rates/`) trains a baseline, Ridge and gradient boosting on arrivals in 2015-2016 and scores them once on a locked 2017 test set, with a 10-90% price range. Results, cleaning steps and a short model card are in `docs/uc21_results.md`. The data goes in `data/uc21_rates/raw/` and the models in `models/uc21_rates/`; neither is committed.

```
python -m src.uc21_rates.train          (refuses to score the test set a second time)
python app/uc21_rate_demo.py            (then open http://localhost:8003)
```

The API below also serves the rate model at `POST /rates/predict`.

Two follow-up ideas were tested on the 2016 validation slice only (`python -m src.uc21_rates.experiments`): booking-pace (demand) signals and a price-level adjustment between years. Neither helped, so the saved model is unchanged; see section 11 of `docs/uc21_results.md`.

## Inquiry Extractor (English, French, German)

Pulls key details out of travel inquiries written in English, French or German: destination, dates or duration, travellers, budget, accommodation preferences, flight requirements and special requests. It shows the text that supports each value and flags information that is missing or unclear.

The base layer is rule-based. It returns a validated JSON profile with the fields destination, dates or duration, travellers, budget (band plus original amount and currency), accommodation, flights, interests, dietary needs, occasion, special requests and language. Fields that are not found stay empty, and missing or ambiguous details are flagged.

It is evaluated on a small synthetic gold set written for this project (60 enquiries, 20 per language). Results and limits are in `docs/uc2_results.md`. The labelling rules are in `docs/uc2_labelling_guide.md`. The budget bands in `src/uc2_extractor/budget_bands.toml` are placeholders.

A trained slot tagger (a CRF) can now fill fields the rules leave empty. The first tagger is trained on the public MASSIVE and Taskmaster-2 datasets and knows nine labels in English and only dates in French and German. A second tagger also learned from 900 synthetic enquiries written by our generator, so it knows all fields in all three languages (the French and German synthetic text has not yet been checked by a native speaker). Neither tagger reduced errors when added to the rules; see `docs/uc2_results.md`. Details are in `docs/uc2_tagger_model_card.md`, `docs/uc2_datasheet.md` and `docs/uc2_label_scheme.md`. The attribution for both datasets is in `NOTICE`.

Try it:

```
python app/uc2_extract_cli.py --text "My wife and I want 2 weeks in Kerala in March, budget USD 20,000."
python -m src.uc2_extractor.evaluate
python -m pytest
```

The tagger is not in this repository. To train it, put the datasets in place, then run the converters and the trainer:

```
python -m src.uc2_extractor.training.convert_massive
python -m src.uc2_extractor.training.convert_taskmaster
python -m src.uc2_extractor.training.train_crf --jobs 4
python -m src.uc2_extractor.training.compare_tagger
python -m src.uc2_extractor.training.synth.generate --per-language 300
python -m src.uc2_extractor.training.train_crf --jobs 4 --with-synthetic --name crf_tagger_v2
python -m src.uc2_extractor.training.compare_taggers
```

### Browser demo and corrections

```
python app/uc2_web_demo.py        (then open http://localhost:8000)
```

After extracting an enquiry you can correct the values and save them. Corrections go to `data/uc2_inquiries/corrections/corrections.jsonl`, which is not committed. Do not paste real client enquiries until the team agrees how to store them. To turn saved corrections into held-out style CSV files for review, run:

```
python -m src.uc2_extractor.corrections --to-csv data/uc2_inquiries/corrections/as_labels
```

### Local API

A small FastAPI app wraps the extractor. It listens on this computer only and never logs or echoes enquiry text.

```
python app/uc2_api.py
```

It can also run in Docker (Docker Desktop must be running; models are mounted, data never goes into the image):

```
docker build -t travel-tools-api .
docker run --rm -p 127.0.0.1:8001:8001 -v "${PWD}\models:/app/models:ro" travel-tools-api
```

The profile format is frozen as version 1.0 in `docs/uc2_profile_schema_1.0.json` (JSON Schema). A test checks that the code still matches it. How the profiles and reviews could later be stored in PostgreSQL is described in `docs/postgres_design_note.md` (design only, not built).

- `GET /health` says whether the optional model and the trained tagger are loaded.
- `POST /extract` takes `{"text": "...", "mode": "rules"}`, `"mode": "rules_model"`, `"mode": "rules_tagger"`, `"mode": "rules_tagger_v2"` or `"mode": "rules_xlmr"` (the transformer tagger). It returns the validated client profile: values, flags, the text each value came from, and whether each value came from a rule, the model or a tagger (`crf`).
- `POST /extract/batch` takes `{"texts": ["...", "..."], "mode": "rules"}` with at most 50 texts, each at most 20,000 characters, and returns one profile per text in the same order.
- `POST /rates/predict` and `GET /rates/options` serve the Hotel Rate Prediction model (see above).
- `POST /occasion/plan` takes `{"text": "..."}` (and optionally `occasions` or `destinations` set by hand) and returns the Special Occasion Journey Planner's draft suggestions (see below), with a rough price guide for suggestions linked to a hotel stay.
- The interactive documentation is at http://127.0.0.1:8001/docs. The page loads its scripts from a public CDN, so it needs internet access.

Example (Git Bash, macOS or Linux):

```
curl -X POST http://127.0.0.1:8001/extract \
  -H "Content-Type: application/json" \
  -d '{"text": "My wife and I want 10 nights in Kerala in March 2027, budget USD 9,000.", "mode": "rules"}'
```

If the model files or the tagger are missing, `rules_model` and `rules_tagger` fall back to rules only, and the response says so in `note`. Texts longer than 20,000 characters are refused.

Good English results do not show that the extractor works in French or German.

## Special Occasion Journey Planner

Finds birthdays, anniversaries and other milestones in a trip request and suggests personal experiences for them, for example a private anniversary dinner at a heritage property during a Rajasthan stay. A travel manager reviews every suggestion before it goes to the client.

It uses the Inquiry Extractor to read the enquiry, then works out the milestone (for example a 50th birthday), who the occasion is for, its date and whether it falls during the trip (also from words like "we'll celebrate it in Goa", a proposal or surprise on the trip, a family reunion, or Christmas and New Year inside the trip dates). It matches experiences from a catalogue by occasion and place, leaves out adults-only experiences when children travel, and gives each suggestion its reasons, quoting the enquiry.

Suggestions linked to a hotel stay also show a rough nightly rate and range from Hotel Rate Prediction, built from the enquiry's dates, adults, children and type of stay, with every default listed. The model learned from two Portuguese hotels, so this is a rough guide in EUR, not a quote. Without the model files the planner still works and says "price not available".

The experience list is in `src/common_occasion/catalogue.toml`: generic ideas for every destination and occasion, with no prices or supplier names. On a synthetic test set of 36 enquiries, written after the planner was built and scored once (so not blind), it found the occasion with precision 1.00 and recall 0.88; telling whether the occasion falls during the trip was the weakest part (accuracy 0.43). That part was improved afterwards; it was checked only on new example sentences (new examples, not blind), never on the frozen test set, so the 0.43 is still the only test number. Design, results and limits are in `docs/common_occasion_planner.md`.

```
python app/common_occasion_demo.py        (then open http://localhost:8005)
python -m src.common_occasion.planner --text "My husband turns 50 on 14 March and we will be in Udaipur from 10 to 20 March 2027."
```

The demo page shows what the planner understood (highlighted in the enquiry), the draft suggestions with their reasons and price guide, and a review panel where the travel manager approves or rejects each one. Reviews stay on this computer in `data/common_occasion/` (not committed). The API also serves the planner at `POST /occasion/plan`.

## Folder layout

```
data/uc21_rates/      Hotel Booking Demand data (not committed)
data/uc2_inquiries/   Training data and test sets (not committed)
models/               Downloaded and trained models (not committed)
notebooks/            Exploration notebooks
src/uc21_rates/       Hotel Rate Prediction code
src/uc2_extractor/    Inquiry Extractor code
src/common_occasion/  Special Occasion Journey Planner code
src/common/           Shared helpers
app/                  Home page, web demos and the API
tests/                pytest tests
docs/                 Project documents
```

## Setup

```
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

The datasets are not included in this repository. Download them yourself and place them in the `data/` folders listed above.

## Attribution

The trained tagger uses MASSIVE and Taskmaster-2, both under the Creative Commons Attribution 4.0 (CC BY 4.0) licence. Their attribution and the changes made to them are in `NOTICE`.

The Hotel Booking Demand dataset (Antonio, Almeida and Nunes, Data in Brief, 2019) is published with a CC BY 4.0 article, as stated in the article itself. Its attribution and the changes made to it are in `NOTICE`.
