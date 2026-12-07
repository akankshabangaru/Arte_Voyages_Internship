"""Tests for freezing and scoring held-out set 2 once. They use a tiny made-up set in a temporary
folder; the real held-out set 2 folder is never read here."""

import json

import pytest

from src.uc2_extractor import heldout2

ENQUIRIES = "id,language,text\nT1-en,en,We would like to visit Kerala for 10 nights.\n"
LABELS = "id,field,gold_value\nT1-en,language,en\nT1-en,destination,Kerala\nT1-en,duration,10 nights\n"


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "enquiries.csv").write_text(ENQUIRIES, encoding="utf-8")
    (tmp_path / "labels.csv").write_text(LABELS, encoding="utf-8")
    return tmp_path


def test_freeze_writes_hashes_once(folder):
    hashes = heldout2.freeze(folder, training_texts=[], today="2027-01-10")
    assert heldout2.frozen_hashes(folder) == hashes
    assert "FROZEN on 2027-01-10" in (folder / "FROZEN.txt").read_text(encoding="utf-8")
    with pytest.raises(SystemExit, match="already frozen"):
        heldout2.freeze(folder, training_texts=[])


def test_freeze_needs_labels_for_every_enquiry(folder):
    (folder / "labels.csv").write_text("id,field,gold_value\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="labels missing"):
        heldout2.freeze(folder, training_texts=[])


def test_freeze_refuses_text_that_is_in_the_training_data(folder):
    with pytest.raises(SystemExit, match="also in the training data"):
        heldout2.freeze(folder, training_texts=["We would like to visit Kerala for 10 nights."])


def test_score_needs_a_frozen_set(folder):
    with pytest.raises(SystemExit, match="freeze the set first"):
        heldout2.score(folder, available=lambda v: False)


def test_score_refuses_a_set_changed_after_freezing(folder):
    heldout2.freeze(folder, training_texts=[])
    (folder / "labels.csv").write_text(LABELS + "T1-en,budget,\n", encoding="utf-8")
    with pytest.raises(SystemExit, match="changed after freezing"):
        heldout2.score(folder, available=lambda v: False)


def test_score_runs_once_and_lists_modes_that_were_missing(folder):
    heldout2.freeze(folder, training_texts=[])
    result = heldout2.score(folder, available=lambda v: False)
    assert list(result["modes"]) == ["rules"]
    assert result["not_available"] == ["rules_tagger", "rules_tagger_v2", "rules_xlmr"]
    assert result["enquiries"] == {"en": 1, "fr": 0, "de": 0}
    rules = result["modes"]["rules"]
    assert rules["f1_by_field"]["destination"] == 1.0 and rules["f1_by_language"]["fr"] is None
    assert json.loads((folder / "SCORED_ONCE.json").read_text(encoding="utf-8")) == result
    with pytest.raises(SystemExit, match="already scored once"):
        heldout2.score(folder, available=lambda v: False)


def test_the_score_command_does_not_print_enquiry_text(folder, capsys, monkeypatch):
    heldout2.freeze(folder, training_texts=[])
    monkeypatch.setattr(heldout2, "_available", lambda version: False)
    assert heldout2.main(["score", "--folder", str(folder)]) == 0
    out = capsys.readouterr().out
    assert "rules: F1 en 1.0" in out and "do not score this set again" in out
    assert "Kerala for 10 nights" not in out
