# Common Use Case: Special Occasion Journey Planner (C2)

Last updated: 27 November 2026. Status: about half built (steps 1 to 4 of 8 below).

## What it does

It finds birthdays, anniversaries and other milestones in a trip request, then suggests personal experiences for them, for example a private anniversary dinner at a heritage property during a Rajasthan stay. A travel manager reviews the suggestions before anything goes to the client.

It is called the common use case because it is built on top of the two specific use cases:

- **UC 2.2 Inquiry Extractor (EN / FR / DE)** reads the enquiry and finds the occasion, the destinations, the dates, the travellers, interests, dietary needs and special requests. The planner uses its output as it is.
- **UC 2.1 Hotel Rate Prediction (first version)** is planned to give a price indication for hotel-based suggestions (step 7). It is not connected yet.

Code: `src/common_occasion/`. Tests: `tests/test_common_occasion.py`.

## Plan and progress

| Step | What | Status |
|---|---|---|
| 1 | Name, scope and docs | done |
| 2 | Occasion details: milestone, who it is for, its date, whether it falls during the trip | done |
| 3 | Experience catalogue: checked format and a placeholder list | done |
| 4 | Matching and ranking with reasons, notes and flags; occasion can be set by hand | done |
| 5 | API endpoint and a review screen for the travel manager (approve, reject, edit) | not started |
| 6 | Evaluation: a synthetic occasion test set, frozen and scored once | not started |
| 7 | Link to UC 2.1: price indication for hotel-based suggestions | not started |
| 8 | Kenexoft's checked experience list, final docs | not started (needs Kenexoft) |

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
python -m src.common_occasion.planner --text "My husband turns 50 on 14 March and we will be in Udaipur from 10 to 20 March 2027."
python -m src.common_occasion.planner --text "Two weeks in Rajasthan in October." --occasion anniversary
python -m src.common_occasion.planner --text "..." --json
```

## Changes made in UC 2.2 for this use case

Two small additions. The extractor's behaviour and results did not change:

- `find_date_mentions()` in `src/uc2_extractor/dates.py` lists every date in the text, not only the trip dates, so the planner can find the date of a birthday
- `occasion_hits()` in `src/uc2_extractor/extract.py` gives the place of each occasion in the text

## Results

None yet. No evaluation has been run (step 6). The examples in the tests were written for the tests and are not a measurement.

The planner can only be as good as the occasion detection in UC 2.2. The real number for the occasion field (held-out set 1, rules only, first run) is precision 1.00, recall 0.40: it rarely finds a wrong occasion but misses more than half of them. This is why the travel manager can set the occasion by hand.

## Limits

- **The experience list is a placeholder.** It was written for the prototype and has not been checked by Kenexoft. It holds no supplier names, prices or availability. Every result carries a flag saying so.
- The place lookup (city, region, country) was written by hand and should be checked by the travel team.
- The survey figures in the use case selection sheet are about travellers in general, not luxury or South Asia, and are not results of this project.
- Suggestions are in English for staff; the client never sees them directly.
- No real customer enquiries were used.
