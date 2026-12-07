"""Test for the home page: numbers come from the results files, and a missing file says so."""

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("home", ROOT / "app" / "home.py")
home = importlib.util.module_from_spec(spec)
spec.loader.exec_module(home)
NO_API = "http://127.0.0.1:9/openapi.json"  # nothing listens here


def test_home_numbers_come_from_the_results_files_and_missing_files_say_so(tmp_path):
    missing = home.headline_numbers(tmp_path, NO_API)
    assert set(missing) == {"extractor", "highlighter", "rates", "occasion", "api"}
    assert {n["value"] for card in missing.values() for n in card} == {"not available", "0"}  # 0 reviews saved

    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "uc2_results.md").write_text(
        "- **The only fair number is the first held-out run** (0.11 / 0.22 / 0.33). Later numbers are optimistic.",
        encoding="utf-8")
    crf = tmp_path / "models" / "uc2_crf"
    crf.mkdir(parents=True)
    (crf / "comparison_v2.json").write_text(json.dumps({"heldout": {"errors": {"rules only": 7, "rules + v2": 9}}}),
                                            encoding="utf-8")
    (crf / "crf_tagger.json").write_text(json.dumps({"dev_report": {
        lang: {"ALL": {"f1": f1}} for lang, f1 in (("en", 0.5), ("fr", 0.25), ("de", 0.125))}}), encoding="utf-8")
    rates = tmp_path / "models" / "uc21_rates"
    rates.mkdir(parents=True)
    (rates / "metrics.json").write_text(json.dumps({"overall": {"gradient_boosting": {"mae": 12.345},
                                                                "baseline": {"mae": 20.0}}}), encoding="utf-8")
    numbers = home.headline_numbers(tmp_path, NO_API)
    values = {card: [n["value"] for n in rows] for card, rows in numbers.items()}
    assert values["extractor"] == ["en 0.11 / fr 0.22 / de 0.33", "7 / 9"]
    assert values["highlighter"] == ["en 0.50 / fr 0.25 / de 0.12"]
    assert values["rates"] == ["12.35 / 20.00 EUR", "not available"]  # calibration file still missing
    assert values["api"] == ["not available"]  # no API running at that address
    assert values["occasion"] == ["not available", "not available", "0"]  # nothing scored, no catalogue, no reviews
    tset = tmp_path / "data" / "common_occasion" / "testset"
    tset.mkdir(parents=True)
    (tset / "results.json").write_text(json.dumps({"occasion_found": {"all": {"precision": 1.0, "recall": 0.5,
                                                                             "f1": 0.6667}}}), encoding="utf-8")
    assert home.headline_numbers(tmp_path, NO_API)["occasion"][0]["value"] == "1.00 / 0.50 / 0.67"
    real = home.headline_numbers(ROOT, NO_API)["occasion"][1]["value"]
    assert real.isdigit() and int(real) >= 20

    page = home.render_page(numbers).decode("utf-8")
    assert "innerHTML" not in page and "document.write" not in page
    assert all(f'"port": {c["port"]}' in page for c in home.CARDS)
    assert "Common Use Case: Special Occasion Journey Planner (C2)" in page and "all 8 steps" in page
    assert 'mode: "no-cors"' in page


def test_progress_and_roadmap_come_from_git_and_the_roadmap_file(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "roadmap.md").write_text("# Roadmap\n\n## Next\n\n- First step\n- Second step\n\n## Later\n\n- Not this\n",
                                                encoding="utf-8")
    assert home.roadmap(tmp_path) == ["First step", "Second step"]
    assert home.roadmap(tmp_path / "missing") == []
    commits = home.progress(ROOT, limit=3)           # a shallow checkout (as on GitHub) may have only 1 commit
    assert 1 <= len(commits) <= 3 and all(c["date"] and c["subject"] for c in commits)
    page = home.render_page({}, commits, ["First step"]).decode("utf-8")
    assert "First step" in page and commits[0]["subject"] in page and "innerHTML" not in page
