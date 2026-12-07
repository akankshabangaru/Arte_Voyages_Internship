"""Tests for the timing and "who" rules of the occasion planner added after the first test scoring.

All enquiries here are new, written for these tests; none comes from the gold, held-out or
corrections sets or from the frozen occasion test set (checked in test_common_occasion_demo.py).
"""

import json

import pytest

from src.common_occasion import new_examples as NE
from src.common_occasion.details import holiday_timing, occasion_details
from src.common_occasion.planner import plan
from src.uc2_extractor.extract import extract_profile
from src.uc2_extractor.schema import ClientProfile, PartialDate, TravelDates


def first(text, label=None):
    ds = occasion_details(text, extract_profile(text))
    return next(d for d in ds if label is None or d.occasion == label)


def check_spans(text, d):
    for span in (d.evidence, d.who_evidence, d.date_evidence, d.timing_evidence):
        if span is not None:
            assert text[span.start:span.end] == span.text


# --- who ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, who, quoted", [
    ("I turn 70 next year and would love to see Bhutan in April.", "client", "I"),
    ("I'm retiring this summer, so we are thinking of Sri Lanka.", "client", "I'm"),
    ("Ich gehe nächstes Jahr in den Ruhestand und wir träumen von Nepal.", "client", "Ich"),
    ("We want to surprise my girlfriend for her birthday in Kochi.", "partner", "girlfriend"),
    ("Meine Freundin hat im Juli Geburtstag und wir fliegen nach Goa.", "partner", "Meine Freundin"),
    ("Mit meinen Freundinnen feiern wir einen Geburtstag in Goa.", "friend", "meinen Freundinnen"),
    ("My dad and I want to fly to Delhi; his 75th birthday is close.", "parent", "dad"),
    ("Mon père et moi irons à Jaipur pour fêter ses 80 ans.", "parent", "père"),
    ("Unser Sohn kommt mit nach Kandy, und wir feiern seinen 21. Geburtstag dort.", "child", "Sohn"),
    ("My son flies with us to Colombo for his graduation.", "child", "son"),
])
def test_who_new_words(text, who, quoted):
    d = first(text)
    assert d.who == who
    assert d.who_evidence.text == quoted
    check_spans(text, d)


@pytest.mark.parametrize("text", [
    "My husband loves Goa and her birthday is a big one this year.",   # "her" does not fit "husband"
    "We think about Goa because her birthday is in May.",              # nobody named before "her"
])
def test_his_or_her_without_a_fitting_person_stays_empty(text):
    assert first(text).who is None


def test_english_son_is_not_read_as_french_son():
    d = first("Our son turns 18 and we plan Agra in May.")
    assert d.who == "child" and d.who_evidence.text == "Our son"


# --- timing ------------------------------------------------------------------------------------

def test_celebrating_at_the_destination_is_during_the_trip_even_with_a_date_outside():
    text = "We are in Kochi from 2 to 9 May 2027. My wife's birthday is 30 June but we will celebrate it in Kochi."
    d = first(text)
    assert d.timing == "during the trip" and d.trip_day is None
    assert d.timing_evidence.text == "celebrate it in Kochi"
    assert "ask which day" in d.timing_note
    check_spans(text, d)
    p = plan(text, prices=False)
    assert not any("outside the trip" in f.message for f in p.flags)
    assert any("ask the client which day" in n for s in p.suggestions for n in s.notes)


@pytest.mark.parametrize("text, cue", [
    ("For our anniversary in Goa we would like something special, any week in March.", None),
    ("Nous voulons fêter notre anniversaire de mariage à Kandy en août.", "fêter notre anniversaire de mariage à Kandy"),
    ("Unseren Hochzeitstag wollen wir in Pokhara feiern, Ende Mai.", "Pokhara feiern"),
    ("My wife's birthday falls during our stay in Leh in July.", "during our stay"),
    ("Mon fils fête ses 20 ans pendant notre séjour à Hampi.", "pendant notre séjour"),
    ("Mein Vater hat während unserer Reise in Amritsar Geburtstag.", "während unserer Reise"),
])
def test_words_saying_it_is_on_the_trip(text, cue):
    d = first(text)
    if cue is None:
        assert d.timing == "unclear"                  # "anniversary in Goa" alone does not say when
    else:
        assert d.timing == "during the trip" and d.timing_evidence.text == cue
        check_spans(text, d)


def test_past_celebration_is_not_a_cue():
    d = first("We celebrated my birthday in Goa two years ago; now Sikkim, 3 to 10 May 2027.")
    assert d.timing != "during the trip"


def test_surprise_is_on_the_trip_unless_a_date_says_otherwise():
    assert first("A surprise for my husband's birthday in Agra would be lovely.").timing == "during the trip"
    text = "Our trip to Agra is 5 to 9 May 2027. My husband's birthday is 2 June; maybe a surprise."
    d = first(text)
    assert d.timing == "outside the trip"            # a surprise is a weak cue: the date decides


def test_proposal_is_planned_on_the_trip():
    d = first("I plan to propose to my boyfriend in Galle, some time in February.")
    assert d.occasion == "proposal" and d.timing == "during the trip" and d.who == "partner"


def test_family_reunion_is_the_whole_trip():
    text = "A family reunion in Kerala, 20 of us, 4 to 11 April 2027."
    d = first(text)
    assert d.timing == "during the trip" and d.timing_note == "the whole trip is the occasion"
    p = plan(text, prices=False)
    assert not any("date of the family reunion" in f.message for f in p.flags)


@pytest.mark.parametrize("text, timing, day", [
    ("Christmas in Goa please, from 18 December 2027 to 1 January 2028.", "during the trip", 8),
    ("Noël à Kandy, du 23 décembre 2027 au 30 décembre 2027.", "during the trip", 3),
    ("Silvester auf den Malediven, vom 28. Dezember 2027 bis 5. Januar 2028.", "during the trip", 4),
    ("New Year in Galle: 30 Dec 2027 to 8 Jan 2028.", "during the trip", 2),
    ("We go to Goa from 3 to 12 December 2027 and are home for Christmas.", "outside the trip", None),
    ("Christmas somewhere warm, maybe Goa.", "unclear", None),
])
def test_christmas_and_new_year_when_the_trip_covers_them(text, timing, day):
    d = first(text, "Christmas or New Year")
    assert (d.timing, d.trip_day) == (timing, day)
    assert d.date is None                       # the labelling rules keep the date empty for holidays


def test_holiday_notes_and_flags():
    text = "Christmas in Goa please, from 18 December 2027 to 1 January 2028."
    p = plan(text, prices=False)
    assert not any("date of the Christmas" in f.message for f in p.flags)
    notes = [n for s in p.suggestions for n in s.notes]
    assert any(n.startswith("book for day 8 of the trip (25 December (Christmas)") for n in notes)
    out = plan("We go to Goa from 3 to 12 December 2027 and are home for Christmas.", prices=False)
    assert any(f.message == "the Christmas or New Year seems to fall outside the trip dates" for f in out.flags)


def test_holiday_timing_with_no_trip_dates():
    p = ClientProfile(dates=TravelDates(start=PartialDate(month=12), end=PartialDate(month=1)))
    assert holiday_timing("Christmas", p)[0] == "unclear"
    assert holiday_timing("Christmas", ClientProfile())[0] == "unclear"


def test_a_date_inside_the_trip_still_gives_the_day():
    text = "My husband turns 50 on 14 March and we will celebrate it in Udaipur, 10 to 20 March 2027."
    d = first(text)
    assert d.timing == "during the trip" and d.trip_day == 5 and d.timing_evidence is None


# --- new example check -------------------------------------------------------------------------

def test_new_examples_are_checked_against_protected_text():
    index = NE.ProtectedIndex()
    index.add("We would like a quiet week by the sea in Goa for our anniversary in May.")
    records = [{"id": "a", "text": "We would like a quiet week by the sea in Goa for our anniversary in May."},
               {"id": "b", "text": "Something completely different: tigers in Ranthambore next spring."},
               {"id": "c", "text": "Something completely different: tigers in Ranthambore next spring."}]
    close = dict(NE.too_close(records, index))
    assert close["a"] == "exact" and "b" not in close and close["c"]


def test_new_examples_score_is_labelled_not_blind(tmp_path):
    rec = {"id": "x", "lang": "en", "text": "I turn 60 and we will celebrate it in Udaipur, 6 to 14 April 2027.",
           "occasions": [{"occasion": "birthday", "who": "client", "timing": "during the trip", "trip_day": None},
                         {"occasion": "anniversary", "who": None, "timing": "unclear", "trip_day": None}]}
    r = NE.score([rec])
    assert r["label"] == "new examples, not blind"
    assert r["occasions_found"] == 1 and r["occasion_labels"] == 2
    assert r["on_found_occasions"]["timing"] == {"right": 1, "of": 1, "accuracy": 1.0}
    f = tmp_path / "ex.jsonl"
    f.write_text(json.dumps(rec) + "\n", encoding="utf-8")
    out = tmp_path / "res.json"
    NE.run(f, out, testset=tmp_path / "missing.jsonl")
    assert json.loads(out.read_text(encoding="utf-8"))["label"] == "new examples, not blind"


def test_new_examples_live_apart_from_the_frozen_test_set():
    assert NE.EXAMPLES.parent != NE.TESTSET.parent
    assert NE.RESULTS.name == "results.json" and NE.RESULTS.parent == NE.EXAMPLES_DIR
