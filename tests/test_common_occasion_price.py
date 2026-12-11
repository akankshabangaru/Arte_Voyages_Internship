"""Tests for step 7 of the occasion planner: the price indication from Hotel Rate Prediction.

The enquiries here are written for these tests (checked against the test sets in
test_common_occasion_demo.py). Tests that need the trained rate model are skipped when the
model files are not on this computer. Nothing here scores the locked 2017 test set.
"""

import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.common_occasion import price as PR
from src.common_occasion.planner import plan
from src.uc2_extractor.extract import extract_profile

ROOT = Path(__file__).resolve().parents[1]
MODEL_DIR = ROOT / "models" / "uc21_rates"
HAS_MODEL = (MODEL_DIR / "hgb.joblib").exists() and (MODEL_DIR / "typical.json").exists()
needs_model = pytest.mark.skipif(not HAS_MODEL, reason="Hotel rate model files are not on this computer")

CAMP = ("We celebrate our 25th anniversary in Jaisalmer from 4 to 9 November 2027, two adults and one child, "
        "and would love a tented camp.")
NO_STAY = "My sister turns 40 and we are heading to Varanasi."


def suggestion(p, exp_id):
    return next(s for s in p.suggestions if s.experience_id == exp_id)


def test_stay_type_prefers_what_the_enquiry_asks_for():
    profile = extract_profile("We want a beachfront hotel in Goa.")
    assert PR.stay_type_for(["tented camp", "beachfront"], profile) == ("beachfront", True)
    assert PR.stay_type_for(["tented camp"], profile) == ("tented camp", False)
    assert PR.stay_type_for([], profile) == (None, False)


def test_every_stay_type_maps_to_a_hotel_the_model_knows():
    from src.uc2_extractor import lexicon as lx
    assert set(PR.HOTEL_FOR_STAY) == set(lx.ACCOMMODATION)
    assert set(PR.HOTEL_FOR_STAY.values()) == {"City Hotel", "Resort Hotel"}


def test_missing_model_files_give_price_not_available(tmp_path):
    p = plan(CAMP, rate_model_dir=tmp_path)
    priced = [s for s in p.suggestions if s.price is not None]
    assert priced, "a hotel-linked suggestion is expected for this enquiry"
    for s in priced:
        assert s.price.available is False and s.price.rate is None
        assert s.price.message.startswith("price not available")
    assert p.suggestions and p.status.startswith("draft")          # the planner still works


def test_suggestions_without_a_stay_get_no_price():
    p = plan(NO_STAY)
    assert p.suggestions
    stays = {e.id: e.accommodation for e in __import__("src.common_occasion.catalogue",
                                                         fromlist=["x"]).default_catalogue().experience}
    for s in p.suggestions:
        assert (s.price is not None) == bool(stays[s.experience_id])


def test_prices_can_be_switched_off():
    assert all(s.price is None for s in plan(CAMP, prices=False).suggestions)


@needs_model
def test_price_comes_from_the_uc21_model_with_inputs_from_the_enquiry():
    from src.uc21_rates.predict import predict_rate
    p = plan(CAMP)
    s = suggestion(p, "jaisalmer-desert-dinner")
    pr = s.price
    assert pr.available and pr.currency == "EUR" and pr.low <= pr.rate <= pr.high
    assert pr.stay_type == "tented camp" and pr.hotel_model == "Resort Hotel"
    assert pr.inputs["arrival_date"] == "2027-11-04" and pr.inputs["nights"] == 5
    assert pr.inputs["adults"] == 2 and pr.inputs["children"] == 1
    # the number is exactly what the rate model gives for these inputs: nothing is made up
    r = predict_rate(pr.inputs)
    assert (pr.rate, pr.low, pr.high, pr.range_method) == (r["rate"], r["low"], r["high"], r["range_method"])
    assert any("room type" in d for d in pr.defaults_used)
    assert not any("adults" in d for d in pr.defaults_used)
    assert "two Portuguese hotels" in pr.note and "not a quote" in pr.note


@needs_model
def test_missing_inputs_use_stated_defaults():
    p = plan("Honeymoon in the Maldives, overwater villa please.")
    pr = next(s.price for s in p.suggestions if s.price is not None)
    assert pr.available
    said = " | ".join(pr.defaults_used)
    assert "arrival date not in the enquiry" in said
    assert "length of stay not in the enquiry" in said
    assert "number of adults not in the enquiry" in said
    assert "no children mentioned" in said
    assert pr.inputs["arrival_date"].startswith(str(PR.DEFAULT_YEAR))


@needs_model
def test_year_length_and_party_size_limits():
    p = plan("Our anniversary: Jaisalmer from 6 to 11 March, 6 adults, tented camp.")
    pr = next(s.price for s in p.suggestions if s.price is not None)
    assert pr.inputs["arrival_date"] == f"{PR.DEFAULT_YEAR}-03-06"
    assert any("year of the trip not in the enquiry" in d for d in pr.defaults_used)
    assert pr.inputs["adults"] == 4 and any("6 adults is more than" in d for d in pr.defaults_used)
    p = plan("A birthday in Jaisalmer for 12 nights in a tented camp in February 2027.")
    pr = next(s.price for s in p.suggestions if s.price is not None)
    assert pr.inputs["nights"] == 12 and pr.inputs["arrival_date"] == "2027-02-15"
    assert any("15th of the month" in d for d in pr.defaults_used)


@needs_model
def test_say_price_line():
    pr = next(s.price for s in plan(CAMP).suggestions if s.price is not None)
    line = PR.say_price(pr)
    assert line.startswith("about ") and "EUR a night" in line and line.endswith("tented camp")
    assert PR.say_price(PR.not_available("x")) == "price not available: x"


def test_price_code_never_trains_or_scores():
    src = (ROOT / "src" / "common_occasion" / "price.py").read_text(encoding="utf-8")
    for word in ("train", "calibrate", "evaluate", "test_lock"):
        assert f"import {word}" not in src and f"uc21_rates.{word}" not in src


def test_api_returns_the_price_field():
    spec = importlib.util.spec_from_file_location("uc2_api_for_price", ROOT / "app" / "uc2_api.py")
    api = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(api)
    with TestClient(api.create_app(load_model=False, load_tagger=False, load_rates=False)) as c:
        body = c.post("/occasion/plan", json={"text": CAMP}).json()
    priced = [s["price"] for s in body["suggestions"] if s["price"] is not None]
    assert priced
    for pr in priced:
        assert pr["available"] in (True, False) and "not a quote" in pr["note"]
        if not pr["available"]:
            assert pr["message"].startswith("price not available")


def test_demo_page_shows_the_price_and_the_draft_caveat():
    spec = importlib.util.spec_from_file_location("occasion_demo_for_price", ROOT / "app" / "common_occasion_demo.py")
    demo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(demo)
    page = demo.render_page().decode("utf-8")
    assert "function priceBox" in page and "Price guide: about " in page
    assert "learned from two " in page and "Portuguese hotels. It is not a quote" in page
    assert "two Portuguese hotels" in demo.INFO["price"]
    status, out = demo.handle_plan({"text": CAMP})
    assert status == 200 and any(s["price"] for s in out["plan"]["suggestions"])
