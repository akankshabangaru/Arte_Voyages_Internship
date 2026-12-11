"""Test for the home page: numbers come from the results files, and a missing file says so."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("home", ROOT / "app" / "home.py")
home = importlib.util.module_from_spec(spec)
spec.loader.exec_module(home)


def test_home_numbers_come_from_the_results_files_and_missing_files_say_so(tmp_path):
    missing = home.headline_numbers(tmp_path)
    assert set(missing) == {"extractor", "rates", "occasion"}
    assert {n["value"] for card in missing.values() for n in card} == {"not available"}

    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "uc2_results.md").write_text(
        "- **The only fair number is the first held-out run** (0.11 / 0.22 / 0.33). Later numbers are optimistic.",
        encoding="utf-8")
    rates = tmp_path / "models" / "uc21_rates"
    rates.mkdir(parents=True)
    (rates / "metrics.json").write_text(json.dumps({"overall": {"gradient_boosting": {"mae": 12.345},
                                                                "baseline": {"mae": 20.0}}}), encoding="utf-8")
    numbers = home.headline_numbers(tmp_path)
    values = {card: [n["value"] for n in rows] for card, rows in numbers.items()}
    assert values["extractor"] == ["English 0.11 / French 0.22 / German 0.33"]
    assert values["rates"] == ["12.35 EUR", "not available"]  # calibration file still missing
    assert values["occasion"] == ["not available", "not available"]  # nothing scored, no catalogue
    tset = tmp_path / "data" / "common_occasion" / "testset"
    tset.mkdir(parents=True)
    (tset / "results.json").write_text(json.dumps({"occasion_found": {"all": {"precision": 1.0, "recall": 0.5,
                                                                             "f1": 0.6667}}}), encoding="utf-8")
    assert home.headline_numbers(tmp_path)["occasion"][0]["value"] == "0.67"
    real = home.headline_numbers(ROOT)["occasion"][1]["value"]
    assert real.isdigit() and int(real) >= 20


def test_home_page_shows_the_three_use_cases_and_inserts_text_safely():
    page = home.render_page(home.headline_numbers(ROOT)).decode("utf-8")
    assert "innerHTML" not in page and "document.write" not in page
    assert [c["key"] for c in home.CARDS] == ["extractor", "rates", "occasion"]
    assert all(f'"port": {link["port"]}' in page for c in home.CARDS for link in c["links"])
    assert "Special Occasion Journey Planner" in page and '"port": 8001' in page
    assert 'mode: "no-cors"' in page
    assert "Next steps" not in page and "Progress" not in page
