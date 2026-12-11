# Special Occasion Journey Planner

Last updated: 7 December 2026. Status: all 8 steps done (see below).

## What it does

It finds birthdays, anniversaries and other milestones in a trip request, then suggests personal experiences for them, for example a private anniversary dinner at a heritage property during a Rajasthan stay. A travel manager reviews the suggestions before anything goes to the client.

It is called the common use case because it is built on top of the two specific use cases:

- **Inquiry Extractor (English, French, German)** reads the enquiry and finds the occasion, the destinations, the dates, the travellers, interests, dietary needs and special requests. The planner uses its output as it is.
- **Hotel Rate Prediction** gives a rough nightly rate and price range for suggestions linked to a hotel stay (step 7).

Code: `src/common_occasion/`, demo page `app/common_occasion_demo.py` (port 8005), API endpoint `POST /occasion/plan` in `app/uc2_api.py`. Tests: `tests/test_common_occasion.py`, `tests/test_common_occasion_demo.py`, `tests/test_common_occasion_evaluate.py`, `tests/test_common_occasion_timing.py` and `tests/test_common_occasion_price.py`.

## Plan and progress

| Step | What | Status |
|---|---|---|
| 1 | Name, scope and docs | done |
| 2 | Occasion details: milestone, who it is for, its date, whether it falls during the trip | done |
| 3 | Experience list: checked format, ideas for every destination and occasion | done |
| 4 | Matching and ranking with reasons, notes and flags; occasion can be set by hand | done |
| 5 | API endpoint and a review screen for the travel manager (approve, reject, note, draft message) | done |
| 6 | Evaluation: a synthetic occasion test set, frozen and scored once | done (results below) |
| 7 | Link to Hotel Rate Prediction: price indication for suggestions linked to a hotel stay | done |
| 8 | Final docs and hand-over | done |

After step 6, and before step 7, the timing and "who" rules were improved (the weakest parts in the test). This was checked only on new example sentences, not on the frozen test set (see "Better timing and who" below).

## How it works

1. **Read the enquiry.** The Inquiry Extractor runs in rules-only mode, its best mode so far.
2. **Occasion details.** For each occasion found:
   - milestone: a number written next to the occasion ("turns 50", "40 ans de mariage", "25. Hochzeitstag", "our 30th wedding anniversary"), or a traditional anniversary name (silver 25, pearl 30, ruby 40, golden 50, diamond 60)
   - who it is for: partner, couple, client, parent, child, grandparent, friend or group, from words such as "my husband", "our", "de ma mère", "meiner Mutter", "I turn 60", "my girlfriend", "meine Freundin", and "his" / "her" / "sa" / "ihren" pointing back to the person named before
   - its date: a date in the same sentence, close to the occasion words, that is not the trip's own date
   - timing: during the trip (with the day number), outside the trip, or unclear (see "Better timing and who" for the order of the rules)
   - a honeymoon, babymoon or family reunion is the whole trip, so it has no single day
3. **Match.** Each experience made for the occasion (or suitable for any celebration) is checked:
   - place: it must be where the client is going (same place, inside the requested area, or in the wider area around it). Being in the same country is not enough.
   - children: adults-only experiences are left out when children travel, and the reason is shown
4. **Points.** Fixed before any testing, not tuned:

| What | Points |
|---|---|
| Experience made for this occasion | 3 |
| Experience suits any celebration | 1 |
| Same place, or inside the requested area | 3 |
| In the wider area around the requested place | 2 |
| Each shared interest | 1 |
| Each shared accommodation type | 1 |

5. **Result.** The top 5 suggestions, each with its reasons (quoting the enquiry text), notes (which day to book, dietary needs to pass on, access needs), the experiences left out and why, and flags for the travel manager. The status is always "draft - needs travel manager review".
6. **Price guide.** A suggestion linked to a hotel stay also gets a rough nightly rate and range from Hotel Rate Prediction (see "Price indication from Hotel Rate Prediction" below).

Try it:

```
python app/common_occasion_demo.py      (http://localhost:8005; http://localhost:8005/?sample=0 opens the first sample)
python -m src.common_occasion.planner --text "My husband turns 50 on 14 March and we will be in Udaipur from 10 to 20 March 2027."
python -m src.common_occasion.planner --text "Two weeks in Rajasthan in October." --occasion anniversary
python -m src.common_occasion.planner --text "..." --json
python -m src.common_occasion.new_examples     (the check on new example sentences, see below)
```

## Review page

The demo page (port 8005) has six sample enquiries in English, French and German, written for the demo and checked against the gold, held-out and corrections sets so none is close to a test text. For each enquiry it shows:

1. the enquiry with the occasion, milestone, person, occasion date, destinations and interests highlighted
2. a table of what was understood, and the flags
3. the draft suggestions with points, reasons (quoting the enquiry), notes and, for suggestions linked to a hotel stay, the price guide with the inputs and defaults used
4. a review panel: approve or reject each suggestion with a note, save the review, and a draft message for the client built from the approved suggestions, with the price guide and its warning (to edit before sending)

Reviews are saved on this computer only, in `data/common_occasion/reviews.jsonl` (not in git). The server checks each review against a fresh plan, so a review can only refer to suggestions that were really made. Reviews are a record of decisions, not training data.

## Changes made in the Inquiry Extractor for this use case

Two small additions. The extractor's behaviour and results did not change:

- `find_date_mentions()` in `src/uc2_extractor/dates.py` lists every date in the text, not only the trip dates, so the planner can find the date of a birthday
- `occasion_hits()` in `src/uc2_extractor/extract.py` gives the place of each occasion in the text

## Evaluation rules (written before the test set)

- The test set is synthetic: 36 enquiries, 12 each in English, French and German, 4 of them without any occasion (34 occasion labels). It is written after the planner was built, by the same person, so it is **not blind**. It is frozen with a SHA-256 fingerprint and scored **once**; nothing is changed after seeing the result.
- It is kept in `data/common_occasion/testset/` (not in git) and checked against the Inquiry Extractor's gold, held-out and corrections sets so no enquiry is close to them.
- Labels, per occasion, as a person reads the enquiry:
  - occasion: one of the Inquiry Extractor's occasion labels
  - milestone: the number of years when it is written (in digits, words, or as silver 25, pearl 30, ruby 40, golden 50, diamond 60); otherwise empty
  - who: filled only when a word names the person: client ("I", "my"), couple ("our" with an anniversary, honeymoon or babymoon), partner, parent, child, grandparent, friend, group ("our" with another occasion); otherwise empty
  - date: the day and month of the occasion when written ("MM-DD"), or the month alone ("--MM"); empty when not written, also for Christmas or New Year
  - timing: "during the trip" when the occasion date falls inside the trip dates, or the enquiry says it is celebrated during the trip, or the occasion is the trip itself (honeymoon, babymoon, family reunion); "outside the trip" when its date is outside the trip and nothing says it is celebrated on the trip; otherwise "unclear"
  - trip day: only when the date and the trip start are both known (day 1 is the first day)
- What is scored is listed at the top of `src/common_occasion/evaluate.py`: occasion found (precision, recall, F1, end to end with the Inquiry Extractor rules), exact match of each detail on correctly found occasions, and two rule checks on the suggestions.

## Results

**First and only scoring** of the synthetic test set (36 enquiries, 34 occasion labels), 27 November 2026. Written by the planner's author after the planner was built, so it is **not blind**: treat it as a first measurement, not a guarantee. The set is frozen (SHA-256 in `data/common_occasion/testset/FROZEN.txt`) and will not be scored again.

| Occasion found (end to end, Inquiry Extractor rules) | Precision | Recall | F1 |
|---|---|---|---|
| All | 1.00 | 0.88 | 0.94 |
| English | 1.00 | 1.00 | 1.00 |
| French | 1.00 | 0.82 | 0.90 |
| German | 1.00 | 0.83 | 0.91 |

No occasion was found in the 4 enquiries without one (no false alarms).

| Detail, on the 30 occasions found correctly | Accuracy | Errors |
|---|---|---|
| Milestone | 0.93 | 2 missed, none invented |
| Who it is for | 0.73 | 7 missed, 1 wrong |
| Occasion date | 0.77 | 5 missed, 2 wrong |
| Timing (during / outside the trip) | 0.43 | 17 wrong |
| Trip day | 0.90 | 2 missed, 1 wrong |

Suggestions: all 28 enquiries with an occasion found got suggestions; no suggestion was away from the requested destinations, and no adults-only one was suggested when children travel.

What went wrong (from the error list; the test set was not changed after scoring):
- **Timing** was the weakest part. The planner only says "during the trip" when it finds a date inside the trip dates. It does not yet read "celebrate ... while in Goa", a proposal "in Udaipur", a family reunion, or Christmas inside 22 December - 3 January.
- **Trip dates across two months** ("28 March to 6 April", "du 28 avril au 8 mai") are not read by the Inquiry Extractor, so the trip dates and the occasion date get mixed up.
- **Wording outside the Inquiry Extractor's word lists** was missed: "aura 18 ans", "pars à la retraite", "wird am 21. Januar 50", "Abschluss"; and person words such as "I", "son", "her", "girlfriend", "Freundin" (read as friend).

The timing and person-word problems were worked on afterwards (next section). The trip dates across two months and the missed occasion wordings were then fixed in the Inquiry Extractor itself (see the December 2026 section of `docs/uc2_results.md`). The numbers above are still the only test result for the planner: the set is not scored again, so they do not show the later changes.

Compare with the Inquiry Extractor's real number for the occasion field (held-out set 1, rules only, first run): precision 1.00, recall 0.40. The much higher recall here (0.88) is most likely because this set was written by someone who knows the word lists. This is why the travel manager can still set the occasion by hand.

## Better timing and who (after the first scoring)

What changed in `src/common_occasion/details.py`:

- **Timing**, in this order:
  1. honeymoon, babymoon and family reunion are the whole trip
  2. Christmas or New Year: during the trip when the trip dates cover 25 (or 24) December, or 31 December (or 1 January); the trip day is given, the occasion date stays empty as in the labelling rules
  3. a date of the occasion near it: during or outside the trip dates (as before)
  4. words saying it is celebrated on the trip make it "during the trip", even when its date is outside the trip: a celebration word next to a place the client is going to ("we'll celebrate it in Goa", "le célébrer à Goa", "in Udaipur feiern"), or words such as "during our stay", "while we are in", "pendant notre séjour", "während der Reise", "auf einer Reise". A past celebration ("we celebrated ... in Goa last year") does not count.
  5. a surprise, or a proposal, counts as planned on the trip only when no date says otherwise
- The words that decided it are kept (`timing_evidence`) and quoted in the timing note. When the day is not known the note says to ask the client which day.
- **Who**: "I" just before the occasion ("I turn 60", "I'm retiring", "Ich gehe ... in den Ruhestand") is the client; girlfriend, boyfriend, fiancé(e), copine, compagne, Freundin and Verlobte are partner words (Freundinnen stays friends); "his" / "her" (and French son / sa / ses, German sein / ihr) point back to the last person named before them that fits (a "her" never points to a husband).

### Check on new example sentences (new examples, not blind)

The frozen test set was **not** scored again. The changes were checked only on 38 new example sentences (14 English, 12 French, 12 German, one occasion each), written for this check and kept in `data/common_occasion/new_examples/` (not in git), apart from the test set.

- They were checked first against the Inquiry Extractor's gold set (60), held-out set 1 (45), the corrections (1) and the frozen occasion test set (36), with the same closeness rules used for training data (hashes only). The check flagged 5 sentences as too close (a shared run of 6 words); they were reworded before any scoring.
- The labels were written before the rules were changed, but by the person who then wrote the rules, with the target wording in mind. So these numbers are optimistic and must not be compared with, or mixed with, the scored-once test result above.

| New examples, not blind (38 occasions, all found) | Before the changes | After the changes |
|---|---|---|
| Who it is for | 28 / 38 | 36 / 38 |
| Timing (during / outside the trip) | 15 / 38 | 36 / 38 |
| Trip day | 32 / 38 | 37 / 38 |

Still wrong after the changes: "For her birthday I'd like to take my mother ..." (the person is named after "her"); "meiner Partnerin" too far before "Heiratsantrag"; and one French month-only date ("en mars" against a trip "en mai") read as unclear instead of outside the trip.

## Price indication from Hotel Rate Prediction (step 7)

Code: `src/common_occasion/price.py`. It uses `predict_rate()` from `src/uc21_rates/predict.py` as it is; nothing is trained and the locked 2017 test set is not used.

- **Which suggestions**: those whose experience is tied to a type of stay in the experience list (for example a dinner at a heritage hotel, or a tented camp). Other suggestions have no price.
- **Inputs from the enquiry**: arrival date (trip start), nights (trip start to end, or the trip length), adults and children, and the type of stay (one the enquiry asks for, if the experience is tied to it).
- **The type of stay** is matched to one of the two hotels the model knows: beachfront, villa, overwater villa, private pool, tented camp, safari lodge, eco-lodge and houseboat to the resort hotel; heritage or palace hotel, boutique hotel, 5-star, suite, connecting rooms and family room to the city hotel. This match is rough.
- **Defaults**, always listed with the price: no year, 2027; no day, the 15th; no dates, 15 October (typical arrival month in the training data); no length, 3 nights; no adults, 2; no children mentioned, 0; more adults or children than the model saw in one booking (4 and 3), capped. Room type A, bed and breakfast, travel agent channel and 43 days ahead are never in an enquiry, so they always take the typical values from the training data.
- **Where it shows**: on each suggestion on the review page (with the inputs and defaults), in the draft message for the client (with a warning line), and in `POST /occasion/plan` as `price` on each suggestion.
- **Warning shown with every price**: the model learned from two Portuguese hotels (a city hotel and a resort hotel, bookings from 2015-2016), not from South Asian luxury hotels, and gives 2015-2016 price levels. It is a rough guide in EUR, not a quote. Its calibrated range held 71.0% of the locked 2017 rates (target 80%), so the range is not a guarantee.
- **Without the model files** (or if they cannot be read) the planner works as before and the suggestion says "price not available".

Example output, one enquiry (not a measured result): "My husband turns 50 on 14 March and we will be in Udaipur from 10 to 20 March 2027 with our two kids, staying in a palace hotel." The lake dinner gets about 90 EUR a night (range 66-120 EUR), priced as the city hotel for 10 nights, 2 adults (default) and 2 children.

## Limits

- The experience list holds generic ideas, with no supplier names, prices or availability. The travel team arranges the details once a suggestion is approved.
- The place lookup (city, region, country) was written by hand and should be checked by the travel team.
- The survey figures in the use case selection sheet are about travellers in general, not luxury or South Asia, and are not results of this project.
- Suggestions are in English for staff; the client never sees them directly.
- No real customer enquiries were used.
- The timing and person rules are word lists. They miss a person named after "her", words far from the occasion, and anything outside the Inquiry Extractor's occasion word lists. French son / sa / ses do not tell whether the person is a man or a woman.
- The improved timing has only been checked on new examples written by the same person (not blind). There is no blind number for it yet.
- The price guide comes from two Portuguese hotels at 2015-2016 prices. It is in EUR, is not a quote, and should not be shown to a client as a price. Room type, meal plan and booking channel are always defaults, and the stay-type match to the two hotels is rough.
- The French and German words added for timing and persons have not been checked by a native speaker.

## Open items

- A blind check of the planner: enquiries written by colleagues (for example together with the Inquiry Extractor's held-out set 2), scored once.
- Inquiry Extractor: a month or date that belongs to the occasion is still read as the trip date when it is the only date in the enquiry ("part à la retraite en juin").
- Real hotel rate data from the company, so the price guide can be about South Asian luxury hotels; until then it stays a rough guide.
- The travel team to check the experience list, the place lookup and the stay-type match.
- A native French and German check of the word lists.

## Hand-over

- Run: `python app/common_occasion_demo.py` (port 8005) or `POST /occasion/plan` on the API (port 8001). The home page (port 8004) links everything.
- Tests: `python -m pytest tests/test_common_occasion.py tests/test_common_occasion_demo.py tests/test_common_occasion_evaluate.py tests/test_common_occasion_timing.py tests/test_common_occasion_price.py`.
- The frozen test set and its single result stay in `data/common_occasion/testset/`; `evaluate.py` refuses to score it again. Any later change must be checked on new examples (`python -m src.common_occasion.new_examples`) and reported as "new examples, not blind".
- Reviews are saved in `data/common_occasion/reviews.jsonl` on the computer running the demo; they are not training data.

