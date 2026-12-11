"""Tests for the Inquiry Extractor date and occasion rules added in December 2026.

Month-to-month trip ranges, trip dates chosen over another date written earlier (a birthday),
and occasion wordings that were missed. All texts are new and are checked against the test sets
at the end of this file.
"""

import ast
from pathlib import Path

import pytest

from src.common_occasion.details import occasion_details
from src.uc2_extractor import new_examples as NE
from src.uc2_extractor.dates import find_date_mentions, parse_dates
from src.uc2_extractor.extract import extract_profile


def span(text):
    d = parse_dates(text).dates
    return (d.start.to_str() if d.start else None, d.end.to_str() if d.end else None)


@pytest.mark.parametrize("text, expected", [
    ("Maybe Kochi, from April to June.", ("--04", "--06")),
    ("Bhutan, October to November 2027 suits us.", ("2027-10", "2027-11")),
    ("Nous voudrions partir d'octobre à décembre 2027.", ("2027-10", "2027-12")),
    ("Wir denken an Nepal von Oktober bis November.", ("--10", "--11")),
    ("Somewhere warm between December and February 2028.", (None, "2028-02")),   # start year not guessed
    ("Entre mars et avril 2028, si possible.", ("2028-03", "2028-04")),
    ("Zwischen Mai und Juni würden wir gern reisen.", ("--05", "--06")),
    ("Ladakh, mid-June, two weeks.", ("--06", None)),                               # unchanged
])
def test_month_to_month_trip(text, expected):
    got = span(text)
    if expected[0] is None:
        d = parse_dates(text).dates
        assert d.start.month == 12 and d.start.year is None and got[1] == expected[1]
    else:
        assert got == expected


def test_month_choice_is_still_not_a_range():
    d = parse_dates("We could do June or July in Leh.").dates
    assert d.start is None and d.end is None


def test_evidence_of_a_month_range_is_the_real_text():
    text = "Wir denken an Nepal von Oktober bis November."
    m = next(x for x in find_date_mentions(text) if x.kind == "range")
    # the optional dot after a month name (as in "Nov.") is kept, as for every other date pattern
    assert text[m.start:m.end] == m.text and m.text.rstrip(".").endswith("November")


@pytest.mark.parametrize("text, expected", [
    ("Her birthday is 9 May. We fly to Kandy from 4 May to 14 May 2027.", ("2027-05-04", "2027-05-14")),
    ("Am 2. August feiern wir, die Reise geht vom 29. Juli bis 9. August 2027.", ("2027-07-29", "2027-08-09")),
    ("Notre anniversaire tombe le 3 mars ; voyage du 26 février au 8 mars 2027.", ("2027-02-26", "2027-03-08")),
])
def test_joined_trip_dates_win_over_an_earlier_date(text, expected):
    assert span(text) == expected


def test_occasion_date_is_still_found_next_to_the_trip_range():
    text = "Her birthday is 9 May. We fly to Kandy from 4 May to 14 May 2027."
    d = occasion_details(text, extract_profile(text))[0]
    assert d.date.month == 5 and d.date.day == 9 and d.timing == "during the trip" and d.trip_day == 6


@pytest.mark.parametrize("text, label", [
    ("Nos noces de rubis, ce serait à Jaipur.", "anniversary"),
    ("Pour leurs noces d'or, mes parents rêvent de Goa.", "anniversary"),
    ("A ruby wedding trip to Kerala, please.", "anniversary"),
    ("Ma fille aura 30 ans au Rajasthan.", "birthday"),
    ("Mein Vater wird am 3. Mai 80 und wir fahren nach Goa.", "birthday"),
    ("Ich werde im Juni 40, Indien wäre schön.", "birthday"),
    ("Ma mère part à la retraite cet été ; nous pensons au Kerala.", "retirement"),
    ("Zum Schulabschluss unseres Sohnes fliegen wir nach Sri Lanka.", "graduation"),
])
def test_new_occasion_wordings(text, label):
    assert label in extract_profile(text).occasion


@pytest.mark.parametrize("text", [
    "Le guide aura 15 ans de métier, c'est rassurant, pour Hampi.",
    "Je suis à la retraite et j'aimerais voir Hampi.",
    "Wir werden 14 Tage in Kerala bleiben.",
    "Die Gruppe wird 12 Personen haben, Ziel Goa.",
])
def test_no_occasion_is_invented(text):
    assert extract_profile(text).occasion == []


def test_milestone_is_the_number_after_a_date():
    text = "Mein Vater wird am 3. Mai 80 und wir fahren nach Goa."
    d = occasion_details(text, extract_profile(text))[0]
    assert d.milestone == 80     # not 3: the last number in "wird am 3. Mai 80"
    # known limit: the only date in this text is read as the trip date by the extractor, so it is not
    # also the birthday's date


def test_new_example_score_is_labelled_not_blind():
    r = NE.score([{"id": "x", "lang": "en", "text": "Maybe Kochi, from April to June.",
                   "start": "--04", "end": "--06", "occasion": []}])
    assert r["label"] == "new examples, not blind" and r["right"]["start"] == "1 / 1"


def test_texts_in_this_file_are_not_close_to_any_test_set():
    from src.common_occasion.new_examples import protected_index
    index, counts = protected_index()
    if not sum(counts.values()):
        pytest.skip("test sets are not on this computer")
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    close = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
             and len(n.value.split()) >= 5 and index.check(n.value)]
    assert close == []
