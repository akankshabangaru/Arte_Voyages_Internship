"""Tests for scoring the occasion planner: metric correctness and the score-once lock."""

import json

import pytest

from src.common_occasion import evaluate as ev
from src.common_occasion.planner import plan

REC_BIRTHDAY = {"id": "T1", "lang": "en",
                "text": "My husband turns 50 on 14 March and we will be in Udaipur from 10 to 20 March 2027.",
                "occasions": [{"occasion": "birthday", "milestone": 50, "who": "partner", "date": "03-14",
                               "timing": "during the trip", "trip_day": 5}]}
REC_NONE = {"id": "T2", "lang": "en", "text": "Two weeks in Rajasthan in October, palace hotels please.",
            "occasions": []}


def test_perfect_record_scores_full_marks():
    out = ev.score([REC_BIRTHDAY, REC_NONE], [plan(REC_BIRTHDAY["text"]), plan(REC_NONE["text"])])
    assert out["occasion_found"]["all"] == {"tp": 1, "fp": 0, "fn": 0, "precision": 1.0, "recall": 1.0, "f1": 1.0}
    assert all(out["details_on_correct_occasions"][k]["accuracy"] == 1.0 for k in ev.DETAILS)
    assert out["suggestions"]["with_at_least_one_suggestion"] == 1
    assert out["suggestions"]["suggestions_away_from_destinations"] == 0
    assert out["errors"] == []


def test_wrong_missed_and_invented_details_are_counted_apart():
    wrong = {**REC_BIRTHDAY, "occasions": [{"occasion": "birthday", "milestone": 60, "who": None, "date": None,
                                            "timing": "during the trip", "trip_day": 5}]}
    d = ev.score([wrong], [plan(wrong["text"])])["details_on_correct_occasions"]
    assert d["milestone"]["wrong"] == 1 and d["who"]["invented"] == 1 and d["date"]["invented"] == 1
    assert d["timing"]["correct"] == 1
    missed = {**REC_BIRTHDAY, "text": "A birthday trip to Udaipur."}
    d2 = ev.score([missed], [plan(missed["text"])])["details_on_correct_occasions"]
    assert d2["milestone"]["missed"] == 1 and d2["date"]["missed"] == 1


def test_false_alarm_and_missed_occasion():
    alarm = {**REC_NONE, "text": "A birthday trip to Rajasthan."}
    out = ev.score([alarm], [plan(alarm["text"])])["occasion_found"]["all"]
    assert (out["tp"], out["fp"], out["fn"]) == (0, 1, 0)
    missed = {**REC_BIRTHDAY, "text": "Two weeks in Udaipur in March."}
    out = ev.score([missed], [plan(missed["text"])])["occasion_found"]
    assert (out["all"]["fn"], out["all"]["recall"], out["en"]["recall"]) == (1, 0.0, 0.0)


def test_prf_by_hand():
    assert ev._prf(3, 1, 2) == {"tp": 3, "fp": 1, "fn": 2, "precision": 0.75, "recall": 0.6, "f1": 0.667}
    assert ev._prf(0, 0, 0)["precision"] is None


def test_freeze_and_score_only_once(tmp_path):
    ts, fz, res = tmp_path / "t.jsonl", tmp_path / "FROZEN.txt", tmp_path / "results.json"
    ts.write_text("\n".join(json.dumps(r) for r in (REC_BIRTHDAY, REC_NONE)) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        ev.run_once(ts, fz, res)                      # not frozen yet
    ev.freeze(ts, fz)
    with pytest.raises(SystemExit):
        ev.freeze(ts, fz)                             # freezing twice is refused
    out = ev.run_once(ts, fz, res)
    assert out["scored_once"] and res.exists()
    with pytest.raises(SystemExit):
        ev.run_once(ts, fz, res)                      # a second scoring is refused
    res.unlink()
    ts.write_text(ts.read_text(encoding="utf-8") + json.dumps(REC_NONE) + "\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        ev.run_once(ts, fz, res)                      # a changed test set is refused


def test_test_set_lives_in_the_ignored_data_folder():
    assert ev.TESTSET.relative_to(ev.ROOT).parts[0] == "data"
