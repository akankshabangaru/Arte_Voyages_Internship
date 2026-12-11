# Inquiry Extractor (English, French, German): Results

First version: 30 October 2026. Last updated: 7 December 2026 (last two sections).

## 1. What was built

The extractor turns a free-text travel enquiry in English, French or German into a validated JSON client profile. It is rule-based. An optional model layer (section 4) can fill some label fields that the rules leave empty, and a trained tagger can fill fields too (see the last section).

- **Schema** (`src/uc2_extractor/schema.py`): one pydantic definition of the profile.
  - Fields: destination, dates or duration, travellers (party size, adults, children, ages), budget (amount, currency, per trip or per person, band), accommodation, flights, interests, dietary needs, occasion, special requests and must-haves, and language.
  - Every field can be empty. Every value comes with the piece of text that supports it.
  - Missing, ambiguous or assumed values are listed as flags.
- **Date parser** (`dates.py`): handles month names in all three languages, numeric dates, ranges and trip lengths. A date such as 3/4 is flagged with both readings and is never guessed. A year is never added if it is not written.
- **Rule-based extractors** (`extract.py`, `lexicon.py`): keyword lists in three languages, number words, a simple check for negation ("no shopping", "kein", "pas de"), and budget parsing for 20,000 / 20.000 / 20 000 / 4,00,000.
- **Language detection** (`text.py`): counts common function words. It needs no extra package.
- **Evaluation** (`evaluate.py`, `metrics.py`): exact and lenient precision, recall and F1 per field and per language, and a table of every error.
- **Optional model layer** (`semantic.py`). See section 4.
- **Demos:**
  - Command line (`app/uc2_extract_cli.py`).
  - Browser (`app/uc2_web_demo.py`), with these features:
    - one enquiry or several (one per line);
    - rules only or rules + model;
    - a "rule" or "model" tag with confidence on every value;
    - the scores, with the real number kept apart from the optimistic ones.
  - If the model files are missing, the browser demo runs rules only and says so.
- **Review and correct screen** (in the browser demo):
  - After extracting one enquiry, a reviewer can edit, remove or add values and click "Save corrections".
  - Each correction is saved as one line in `data/uc2_inquiries/corrections/corrections.jsonl` (not committed), with the enquiry text, the extracted profile, the corrected profile, the language and a timestamp.
  - Corrected values must pass the same schema checks as extracted ones. The extracted profile is recomputed on the server, not taken from the browser.
  - `python -m src.uc2_extractor.corrections --to-csv <folder>` turns the saved corrections into the held-out CSV format, marked "from corrections, needs review".
- **Local API** (`app/uc2_api.py`, FastAPI):
  - `POST /extract` returns the validated profile with flags, source text and rule/model tags.
  - `GET /health` says whether the model is loaded.
  - Texts are limited to 20,000 characters and bad input gets short errors. Enquiry text is never logged or echoed back.
  - FastAPI's documentation page is at `/docs`.
- **Tests:** 578 pytest tests, all passing. They cover the tagger (split, metrics, offsets and filling empty fields), the schema, date handling, tokenizer offsets, metrics, extractor behaviour, the model layer (including negation), the demo (including that the page never inserts HTML), the API (including bad input and the missing-model fallback) and saving and converting corrections.

## 2. Data and licences

- **Gold set:** 60 synthetic enquiries (20 per language) written for this project. No real customer messages were used. The files are in `data/uc2_inquiries/gold/` and are not committed to git. See `docs/uc2_labelling_guide.md`.
- **Taskmaster-2:** released under CC BY 4.0 according to its official README. It was **not used** in the rules-only version, because its hotel and flight dialogues do not have labels for most of the fields in our schema. The trained tagger does use it, together with MASSIVE; see `docs/uc2_datasheet.md`. The attribution is in `NOTICE`.
- **Budget bands:** under 10k, 10k-25k, 25k-50k and over 50k USD per trip. These are **PLACEHOLDER values**, not agreed business values. They are set in `src/uc2_extractor/budget_bands.toml`. Currencies are never converted, so EUR, GBP, INR and CHF budgets get no band.

## 3. How to reproduce

```
.venv\Scripts\activate
python -m pytest
python -m src.uc2_extractor.evaluate --show-all
python -m src.uc2_extractor.evaluate --gold-dir data/uc2_inquiries/heldout --model
python app/uc2_extract_cli.py --text "My wife and I want 2 weeks in Kerala in March."
python app/uc2_web_demo.py        (then open http://localhost:8000)
python app/uc2_api.py             (then open http://127.0.0.1:8001/docs)
python -m src.uc2_extractor.corrections --to-csv data/uc2_inquiries/corrections/as_labels
```

The model files are downloaded once with:

```
python -c "from src.uc2_extractor.semantic import download_model; download_model()"
```

## 4. Results

Scores are exact-match precision (P), recall (R) and F1. All fields are pooled for each language. "Values found where gold was empty" counts fields where the extractor produced a value although the gold label was empty.

### Held-out, rules only: the real number

This is the most honest result so far. On 3 November 2026 a new held-out set of 45 synthetic enquiries (15 per language) was written in a different style from the gold set: long rambling emails, very short notes, typos, missing details and unusual wording. All labels were written and the files were frozen before the extractor was run on them. The extractor (rules only, as of commit `3931a86`) was then scored on it once.

The files are in `data/uc2_inquiries/heldout/` (not committed). `FROZEN.txt` there records their SHA-256 fingerprints:
- enquiries.csv `7FE2E1A7787AF48A323D2009DE6096E4CAF7A5A36EAE5264A3FE670B448217AE`
- labels.csv `631A231689F6CF8A244E46321FB99EB0C242A796B2741CAA36C74FDB88E2FDD8`

| Language | Enquiries | P | R | F1 | Lenient F1 | Values found where gold was empty |
|---|---|---|---|---|---|---|
| English | 15 | 0.92 | 0.71 | 0.81 | 0.81 | 2 |
| French | 15 | 0.97 | 0.81 | 0.88 | 0.88 | 3 |
| German | 15 | 0.96 | 0.78 | 0.86 | 0.86 | 4 |

There were 117 field errors: 100 missed, 5 wrong and 12 extra. Precision stays high, so the extractor rarely invents values. Recall is the weak point: it misses values written in ways the rules do not cover.

| Field | P | R | F1 | | Field | P | R | F1 |
|---|---|---|---|---|---|---|---|---|
| language | 1.00 | 0.93 | 0.97 | | budget_min | 1.00 | 0.96 | 0.98 |
| destination | 0.93 | 0.91 | 0.92 | | budget_max | 1.00 | 0.96 | 0.98 |
| start_date | 0.83 | 0.77 | 0.80 | | currency | 1.00 | 0.96 | 0.98 |
| end_date | 1.00 | 0.56 | 0.71 | | budget_basis | 0.92 | 0.79 | 0.85 |
| duration | 0.97 | 0.90 | 0.93 | | budget_band | 1.00 | 1.00 | 1.00 |
| dates_ambiguous | 1.00 | 1.00 | 1.00 | | accommodation | 1.00 | 0.57 | 0.73 |
| party_size | 0.88 | 0.66 | 0.75 | | flights | 0.92 | 0.69 | 0.79 |
| adults | 0.94 | 0.52 | 0.67 | | interests | 0.92 | 0.61 | 0.73 |
| children | 1.00 | 0.75 | 0.86 | | dietary | 1.00 | 0.60 | 0.75 |
| ages | 0.89 | 0.44 | 0.59 | | occasion | 1.00 | 0.40 | 0.57 |
| | | | | | special_requests | 1.00 | 0.41 | 0.58 |

Errors by type (117 in total):
- 40 in accommodation, interests, special requests, occasion and dietary. The wording is outside the word lists, for example "used to be a maharaja's house", "a desert camp night under canvas", "tied the knot", "noces de perle", "my husband's 50th", "doesn't eat meat", "a car with a driver", "someone to meet us at the airport" and "mad about birds".
- 35 in travellers. Groups are described indirectly, for example "Dad, me and my partner", "me + 3 mates", "deux couples d'amis", "2 Erw.", "wir (beide 75)", "j'ai 63 ans" and "twins who'll be 12".
- 19 in dates:
  - A month written without a preposition ("März,", "Novembre,").
  - Typos ("Novmber", "debut mars").
  - An unambiguous end date taken as the start date when the start date was ambiguous (5/11 ... 19/11).
  - A year not carried over within a range.
  - "February or March" read as a start month.
  - "Dez/Jan".
- 7 in destination. Places that are mentioned but not visited were picked up (Bhutan, Delhi and Agra in a "we did that before" sentence; Delhi as an arrival airport), and typos were missed (Sri Lnka, Maledieven).
- 7 in budget fields. A budget written in words ("fifteen thousand pounds") was missed entirely, and some per-trip or per-person wording was missed.
- 6 in flights and 3 in language (very short notes such as "Kerala 6/1-20/1, 2 Erw. + 2 Kinder, Hausboot!").

Any later score on this set, after rules or models are changed with these errors in view, must be labelled "tuned on this set, optimistic".

### Held-out after general rule improvements: tuned on this set, optimistic

After the run above, the rules were improved as general rules, not as copies of single enquiries:
- travellers given as friends or couples ("me + 3 mates", "deux couples", "zwei Paare", "three of us", "2 Erw.");
- more ways of giving ages ("j'ai 63 ans", "my dad is 78", "beide 75"), without counting "40 ans d'enseignement";
- misspelt month names, months standing alone, "Dez/Jan", "February or March" as a choice, a year written once in a range, and an end date when the start is ambiguous;
- a narrower negation scope, and negative wording that names a diet ("doesn't eat meat", "isst kein Fleisch");
- budgets written in words;
- misspelt destination names.

Each rule has tests in English, French and German (362 tests in total). The labels were not changed.

| Language | P | R | F1 | Change from the real number |
|---|---|---|---|---|
| English | 0.94 | 0.80 | 0.87 | +0.06 |
| French | 0.98 | 0.86 | 0.91 | +0.03 |
| German | 0.99 | 0.89 | 0.93 | +0.07 |

There are now 74 field errors (63 missed, 2 wrong, 9 extra), down from 117:

| Error group | Before | After |
|---|---|---|
| Accommodation, interests, special requests, occasion, dietary | 40 | 34 |
| Travellers | 35 | 19 |
| Dates | 19 | 5 |
| Flights | 6 | 6 |
| Destination | 7 | 3 |
| Budget | 7 | 4 |
| Language | 3 | 3 |

These scores are **optimistic**, because the rules were chosen with this set's errors in view. The fair test of these changes is the second held-out set, which colleagues are writing and which will be scored once at the end. On the original gold set the scores did not change (English 0.96, French 0.98, German 0.98; 42 errors), so the new rules did not break anything there.

### Optional model layer: rules only against rules plus model (tuned on this set, optimistic)

**The model.**
- `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, the quantised ONNX file `onnx/model_quint8_avx2.onnx` (113 MiB). It runs with onnxruntime on the CPU, with no PyTorch.
- The licence is Apache-2.0 according to the model card on Hugging Face. The licences of its training data were not checked.
- The files are kept in `models/uc2_minilm/`, which is not committed.

**How it is used.**
- The rules run first. The model only fills interests, occasion, accommodation, dietary or special requests when the rules left that field empty.
- It compares short pieces of the enquiry with a few example phrases per label, written by hand in English, French and German.
- Any clause that contains a negation word is skipped, including the shorter windows cut from it.
- Each value is marked "rule" or "model". Model values carry the similarity score as their confidence. This is a matching score, not a probability.
- Rules only is still the default (`model=False`).

**Choosing the threshold (on the gold set only).**

| Mode on the gold set | Precision (5 fields) | Recall (5 fields) | F1 (5 fields) | False positives |
|---|---|---|---|---|
| Rules only | 0.99 | 0.93 | 0.96 | 1 |
| Rules + model at 0.60 | 0.72 | 0.94 | 0.81 | 73 |
| Rules + model at 0.75 | 0.94 | 0.94 | 0.94 | 11 |
| Rules + model at 0.85 | 0.99 | 0.93 | 0.96 | 2 |
| Rules + model at 0.88 | 0.99 | 0.93 | 0.96 | 1 |

On the gold set the model never beat rules only. The rules were built on this set and already cover its wording. The threshold was set to 0.88, the lowest value at which the model added no false positive on the gold set. This makes the model cautious.

**Result on the first held-out set at threshold 0.88.** Both rows are tuned on this set, optimistic.

| Language | Rules only F1 | Rules + model F1 | Rules only P | Rules + model P |
|---|---|---|---|---|
| English | 0.87 | 0.87 | 0.94 | 0.95 |
| French | 0.91 | 0.92 | 0.98 | 0.98 |
| German | 0.93 | 0.94 | 0.99 | 0.99 |

| Field | Rules only (correct / missed / extra) | Rules + model (correct / missed / extra) |
|---|---|---|
| accommodation | 12 / 9 / 0 | 14 / 7 / 0 |
| occasion | 4 / 6 / 0 | 5 / 5 / 0 |
| special_requests | 7 / 10 / 0 | 9 / 8 / 0 |
| interests | 23 / 13 / 2 | 23 / 13 / 2 |
| dietary | 14 / 1 / 0 | 14 / 1 / 0 |

The model fixed 5 values and added no wrong values:
- "frisch verheiratetes Paar" → honeymoon
- "a car with a driver" → private driver
- "quelqu'un qui conduit" → private driver
- "lodge au cœur de la jungle" → safari lodge
- "hôtels de charme" → boutique hotel

Errors fell from 74 to 71, and precision did not drop.

**Plain conclusion.** At a threshold chosen fairly on the gold set, the model helps a little and safely, but not much. It fixed 5 of the 34 wording errors that remain after the rule improvements, and none of the interests errors. A lower threshold would catch more, but on the gold set it added many wrong values (73 at 0.60), so it is not used. The real test is the second held-out set.

**Two things that make even these 5 fixes look better than they are:**
- **The example phrases were written after seeing this set's errors.** Several are close to its wording:
  - "a car with our own driver" (held-out HE05: "a car with a driver");
  - "ein kleines, persönliches Hotel mit Charme" (HD10);
  - "a lodge in the jungle" (HF13);
  - "un petit hôtel de charme" (HF15).

  The 5 fixes are therefore not independent evidence that the model generalises.
- **On new wording the model is mostly below the threshold.** A quick check on phrasings that appear in no test set and no example phrase found the right label ranked first, but under 0.88:
  - "keen birders" → wildlife 0.70;
  - "pampered with massages" → wellness 0.87;
  - "make proper curries" → food and cooking 0.76.

  At 0.88 the model therefore adds almost nothing on fresh text. Choosing a better threshold needs a small separate tuning set: not the gold set (the rules already cover it) and not a held-out set (that would be tuning on the test).

### Earlier results on the gold set (60 enquiries)

The gold set was written by the same person who wrote the rules, and the rules were later fixed on it. Even its run 1 is therefore less fair than the held-out real number above. The results are kept here for the record.

#### Gold set run 1: before any fixes

| Language | Enquiries | P | R | F1 | Lenient F1 | Values found where gold was empty |
|---|---|---|---|---|---|---|
| English | 20 | 0.92 | 0.84 | 0.88 | 0.89 | 11 |
| French | 20 | 0.95 | 0.89 | 0.92 | 0.93 | 3 |
| German | 20 | 0.96 | 0.84 | 0.90 | 0.90 | 5 |

There were 135 field errors in total: 93 missed, 18 wrong and 24 extra.

#### Gold set run 2: after fixing the errors seen in run 1 (optimistic)

| Language | Enquiries | P | R | F1 | Lenient F1 | Values found where gold was empty |
|---|---|---|---|---|---|---|
| English | 20 | 0.97 | 0.95 | 0.96 | 0.96 | 6 |
| French | 20 | 0.99 | 0.97 | 0.98 | 0.98 | 2 |
| German | 20 | 1.00 | 0.96 | 0.98 | 0.98 | 1 |

There were 42 field errors in total: 32 missed, 1 wrong and 9 extra.

**Run 2 is not a fair test.** The rules were changed after looking at the run 1 errors on the same 60 enquiries. Between the runs, one gold label was also corrected (E15: adults = 12, to match how "three friends" was labelled). Run 1 is the better estimate of how the extractor does on new text. Neither run says anything about real customer enquiries.

#### Gold set F1 by field (all languages)

| Field | Run 1 F1 | Run 2 F1 |
|---|---|---|
| language | 1.00 | 1.00 |
| destination | 0.95 | 0.98 |
| start_date | 0.96 | 0.98 |
| end_date | 0.93 | 1.00 |
| duration | 0.84 | 0.91 |
| dates_ambiguous | 0.55 | 0.91 |
| party_size | 0.75 | 0.99 |
| adults | 0.76 | 0.89 |
| children | 0.67 | 0.87 |
| ages | 0.54 | 1.00 |
| budget_min | 0.90 | 1.00 |
| budget_max | 0.98 | 1.00 |
| currency | 1.00 | 1.00 |
| budget_basis | 0.86 | 1.00 |
| budget_band | 1.00 | 1.00 |
| accommodation | 0.93 | 0.97 |
| flights | 0.86 | 0.98 |
| interests | 0.93 | 0.96 |
| dietary | 0.94 | 0.98 |
| occasion | 0.84 | 1.00 |
| special_requests | 0.90 | 0.92 |

The full tables, including results per field and per language, are written to `data/uc2_inquiries/eval_output/`.

In both runs, all evidence spans matched the enquiry text exactly.

## 5. What works

- **Precision is high everywhere.** On new text the extractor rarely invents a value: precision on the first held-out run was 0.92 to 0.97.
- **Budgets:** amounts, currency and the placeholder band were reliable on both sets. This includes European and Indian number formats, "up to" / "bis zu" / "jusqu'à", and budgets written in words.
- **Ambiguous numeric dates** (3/4, 02.01.) are flagged with both readings instead of guessed.
- **Clear statements** of destination, dates, trip length, party size and dietary needs work in all three languages.
- **Every value comes with the text it was taken from.** In every run, all evidence spans matched the enquiry text exactly.
- **The model layer is safe at its threshold:** it added no wrong values on the held-out set. Rules only remains the default.

## 6. What fails

The remaining **71 errors** on the first held-out set, with rules + model (tuned on this set, optimistic), are:

| Group | Errors | Typical examples |
|---|---|---|
| Accommodation, interests, special requests, occasion, dietary | 31 (29 missed, 2 extra) | Wording outside the word lists that the model scores below the threshold, e.g. "mad about birds", "old buildings", "under canvas", "tied the knot", "noces de perle", "someone to meet us at the airport" |
| Travellers | 19 (15 missed, 2 wrong, 2 extra) | Adults implied by a group or family ("group of 12 colleagues", "me, my wife, our twins"); ages written as "twins who'll be 12"; "(30 ans !)" read as an age; "2 or 3 of us" read as 3 |
| Flights | 6 | Heathrow not linked to London; "partirons de Lyon", "Départ de Genève"; "sort our own flights"; "pro Person ohne Flüge" wrongly read as "flights not needed" |
| Dates | 5 | Trip length missed when another length is also mentioned ("a day on a houseboat"); "une dizaine de nuits", "une douzaine de jours"; a part-length taken as the trip ("eine Woche in Udaipur"); "vacances de février" |
| Budget | 4 | Per trip / per person wording such as "all in", "for the two of us", "par persone" (typo) |
| Destination | 3 | Places mentioned but not visited ("we did Delhi and Agra before", Delhi as an arrival airport); Annapurna not in the place list |
| Language | 3 | Very short notes with no clear words or letters |

Other known problems:
- **"Two of us are vegetarian"** is read as a couple (gold P04-en).
- **The demo's French example works now** ("Nous sommes deux adultes et deux enfants" gives 4 travellers), but short notes with only place names still get no language.

## 7. Honest limits

- **All the test text is synthetic.** It was written for this project, not taken from real customer messages, so none of these results show performance on real client enquiries.
- **The only fair number is the first held-out run** (0.81 / 0.88 / 0.86). Every later number was produced after looking at that set's errors and is optimistic.
- **The same person wrote the rules, the example phrases for the model, and both test sets.** That makes all scores likely higher than on text written by others.
- **The model's example phrases were written after seeing the held-out errors.** Some are close to held-out wording, so its 5 fixes there are not independent evidence (section 4).
- **The model threshold was chosen on the gold set**, where the rules already cover the wording. As a result the model is very cautious, and on fresh wording it mostly stays below the threshold.
- **French and German texts in both sets** were not written by native speakers and have not been checked by one.
- **No second annotator has labelled anything yet**, so there is no agreement figure.
- **Results in one language do not show the same quality in another.**
- **The evaluation compares values, not character spans.**
- **Labels come from a fixed list**, so anything outside the list is never extracted.
- **Rule values have no confidence.** Model confidences are similarity scores, not probabilities.
- **The budget bands are placeholders.**
- **No real data has gone through the API or the review screen yet.** Corrections are stored in a plain local file with no access control, deletion or retention rules. The team must agree how client enquiries may be stored before real ones are used.
- **Corrections are not labelled data yet.** They are one reviewer's edits. They need the same checking as the gold set before they can be used for evaluation, and they must never be mixed into a held-out set.
- **The API has been tested only on this computer** (127.0.0.1), not deployed. Its `/docs` page loads scripts from a public CDN, and it was not checked in a real browser during development.

## 8. What is left to do

**By hand (project owner):**
1. Collect held-out set 2 from colleagues in `data/uc2_inquiries/heldout2/`, using the template and instruction sheet there. It is then labelled, frozen with SHA-256 fingerprints, and scored once at the end, for rules only and rules + model.
2. Check the labels:
   - **Gold set:** rewrite the 6 "rewrite" enquiries, and check the enquiries marked "check labels".
   - **First held-out set:** check all 45, starting with the judgement calls listed in their review notes.
   - Record progress in the `checked_by` and `checked_on` columns.
3. Have a fluent speaker check the French and German text in both sets (40 gold, 30 held-out).
4. Arrange the second annotator: 12 gold enquiries and 9 held-out enquiries are marked.
5. Agree the real budget bands.
6. Agree with the team how real client enquiries may be stored before anyone pastes one into the demo or the API.

**Possible technical next steps (only after the above):**
- Choose the model threshold on a small separate tuning set (not gold, not held-out), and say so in this note.
- Add rules for adults implied by groups or families, "already visited" places, and departure cities such as Heathrow.
- The CRF step has been done; see the last section. Its French and German coverage is dates only.

## Trained tagger compared with the rules (held-out set 1)

How to read this: the tagger never saw held-out set 1, but the rules were tuned on it, so the comparison favours the rules. These are not a new real number; the only real number for this set is still the first rules-only run (0.81 / 0.88 / 0.86). Nothing was tuned on this set for this table: c1 and c2 were chosen on the development split of the public data, and the 0.5 confidence floor was fixed in advance.

Set: 45 synthetic enquiries (en 15, fr 15, de 15). Exact match, F1. "Added" means values the tagger put into fields the rules left empty.

All 21 fields pooled:

| Mode | en | fr | de | Field errors |
|---|---|---|---|---|
| Rules only | 0.87 | 0.91 | 0.93 | 74 |
| Rules + tagger | 0.87 | 0.91 | 0.93 | 75 |

Only the fields the tagger can cover in each language:

| Mode | en (10 fields) | fr (dates only) | de (dates only) |
|---|---|---|---|
| Rules only | 0.88 | 0.97 | 1.00 |
| Tagger only | 0.40 | 0.48 | 0.42 |
| Rules + tagger | 0.87 | 0.97 | 1.00 |

Per field and language. R = rules only, T = tagger only, R+T = rules + tagger, n/c = the tagger does not cover this field in this language:

| Field | en R | en T | en R+T | fr R | fr T | fr R+T | de R | de T | de R+T |
|---|---|---|---|---|---|---|---|---|---|
| language | 0.97 | n/c | 0.97 | 1.00 | n/c | 1.00 | 0.93 | n/c | 0.93 |
| destination | 0.90 | 0.26 | 0.90 | 1.00 | n/c | 1.00 | 0.97 | n/c | 0.97 |
| start_date | 1.00 | 0.46 | 0.94 | 0.96 | 0.47 | 0.96 | 1.00 | 0.56 | 1.00 |
| end_date | 1.00 | 0.50 | 0.80 | 1.00 | 0.50 | 1.00 | 1.00 | - | 1.00 |
| duration | 0.94 | 0.62 | 1.00 | 0.90 | n/c | 0.90 | 0.96 | n/c | 0.96 |
| dates_ambiguous | 1.00 | - | 1.00 | 1.00 | 0.50 | 1.00 | 1.00 | - | 1.00 |
| party_size | 0.96 | 0.37 | 0.96 | 0.87 | n/c | 0.87 | 0.96 | n/c | 0.96 |
| adults | 0.78 | 0.43 | 0.78 | 0.80 | n/c | 0.80 | 0.82 | n/c | 0.82 |
| children | 0.67 | - | 0.67 | 1.00 | n/c | 1.00 | 0.80 | n/c | 0.80 |
| ages | 0.57 | n/c | 0.57 | 0.88 | n/c | 0.88 | 0.75 | n/c | 0.75 |
| budget_min | 1.00 | n/c | 1.00 | 1.00 | n/c | 1.00 | 1.00 | n/c | 1.00 |
| budget_max | 1.00 | n/c | 1.00 | 1.00 | n/c | 1.00 | 1.00 | n/c | 1.00 |
| currency | 1.00 | n/c | 1.00 | 1.00 | n/c | 1.00 | 1.00 | n/c | 1.00 |
| budget_basis | 0.67 | n/c | 0.67 | 0.86 | n/c | 0.86 | 1.00 | n/c | 1.00 |
| budget_band | 1.00 | n/c | 1.00 | 1.00 | n/c | 1.00 | 1.00 | n/c | 1.00 |
| accommodation | 0.55 | 0.22 | 0.55 | 0.83 | n/c | 0.83 | 0.80 | n/c | 0.80 |
| flights | 0.80 | 0.67 | 0.80 | 0.67 | n/c | 0.67 | 0.83 | n/c | 0.83 |
| interests | 0.57 | n/c | 0.57 | 0.74 | n/c | 0.74 | 0.95 | n/c | 0.95 |
| dietary | 0.92 | n/c | 0.92 | 1.00 | n/c | 1.00 | 1.00 | n/c | 1.00 |
| occasion | 0.40 | n/c | 0.40 | 0.50 | n/c | 0.50 | 0.80 | n/c | 0.80 |
| special_requests | 0.33 | n/c | 0.33 | 0.67 | n/c | 0.67 | 0.67 | n/c | 0.67 |

What the tagger changed compared with rules only:

|  | en | fr | de |
|---|---|---|---|
| Correct values added | 1 | 0 | 0 |
| Wrong values added | 2 | 0 | 0 |

Limits: English has nine labels, French and German only dates. The tagger has no training data for ages, budget, interests, dietary needs, occasion or special requests. All test enquiries are synthetic.

## Second tagger (public + synthetic data) compared with the first

How to read this: every number below is optimistic. The gold set and held-out set 1 were seen before (the rules were tuned on them, and the synthetic wording was written by someone who had read them). The synthetic test split comes from the same generator as the training data. The only real number is still the first rules-only run on held-out set 1 (0.81 / 0.88 / 0.86). Held-out set 2 was not touched. Nothing was tuned on any of these sets: c1 and c2 were chosen on the development split.

v1 = first tagger, public data only. v2 = second tagger, public data plus 900 synthetic enquiries (80% training, 10% development, 10% test). French and German synthetic text has not been checked by a native speaker.

rules + v2 selective = the second tagger may only fill empty fields in the units where it beat the rules on the gold set (exact-match F1, strictly better, decided on the gold set only, never on held-out set 1). Units chosen: none. With no unit chosen, this mode gives the same values as rules only. Because the list was chosen on the gold set, its gold numbers are optimistic twice over.

Training data (training part, examples):

| Source and language | v1 | v2 |
|---|---|---|
| massive de | 546 | 546 |
| massive en | 538 | 538 |
| massive fr | 557 | 557 |
| synthetic de | 0 | 250 |
| synthetic en | 0 | 231 |
| synthetic fr | 0 | 239 |
| taskmaster2 en | 12324 | 12324 |

### Gold set (60 enquiries): seen before, optimistic

All fields pooled, F1 per language, and field errors:

| Mode | en | fr | de | Field errors |
|---|---|---|---|---|
| rules only | 0.96 | 0.98 | 0.98 | 42 |
| v1 only | 0.31 | 0.20 | 0.17 | 606 |
| v2 only | 0.68 | 0.76 | 0.72 | 310 |
| rules + v1 | 0.96 | 0.98 | 0.98 | 44 |
| rules + v2 | 0.96 | 0.97 | 0.98 | 48 |
| rules + v2 selective | 0.96 | 0.98 | 0.98 | 42 |

F1 per field (all languages):

| Field | rules only | v1 only | v2 only | rules + v1 | rules + v2 | rules + v2 selective |
|---|---|---|---|---|---|---|
| language | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| destination | 0.98 | 0.07 | 0.77 | 0.98 | 0.98 | 0.98 |
| start_date | 0.98 | 0.45 | 0.78 | 0.98 | 0.96 | 0.98 |
| end_date | 1.00 | 0.42 | 0.89 | 1.00 | 1.00 | 1.00 |
| duration | 0.91 | 0.22 | 0.66 | 0.89 | 0.86 | 0.91 |
| dates_ambiguous | 0.91 | 0.78 | 0.78 | 0.91 | 0.91 | 0.91 |
| party_size | 0.99 | 0.10 | 0.60 | 0.99 | 0.99 | 0.99 |
| adults | 0.89 | 0.15 | 0.65 | 0.89 | 0.89 | 0.89 |
| children | 0.87 | - | 0.47 | 0.87 | 0.87 | 0.87 |
| ages | 1.00 | - | 0.65 | 1.00 | 1.00 | 1.00 |
| budget_min | 1.00 | - | 0.91 | 1.00 | 1.00 | 1.00 |
| budget_max | 1.00 | - | 0.87 | 1.00 | 1.00 | 1.00 |
| currency | 1.00 | - | 0.87 | 1.00 | 1.00 | 1.00 |
| budget_basis | 1.00 | - | 0.91 | 1.00 | 1.00 | 1.00 |
| budget_band | 1.00 | - | 0.76 | 1.00 | 1.00 | 1.00 |
| accommodation | 0.97 | 0.11 | 0.62 | 0.97 | 0.97 | 0.97 |
| flights | 0.98 | 0.26 | 0.78 | 0.98 | 0.98 | 0.98 |
| interests | 0.96 | - | 0.31 | 0.96 | 0.96 | 0.96 |
| dietary | 0.98 | - | 0.47 | 0.98 | 0.98 | 0.98 |
| occasion | 1.00 | - | 0.27 | 1.00 | 1.00 | 1.00 |
| special_requests | 0.92 | - | 0.30 | 0.92 | 0.92 | 0.92 |

Fields where v2 is worse than v1: start_date (rules + v2 0.96 against rules + v1 0.98); duration (rules + v2 0.86 against rules + v1 0.89).

### Held-out set 1 (45 enquiries): seen before, optimistic

All fields pooled, F1 per language, and field errors:

| Mode | en | fr | de | Field errors |
|---|---|---|---|---|
| rules only | 0.87 | 0.91 | 0.93 | 74 |
| v1 only | 0.33 | 0.23 | 0.20 | 371 |
| v2 only | 0.61 | 0.73 | 0.74 | 207 |
| rules + v1 | 0.87 | 0.91 | 0.93 | 75 |
| rules + v2 | 0.87 | 0.91 | 0.94 | 76 |
| rules + v2 selective | 0.87 | 0.91 | 0.93 | 74 |

F1 per field (all languages):

| Field | rules only | v1 only | v2 only | rules + v1 | rules + v2 | rules + v2 selective |
|---|---|---|---|---|---|---|
| language | 0.97 | 0.97 | 0.97 | 0.97 | 0.97 | 0.97 |
| destination | 0.96 | 0.10 | 0.82 | 0.96 | 0.95 | 0.96 |
| start_date | 0.98 | 0.50 | 0.68 | 0.97 | 0.97 | 0.98 |
| end_date | 1.00 | 0.33 | 0.46 | 0.95 | 0.95 | 1.00 |
| duration | 0.93 | 0.23 | 0.81 | 0.95 | 0.95 | 0.93 |
| dates_ambiguous | 1.00 | 0.25 | 0.92 | 1.00 | 1.00 | 1.00 |
| party_size | 0.93 | 0.15 | 0.63 | 0.93 | 0.93 | 0.93 |
| adults | 0.80 | 0.18 | 0.50 | 0.80 | 0.80 | 0.80 |
| children | 0.86 | - | 0.55 | 0.86 | 0.86 | 0.86 |
| ages | 0.77 | - | 0.54 | 0.77 | 0.85 | 0.77 |
| budget_min | 1.00 | - | 0.81 | 1.00 | 1.00 | 1.00 |
| budget_max | 1.00 | - | 0.83 | 1.00 | 1.00 | 1.00 |
| currency | 1.00 | - | 0.83 | 1.00 | 1.00 | 1.00 |
| budget_basis | 0.85 | - | 0.60 | 0.85 | 0.85 | 0.85 |
| budget_band | 1.00 | - | 0.75 | 1.00 | 1.00 | 1.00 |
| accommodation | 0.73 | 0.09 | 0.43 | 0.73 | 0.71 | 0.73 |
| flights | 0.79 | 0.32 | 0.64 | 0.79 | 0.76 | 0.79 |
| interests | 0.75 | - | 0.15 | 0.75 | 0.75 | 0.75 |
| dietary | 0.97 | - | 0.42 | 0.97 | 0.97 | 0.97 |
| occasion | 0.57 | - | 0.18 | 0.57 | 0.57 | 0.57 |
| special_requests | 0.58 | - | 0.52 | 0.58 | 0.69 | 0.58 |

Fields where v2 is worse than v1: destination (rules + v2 0.95 against rules + v1 0.96); accommodation (rules + v2 0.71 against rules + v1 0.73); flights (rules + v2 0.76 against rules + v1 0.79).

### Synthetic test split: synthetic, optimistic

Span F1 per label (exact spans, as filtered in the app):

| Label | en v1 | en v2 | fr v1 | fr v2 | de v1 | de v2 |
|---|---|---|---|---|---|---|
| ACCOMMODATION | 0.04 | 0.92 | 0.00 | 1.00 | 0.00 | 1.00 |
| ADULTS | 0.75 | 1.00 | 0.00 | 1.00 | 0.00 | 1.00 |
| AGE | 0.00 | 1.00 | 0.00 | 1.00 | 0.00 | 1.00 |
| BUDGET | 0.00 | 0.97 | 0.00 | 1.00 | 0.00 | 0.92 |
| CHILDREN | 0.18 | 0.95 | 0.00 | 1.00 | 0.00 | 1.00 |
| DATE | 0.18 | 0.83 | 0.12 | 0.91 | 0.05 | 0.91 |
| DESTINATION | 0.06 | 0.96 | 0.00 | 0.98 | 0.00 | 1.00 |
| DIETARY | 0.00 | 0.88 | 0.00 | 0.92 | 0.00 | 0.94 |
| DURATION | 0.48 | 0.99 | 0.00 | 0.95 | 0.00 | 0.97 |
| FLIGHT | 0.07 | 0.92 | 0.00 | 0.96 | 0.00 | 1.00 |
| INTEREST | 0.00 | 0.98 | 0.00 | 0.98 | 0.00 | 0.95 |
| OCCASION | 0.00 | 0.90 | 0.00 | 0.87 | 0.00 | 0.89 |
| ORIGIN | 0.57 | 0.89 | 0.00 | 0.86 | 0.00 | 1.00 |
| PARTY | 0.67 | 1.00 | 0.00 | 1.00 | 0.00 | 0.93 |
| SPECIAL_REQUEST | 0.00 | 0.83 | 0.00 | 0.96 | 0.00 | 0.94 |
| ALL | 0.19 | 0.94 | 0.02 | 0.97 | 0.01 | 0.97 |

Synthetic test enquiries: en 43, fr 30, de 28. This split is small, so single labels can move a lot.

## December 2026: trip dates across months and missed occasion wordings

These problems were seen while building the occasion planner, not on held-out set 1. Held-out set 1 was
not used for these changes and was not run again, so its only real number is still the first rules-only
run (0.81 / 0.88 / 0.86).

What changed (`dates.py`, `lexicon.py`):
- Month-to-month trips are read: "from March to May", "March to May 2027", "de mars à mai 2027",
  "von März bis Mai", "between October and December 2027", "entre novembre et janvier",
  "zwischen Februar und April". A year written once covers both ends; when the trip runs over New Year
  the start year is not written, so it is left empty.
- When two dates are joined by "to", "bis", "au" and so on, they are taken as the trip, even when
  another date comes first ("my birthday is on 1 April; the trip runs from 29 March to 7 April 2027").
- Occasion wordings: "noces de perle / de rubis / de diamant" (only "noces d'or" style was read before),
  "golden / silver / ruby / pearl / diamond wedding", "aura 18 ans" (not "aura 20 ans d'expérience"),
  "part à la retraite" (not "je suis à la retraite"), "wird am 21. Januar 50", "ich werde im März 60",
  "Studienabschluss / Schulabschluss".

Checks:
- **Gold set:** exactly the same results as before (42 field errors, same metrics). The gold set was
  tuned on earlier, so this only shows that nothing broke.
- **New example sentences, not blind:** 22 sentences (dates and occasions, English, French and German),
  written for this check and kept in `data/uc2_inquiries/new_examples/` (not in git). They were first
  checked against the gold, held-out and corrections sets and the occasion test set (hashes only); one
  sentence was too close and was reworded. The labels were written before the changes, by the person who
  then made them, so the numbers are optimistic:

| New examples, not blind (22) | Before | After |
|---|---|---|
| Trip start | 9 / 22 | 18 / 22 |
| Trip end | 13 / 22 | 22 / 22 |
| Occasion | 14 / 22 | 22 / 22 |

Still wrong: a month or date that belongs to the occasion is read as the trip date when it is the only
date in the text ("Mon mari part à la retraite en juin", "Meine Frau wird am 21. Januar 50", "Ich werde
im März 60"); and "Fly out on 3 May and back on 17 May 2027" does not give the start date the year.

Run the check: `python -m src.uc2_extractor.new_examples`.

## Transformer tagger (phase 3): trained

The XLM-RoBERTa tagger was trained on this computer (CPU only, no GPU) on 11 December 2026, with the
same public and synthetic data as the CRF taggers. Nothing from the gold set, the held-out sets or the
corrections was used.

How it is built:

1. `python -m src.uc2_extractor.transformer.export_data` writes the training data to
   `data/uc2_inquiries/training/transformer/` (git-ignored). It holds MASSIVE 1.0, Taskmaster-2 and the
   synthetic enquiries, in the same splits as the CRF taggers. Every example is checked again against
   the gold set, both held-out sets, the corrections and the occasion test set (hashes only); one that
   is too close is dropped and counted. Run on 7 December 2026: train 14,679, dev 2,851, test 101
   examples; all 15 labels in all three languages; 7 dropped (all close to the occasion test set).
2. `src/uc2_extractor/transformer/colab_train_xlmr.py` fine-tunes xlm-roberta-base (it runs on a CPU or
   on Colab). The label of a word goes on its first sub-word piece only. Settings: 3 epochs, learning
   rate 3e-5, batch 16, pieces cut at 128 during training (batches grouped by length to save time),
   seed 20261106. The epoch is chosen on dev span F1; the synthetic test split is scored once (the
   script refuses a second run into the same folder). It exports `model.onnx`, `tokenizer.json` and
   `labels.json`, and checks that ONNX and PyTorch give the same tags on 50 dev examples.
3. The result is in `models/uc2_xlmr/` (git-ignored, about 1.1 GB). The ONNX tagger
   (`transformer/onnx_tagger.py`) runs it with onnxruntime only, no PyTorch. Long enquiries are split
   between words to fit the model.
4. Mode "rules + transformer": rules first, the transformer fills only what the rules left empty (the
   same pipeline as the CRF taggers). It is in the API (`rules_xlmr`) and on the extractor page (shown
   only when the model files are there). Without the model files the API falls back to rules only and
   says so; `/health` has `xlmr_loaded`. In schema 1.0 tagger values are marked source `crf`; a
   separate source name for the transformer would need schema 1.1.

Results of the training run (`models/uc2_xlmr/results.json`):

| | Span F1 |
|---|---|
| Dev, after epoch 1 / 2 / 3 | 0.795 / 0.836 / 0.845 (epoch 3 kept) |
| Synthetic test split, scored once (optimistic: same generator as the training text) | 0.857 |
| ONNX and PyTorch give the same tags | 50 of 50 dev examples |

Same splits, transformer against CRF tagger v2 (span F1, `models/uc2_xlmr/span_comparison.json`):

| Split | Tagger | English | French | German | All |
|---|---|---|---|---|---|
| Dev | CRF tagger v2 | 0.847 | 0.830 | 0.877 | 0.849 |
| Dev | Transformer | 0.853 | 0.782 | 0.859 | 0.845 |
| Synthetic test | CRF tagger v2 (this split was looked at before) | 0.946 | 0.970 | 0.969 | 0.959 |
| Synthetic test | Transformer | 0.829 | 0.852 | 0.917 | 0.857 |

Whole pipeline on the gold set and held-out set 1 (`python -m src.uc2_extractor.transformer.compare`,
`models/uc2_xlmr/comparison.json`). Both sets were seen before, so these numbers are **optimistic**, not
real. Nothing was changed after this run.

| Set | Mode | F1 en / fr / de | Field errors |
|---|---|---|---|
| Gold | Rules only | 0.96 / 0.98 / 0.98 | 42 |
| Gold | Rules + CRF tagger v2 | 0.96 / 0.97 / 0.98 | 48 |
| Gold | Rules + transformer | 0.96 / 0.98 / 0.98 | 47 |
| Held-out 1 | Rules only | 0.87 / 0.92 / 0.93 | 73 |
| Held-out 1 | Rules + CRF tagger v2 | 0.87 / 0.91 / 0.94 | 75 |
| Held-out 1 | Rules + transformer | 0.87 / 0.93 / 0.94 | 69 |

What this means: on its own the transformer is about as good as CRF tagger v2 on dev, and weaker in
French. Inside the pipeline it is the only tagger that did not add errors on these two sets, but the
sets were seen before and the differences are small (a few fields out of hundreds). It was not made the
default because of this: choosing by held-out set 1 would be tuning on it. The page keeps "rules + trained
tagger" (CRF tagger v2) as the trained option and shows the transformer as an extra choice. Its real
number will come from held-out set 2, scored once together with the other modes.

Tests (`tests/test_uc2_transformer.py`, 24) use a small tokenizer and a fake ONNX session, so they need
no trained model.

## Status: what is finished and what is left (7 December 2026)

Phases agreed on 6 November 2026:

| Phase | What | Status |
|---|---|---|
| 0-1 | Audit and inventory | done |
| 2 | Labels and data (label scheme, datasheet, converters, synthetic generator) | done |
| 3 | Fine-tuned multilingual transformer tagger (XLM-RoBERTa) | done: trained on this computer's CPU (3 epochs), dev span F1 0.845 (CRF tagger v2: 0.849). Optional mode in the API and on the extractor page; see the section above. |
| 4 | Hybrid pipeline: rules first, trained tagger fills gaps; schema 1.0 frozen | done. `docs/uc2_profile_schema_1.0.json` (written by `python -m src.uc2_extractor.export_schema`); a test fails if the profile model changes without a new version. |
| 5 | Service | done: the API (`app/uc2_api.py`), a `Dockerfile` for it (code only; models are mounted, data never goes in), a test workflow for GitHub (`.github/workflows/tests.yml`; tests that need data or models are skipped there), and a PostgreSQL design note (`docs/postgres_design_note.md`, not built). The image was built and tried on this computer: with the models folder mounted it gives the same rate as the local API; without it the API answers rules only. |
| 6 | Evaluation and docs | done for everything that can be measured now. The next real number needs held-out set 2. |

Run the API in Docker (PowerShell, from the project root, with Docker Desktop running):

```
docker build -t travel-tools-api .
docker run --rm -p 127.0.0.1:8001:8001 -v "${PWD}\models:/app/models:ro" travel-tools-api
```

Held-out set 2 is ready to be used as soon as colleagues send it: label it, then run
`python -m src.uc2_extractor.heldout2 freeze` (it checks every enquiry has labels and none is in the
training data, and writes FROZEN.txt with SHA-256 hashes) and `python -m src.uc2_extractor.heldout2 score`.
The score step checks the hashes, scores rules only and every trained tagger that is available in the
same run, writes SCORED_ONCE.json and refuses to run again. It prints no enquiry text.

What is left needs people or approvals from outside the project (section 8): held-out set 2 from
colleagues, scored once; label checks; a native French and German check; a second annotator; agreed
budget bands; and an agreement on how real enquiries may be stored.
