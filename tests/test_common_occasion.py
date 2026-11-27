"""Tests for the Common Use Case: Special Occasion Journey Planner (C2).

All enquiries here are written for these tests; none comes from the gold or held-out sets.
"""

import json
import tomllib

import pytest
from pydantic import ValidationError

from src.common_occasion import places
from src.common_occasion.catalogue import CATALOGUE_FILE, Catalogue, Experience, load_catalogue
from src.common_occasion.details import occasion_details, trip_timing
from src.common_occasion.planner import DRAFT, main, plan
from src.uc2_extractor import lexicon as lx
from src.uc2_extractor.dates import find_date_mentions
from src.uc2_extractor.extract import extract_occasions, extract_profile, occasion_hits
from src.uc2_extractor.schema import ClientProfile, PartialDate, TravelDates

UDAIPUR = ("My husband turns 50 on 14 March and we will be in Udaipur from 10 to 20 March 2027 "
           "with our two kids. We love food, vegetarian.")


def details(text):
    return occasion_details(text, extract_profile(text))


# --- UC 2.2 helpers used by the planner ----------------------------------------------------

def test_find_date_mentions_lists_every_date_with_true_offsets():
    text = "We arrive 10 March 2027; the birthday is 3/4 and we leave in April."
    ms = find_date_mentions(text)
    assert [m.kind for m in ms] == ["date", "ambiguous", "month"]
    assert all(text[m.start:m.end] == m.text for m in ms)
    assert ms[0].first == PartialDate(year=2027, month=3, day=10)
    assert len(ms[1].readings) == 2


def test_occasion_hits_match_extract_occasions_and_offsets():
    text = "Pour célébrer 40 ans de mariage et l'anniversaire de ma fille, rien de mieux."
    hits = occasion_hits(text)
    assert all(text[s:e] for s, e, _ in hits)
    labels, evidence = extract_occasions(text)
    assert labels == list(dict.fromkeys(label for _, _, label in hits))
    assert [(e.start, e.end) for e in evidence] == [(s, e) for s, e, _ in hits]


# --- places --------------------------------------------------------------------------------

def test_every_extractor_destination_is_in_the_place_lookup():
    assert set(lx.DESTINATIONS) == set(places.PARENTS)
    for parents in places.PARENTS.values():
        assert set(parents) <= set(places.PARENTS)


def test_place_lookup_has_no_cycles():
    for p in places.PARENTS:
        assert p not in places.ancestors(p)


@pytest.mark.parametrize("exp_place, wanted, expected", [
    ("Udaipur", "Udaipur", "same place"),
    ("Udaipur", "Rajasthan", "inside the requested area"),
    ("Udaipur", "India", "inside the requested area"),
    ("Rajasthan", "Udaipur", "in the wider area"),
    ("Jaipur", "Golden Triangle", "inside the requested area"),
    ("Paro", "Himalayas", "inside the requested area"),
    ("Goa", "Udaipur", None),          # same country is not enough
    ("Maldives", "Kerala", None),
])
def test_place_relation(exp_place, wanted, expected):
    assert places.relation(exp_place, wanted) == expected


# --- catalogue --------------------------------------------------------------------------------

def test_catalogue_loads_and_covers_every_occasion():
    cat = load_catalogue()
    assert len(cat.experience) >= 50
    assert len({e.id for e in cat.experience}) == len(cat.experience)
    # every occasion the extractor knows has at least one experience made for it
    covered = {o for e in cat.experience for o in e.occasions}
    assert set(lx.OCCASIONS) <= covered and "any" in covered


def test_every_destination_has_its_own_experience():
    # each place the extractor knows has at least one idea in that place or in its own region,
    # not only the country-wide ones
    cat = load_catalogue()
    for d in lx.DESTINATIONS:
        if d in places.COUNTRIES:
            continue
        assert any(places.relation(p, d) in ("same place", "inside the requested area")
                   or (places.relation(p, d) == "in the wider area" and p not in places.COUNTRIES)
                   for e in cat.experience for p in e.places), d


def test_catalogue_has_no_prices_or_supplier_fields():
    raw = tomllib.loads(CATALOGUE_FILE.read_text(encoding="utf-8"))
    keys = {k for e in raw["experience"] for k in e}
    assert not keys & {"price", "cost", "supplier", "rating"}


@pytest.mark.parametrize("bad", [
    {"occasions": ["wedding"]},
    {"occasions": ["any", "birthday"]},
    {"places": ["Paris"]},
    {"interests": ["skiing"]},
    {"accommodation": ["igloo"]},
    {"id": "Has Spaces"},
])
def test_catalogue_rejects_unknown_labels(bad):
    good = dict(id="x", title="t", summary="s", occasions=["birthday"], places=["Goa"],
                adults_only=False, on_the_day=True)
    with pytest.raises(ValidationError):
        Experience(**{**good, **bad})


def test_catalogue_rejects_duplicate_ids():
    e = dict(id="x", title="t", summary="s", occasions=["any"], places=["Goa"], adults_only=False, on_the_day=False)
    with pytest.raises(ValidationError):
        Catalogue(experience=[e, e])


# --- occasion details -------------------------------------------------------------------------

@pytest.mark.parametrize("text, occasion, milestone", [
    ("My husband turns 50 in Goa.", "birthday", 50),
    ("For my 60th birthday we go to Goa.", "birthday", 60),
    ("For her fiftieth birthday we go to Goa.", "birthday", 50),
    ("Our 30th wedding anniversary in Goa.", "anniversary", 30),
    ("Our golden wedding anniversary in the Golden Triangle.", "anniversary", 50),
    ("Cette année, 40 ans de mariage pour nous, au Kerala.", "anniversary", 40),
    ("Nous fêtons nos noces d'or au Kerala.", "anniversary", 50),
    ("Wir feiern unseren 25. Hochzeitstag in Sri Lanka.", "anniversary", 25),
    ("Wir feiern Silberhochzeit in Sri Lanka.", "anniversary", 25),
    ("Mein Mann wird 60, wir reisen nach Nepal.", "birthday", 60),
])
def test_milestone_is_read_from_the_text(text, occasion, milestone):
    d = {x.occasion: x for x in details(text)}[occasion]
    assert d.milestone == milestone
    assert text[d.milestone_evidence.start:d.milestone_evidence.end] == d.milestone_evidence.text


@pytest.mark.parametrize("text", [
    "An anniversary trip to the Golden Triangle.",       # "Golden" is the region, not the 50th
    "Our anniversary trip in 2027 to Goa.",              # a year is not a milestone
    "We are 2 adults celebrating our anniversary in Goa.",
    "A birthday trip for 10 nights in Goa.",
])
def test_no_milestone_is_invented(text):
    assert all(d.milestone is None for d in details(text))


@pytest.mark.parametrize("text, who", [
    ("My husband turns 50 in Goa.", "partner"),
    ("My wife and I celebrate our 30th anniversary in Goa.", "couple"),
    ("For my 60th birthday we go to Goa.", "client"),
    ("It is the birthday of my mother, in Goa.", "parent"),
    ("Nous voulons fêter l'anniversaire de ma mère à Jaipur.", "parent"),
    ("Wir feiern den 70. Geburtstag meiner Mutter in Kathmandu.", "parent"),
    ("We are going to Goa for a birthday.", None),
])
def test_who_the_occasion_is_for(text, who):
    d = details(text)[0]
    assert d.who == who
    if d.who_evidence:
        assert text[d.who_evidence.start:d.who_evidence.end] == d.who_evidence.text


def test_occasion_date_during_the_trip_gives_the_trip_day():
    d = details(UDAIPUR)[0]
    assert d.date == PartialDate(month=3, day=14)
    assert d.timing == "during the trip" and d.trip_day == 5
    assert UDAIPUR[d.date_evidence.start:d.date_evidence.end] == "14 March"


def test_occasion_date_outside_the_trip_is_flagged():
    text = "Trip 10-20 March 2027 to Kerala. My husband turns 50 on 2 May."
    d = details(text)[0]
    assert d.timing == "outside the trip" and d.trip_day is None
    assert any("outside the trip" in f.message for f in plan(text).flags)


def test_ambiguous_occasion_date_keeps_both_readings_and_is_not_guessed():
    text = "For my 60th birthday on 3/4 we go to Bhutan."
    d = details(text)[0]
    assert d.date is None and len(d.date_readings) == 2
    assert any(f.kind == "ambiguous" for f in plan(text).flags)


def test_a_date_in_another_sentence_is_not_the_occasion_date():
    text = "It is my wife's birthday. We land on 14 March in Goa."
    assert details(text)[0].date is None


def test_trip_over_new_year():
    text = "Honeymoon in the Maldives, 20 Dec to 5 Jan. My wife's birthday is on 2 January."
    d = {x.occasion: x for x in details(text)}["birthday"]
    assert d.timing == "during the trip" and d.trip_day == 14


def test_trip_timing_with_months_only():
    p = ClientProfile(dates=TravelDates(start=PartialDate(month=11), end=PartialDate(month=1)))
    assert trip_timing(PartialDate(month=12, day=2), p)[0] == "unclear"      # in the months, day unknown
    assert trip_timing(PartialDate(month=1), p)[0] == "unclear"              # trip over New Year
    assert trip_timing(PartialDate(month=8), p)[0] == "outside the trip"
    assert trip_timing(PartialDate(month=4), extract_profile("We travel in April."))[0] == "unclear"


def test_honeymoon_is_the_whole_trip():
    text = "Honeymoon in the Maldives in June."
    d = details(text)[0]
    assert d.timing == "during the trip"
    assert not any("date of the honeymoon" in f.message for f in plan(text).flags)


# --- the planner ------------------------------------------------------------------------------

def _all_spans(p):
    for d in p.occasions:
        for s in (d.evidence, d.milestone_evidence, d.who_evidence, d.date_evidence):
            if s:
                yield s
    for s in p.suggestions:
        for r in s.reasons:
            if r.evidence:
                yield r.evidence


@pytest.mark.parametrize("text", [
    UDAIPUR,
    "Pour nos noces de rubis (40 ans de mariage !), mon épouse et moi rêvons du Kerala, du 3 au 15 novembre 2027.",
    "Wir feiern unseren 25. Hochzeitstag in Sri Lanka im Februar 2027.",
    "Honeymoon in the Maldives, 20 Dec to 5 Jan, overwater villa please. My wife's birthday is on 2 January.",
])
def test_every_quoted_slice_is_the_real_enquiry_text(text):
    p = plan(text)
    spans = list(_all_spans(p))
    assert spans
    for s in spans:
        assert text[s.start:s.end] == s.text


def test_plan_is_always_a_draft_and_points_add_up():
    p = plan(UDAIPUR)
    assert p.status == DRAFT and p.occasion_source == "enquiry"
    assert p.suggestions
    for s in p.suggestions:
        assert s.points == sum(r.points for r in s.reasons)
    pts = [s.points for s in p.suggestions]
    assert pts == sorted(pts, reverse=True)


def test_suggestions_stay_where_the_client_is_going():
    p = plan(UDAIPUR)
    ids = [s.experience_id for s in p.suggestions]
    assert ids[0] == "udaipur-lake-dinner"
    assert "goa-beach-dinner" not in ids and "maldives-sandbank-dinner" not in ids
    assert any("book for 14 March, day 5" in n for n in p.suggestions[0].notes)
    assert any("vegetarian" in n for n in p.suggestions[0].notes)


def test_adults_only_experiences_are_left_out_when_children_travel():
    p = plan("We celebrate our anniversary in Kerala with our two kids.")
    assert "kerala-ayurveda-for-two" in {e.experience_id for e in p.excluded}
    assert "kerala-ayurveda-for-two" not in {s.experience_id for s in p.suggestions}
    assert "kerala-ayurveda-for-two" in {s.experience_id for s in plan("Our anniversary in Kerala.").suggestions}


def test_no_occasion_means_no_suggestions():
    p = plan("Hello, we want 2 weeks in Rajasthan in October.")
    assert p.occasions == [] and p.suggestions == []
    assert any(f.kind == "missing" and "no occasion" in f.message for f in p.flags)


def test_travel_manager_can_set_the_occasion_and_destination():
    p = plan("Hello, we want 2 weeks in Rajasthan in October.", occasions=["anniversary"])
    assert p.occasion_source == "set by travel manager"
    assert p.suggestions and all(s.occasion == "anniversary" for s in p.suggestions)
    p2 = plan("A birthday trip.", destinations=["Goa"])
    assert p2.destinations == ["Goa"] and p2.suggestions[0].experience_id == "goa-beach-dinner"
    with pytest.raises(ValueError):
        plan("x", occasions=["wedding"])
    with pytest.raises(ValueError):
        plan("x", destinations=["Paris"])


def test_without_a_destination_suggestions_are_not_filtered_and_it_is_flagged():
    p = plan("We are celebrating a birthday.", max_suggestions=100)
    assert len(p.suggestions) > 10
    assert any("no destination" in f.message for f in p.flags)


def test_a_clear_enquiry_has_no_flags():
    assert plan(UDAIPUR).flags == []


def test_plan_is_deterministic():
    assert plan(UDAIPUR).model_dump() == plan(UDAIPUR).model_dump()


def test_command_line(capsys):
    main(["--text", UDAIPUR])
    out = capsys.readouterr().out
    assert "Private dinner by the lake in Udaipur" in out and "draft" in out
    main(["--text", UDAIPUR, "--json"])
    data = json.loads(capsys.readouterr().out)
    assert data["status"] == DRAFT and data["suggestions"]
