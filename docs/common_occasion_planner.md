# Common Use Case: Special Occasion Journey Planner (C2)

Last updated: 27 November 2026. Status: steps 1 to 6 of 8 done (see below).

## What it does

It finds birthdays, anniversaries and other milestones in a trip request, then suggests personal experiences for them, for example a private anniversary dinner at a heritage property during a Rajasthan stay. A travel manager reviews the suggestions before anything goes to the client.

It is called the common use case because it is built on top of the two specific use cases:

- **UC 2.2 Inquiry Extractor (EN / FR / DE)** reads the enquiry and finds the occasion, the destinations, the dates, the travellers, interests, dietary needs and special requests. The planner uses its output as it is.
- **UC 2.1 Hotel Rate Prediction (first version)** is planned to give a price indication for hotel-based suggestions (step 7). It is not connected yet.

Code: `src/common_occasion/`, demo page `app/common_occasion_demo.py` (port 8005), API endpoint `POST /occasion/plan` in `app/uc2_api.py`. Tests: `tests/test_common_occasion.py` and `tests/test_common_occasion_demo.py`.

## Plan and progress

| Step | What | Status |
|---|---|---|
| 1 | Name, scope and docs | done |
| 2 | Occasion details: milestone, who it is for, its date, whether it falls during the trip | done |
| 3 | Experience list: checked format, ideas for every destination and occasion | done |
| 4 | Matching and ranking with reasons, notes and flags; occasion can be set by hand | done |
| 5 | API endpoint and a review screen for the travel manager (approve, reject, note, draft message) | done |
| 6 | Evaluation: a synthetic occasion test set, frozen and scored once | done (results below) |
| 7 | Link to UC 2.1: price indication for hotel-based suggestions | not started |
| 8 | Final docs and hand-over | not started |

## How it works

1. **Read the enquiry.** The UC 2.2 extractor runs in rules-only mode, its best mode so far.
2. **Occasion details.** For each occasion found:
   - milestone: a number written next to the occasion ("turns 50", "40 ans de mariage", "25. Hochzeitstag", "our 30th wedding anniversary"), or a traditional anniversary name (silver 25, pearl 30, ruby 40, golden 50, diamond 60)
   - who it is for: partner, couple, client, parent, child, grandparent, friend or group, from words such as "my husband", "our", "de ma mère", "meiner Mutter"
   - its date: a date in the same sentence, close to the occasion words, that is not the trip's own date
   - timing: during the trip (with the day number), outside the trip, or unclear
   - a honeymoon or babymoon is the whole trip, so it has no single day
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

Try it:

```
python app/common_occasion_demo.py      (http://localhost:8005; http://localhost:8005/?sample=0 opens the first sample)
python -m src.common_occasion.planner --text "My husband turns 50 on 14 March and we will be in Udaipur from 10 to 20 March 2027."
python -m src.common_occasion.planner --text "Two weeks in Rajasthan in October." --occasion anniversary
python -m src.common_occasion.planner --text "..." --json
```

## Review page

The demo page (port 8005) has six sample enquiries in English, French and German, written for the demo and checked against the gold, held-out and corrections sets so none is close to a test text. For each enquiry it shows:

1. the enquiry with the occasion, milestone, person, occasion date, destinations and interests highlighted
2. a table of what was understood, and the flags
3. the draft suggestions with points, reasons (quoting the enquiry) and notes
4. a review panel: approve or reject each suggestion with a note, save the review, and a draft message for the client built from the approved suggestions (to edit before sending)

Reviews are saved on this computer only, in `data/common_occasion/reviews.jsonl` (not in git). The server checks each review against a fresh plan, so a review can only refer to suggestions that were really made. Reviews are a record of decisions, not training data.

## Changes made in UC 2.2 for this use case

Two small additions. The extractor's behaviour and results did not change:

- `find_date_mentions()` in `src/uc2_extractor/dates.py` lists every date in the text, not only the trip dates, so the planner can find the date of a birthday
- `occasion_hits()` in `src/uc2_extractor/extract.py` gives the place of each occasion in the text

## Evaluation rules (written before the test set)

- The test set is synthetic: 36 enquiries, 12 each in English, French and German, 4 of them without any occasion (34 occasion labels). It is written after the planner was built, by the same person, so it is **not blind**. It is frozen with a SHA-256 fingerprint and scored **once**; nothing is changed after seeing the result.
- It is kept in `data/common_occasion/testset/` (not in git) and checked against the UC 2.2 gold, held-out and corrections sets so no enquiry is close to them.
- Labels, per occasion, as a person reads the enquiry:
  - occasion: one of the UC 2.2 occasion labels
  - milestone: the number of years when it is written (in digits, words, or as silver 25, pearl 30, ruby 40, golden 50, diamond 60); otherwise empty
  - who: filled only when a word names the person: client ("I", "my"), couple ("our" with an anniversary, honeymoon or babymoon), partner, parent, child, grandparent, friend, group ("our" with another occasion); otherwise empty
  - date: the day and month of the occasion when written ("MM-DD"), or the month alone ("--MM"); empty when not written, also for Christmas or New Year
  - timing: "during the trip" when the occasion date falls inside the trip dates, or the enquiry says it is celebrated during the trip, or the occasion is the trip itself (honeymoon, babymoon, family reunion); "outside the trip" when its date is outside the trip and nothing says it is celebrated on the trip; otherwise "unclear"
  - trip day: only when the date and the trip start are both known (day 1 is the first day)
- What is scored is listed at the top of `src/common_occasion/evaluate.py`: occasion found (precision, recall, F1, end to end with the UC 2.2 rules), exact match of each detail on correctly found occasions, and two rule checks on the suggestions.

## Results

**First and only scoring** of the synthetic test set (36 enquiries, 34 occasion labels), 27 November 2026. Written by the planner's author after the planner was built, so it is **not blind**: treat it as a first measurement, not a guarantee. The set is frozen (SHA-256 in `data/common_occasion/testset/FROZEN.txt`) and will not be scored again.

| Occasion found (end to end, UC 2.2 rules) | Precision | Recall | F1 |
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

What went wrong (from the error list, nothing was changed after scoring):
- **Timing** is the weakest part. The planner only says "during the trip" when it finds a date inside the trip dates. It does not yet read "celebrate ... while in Goa", a proposal "in Udaipur", a family reunion, or Christmas inside 22 December - 3 January.
- **Trip dates across two months** ("28 March to 6 April", "du 28 avril au 8 mai") are not read by UC 2.2, so the trip dates and the occasion date get mixed up.
- **Wording outside the UC 2.2 word lists** was missed: "aura 18 ans", "pars à la retraite", "wird am 21. Januar 50", "Abschluss"; and person words such as "I", "son", "her", "girlfriend", "Freundin" (read as friend).

Compare with UC 2.2's real number for the occasion field (held-out set 1, rules only, first run): precision 1.00, recall 0.40. The much higher recall here (0.88) is most likely because this set was written by someone who knows the word lists. This is why the travel manager can still set the occasion by hand.

## Limits

- The experience list holds generic ideas, with no supplier names, prices or availability. The travel team arranges the details once a suggestion is approved.
- The place lookup (city, region, country) was written by hand and should be checked by the travel team.
- The survey figures in the use case selection sheet are about travellers in general, not luxury or South Asia, and are not results of this project.
- Suggestions are in English for staff; the client never sees them directly.
- No real customer enquiries were used.
