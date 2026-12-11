"""Tests for the transformer tagger preparation: label alignment, span scores, the Colab data export,
the ONNX tagger (with a small tokenizer and a fake ONNX session) and the API fallback.

No trained transformer is needed: models/uc2_xlmr/ does not exist until training on Colab is approved.
"""

import importlib.util
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from tokenizers import Tokenizer, normalizers
from tokenizers.models import WordPiece
from tokenizers.pre_tokenizers import WhitespaceSplit
from tokenizers.processors import TemplateProcessing

from src.uc2_extractor import tagger as tagger_module
from src.uc2_extractor.extract import extract_profile
from src.uc2_extractor.schema import check_evidence
from src.uc2_extractor.training.labels import IGNORE_TAG, TAGS
from src.uc2_extractor.transformer import colab_train_xlmr as colab
from src.uc2_extractor.transformer import export_data
from src.uc2_extractor.transformer.align import (IGNORE_INDEX, align_labels, first_piece_rows, span_scores,
                                                 word_spans)
from src.uc2_extractor.transformer.onnx_tagger import OnnxTokenTagger

ROOT = Path(__file__).resolve().parents[1]

# --- alignment ----------------------------------------------------------------------------------


def test_only_the_first_piece_of_a_word_gets_its_label():
    # <s> Zan ##zi ##bar in May </s>
    word_ids = [None, 0, 0, 0, 1, 2, None]
    assert align_labels(word_ids, [5, 0, 7]) == [IGNORE_INDEX, 5, IGNORE_INDEX, IGNORE_INDEX, 0, 7, IGNORE_INDEX]


def test_an_ignored_word_stays_ignored():
    assert align_labels([None, 0, 1, None], [IGNORE_INDEX, 3]) == [IGNORE_INDEX, IGNORE_INDEX, 3, IGNORE_INDEX]


def test_first_piece_rows_and_a_word_cut_off_by_truncation():
    assert first_piece_rows([None, 0, 0, 1, None], 3) == [1, 3, None]


def test_word_spans_follow_the_bio_rule():
    tags = ["B-DATE", "I-DATE", "O", "I-BUDGET", "B-DATE", "I-DESTINATION"]
    assert word_spans(tags) == {(0, 1, "DATE"), (3, 3, "BUDGET"), (4, 4, "DATE"), (5, 5, "DESTINATION")}


def test_span_scores_are_exact_span_counts():
    gold = [["B-DATE", "I-DATE", "O", "B-DESTINATION"]]
    pred = [["B-DATE", "O", "O", "B-DESTINATION"]]
    s = span_scores(gold, pred)
    assert s["DESTINATION"] == {"precision": 1.0, "recall": 1.0, "f1": 1.0, "tp": 1, "fp": 0, "fn": 0}
    assert (s["DATE"]["tp"], s["DATE"]["fp"], s["DATE"]["fn"]) == (0, 1, 1)
    assert (s["ALL"]["tp"], s["ALL"]["fp"], s["ALL"]["fn"]) == (1, 1, 1)
    assert s["ALL"]["f1"] == 0.5


def test_span_scores_skip_predictions_on_ignored_words():
    gold = [["O", "O"]]
    pred = [["B-BUDGET", "O"]]
    assert span_scores(gold, pred, [[True, False]])["ALL"]["fp"] == 0
    assert span_scores(gold, pred)["ALL"]["fp"] == 1


def test_span_scores_with_nothing_found():
    assert span_scores([["O"]], [["O"]])["ALL"] == {"precision": 0.0, "recall": 0.0, "f1": 0.0, "tp": 0, "fp": 0, "fn": 0}


# --- Colab script helpers (they run here without PyTorch) --------------------------------------


def test_colab_helpers_map_ign_to_the_ignore_index():
    index = {t: i for i, t in enumerate(TAGS)}
    assert colab.IGNORE_TAG == IGNORE_TAG
    assert colab.word_label_ids(["O", IGNORE_TAG, "B-DATE"], index) == [0, IGNORE_INDEX, index["B-DATE"]]
    gold, ignored = colab.gold_for_scoring({"tags": ["B-DATE", IGNORE_TAG]})
    assert gold == ["B-DATE", "O"] and ignored == [False, True]


def test_colab_word_tags_use_the_first_piece():
    tags = ["O", "B-DESTINATION", "I-DESTINATION"]
    logits = np.array([[9, 0, 0], [0, 9, 0], [0, 0, 9], [9, 0, 0], [9, 0, 0]], dtype=float)
    assert colab.word_tags(logits, [None, 0, 0, 1, None], 3, tags) == ["B-DESTINATION", "O", "O"]


def test_colab_script_refuses_a_folder_with_a_test_score(tmp_path):
    (tmp_path / "results.json").write_text("{}", encoding="utf-8")
    with pytest.raises(SystemExit, match="already scored"):
        colab.main(["--data", str(tmp_path), "--out", str(tmp_path)])


def test_colab_script_does_not_import_pytorch_at_module_level():
    source = (ROOT / "src" / "uc2_extractor" / "transformer" / "colab_train_xlmr.py").read_text(encoding="utf-8")
    top = [line for line in source.splitlines() if line.startswith(("import ", "from "))]
    assert not any("torch" in line or "transformers" in line for line in top)


# --- export for Colab ---------------------------------------------------------------------------


class FakeIndex:
    def __init__(self, protected=()):
        self.protected = set(protected)

    def check(self, text):
        return "exact" if text in self.protected else None


def example(i, source="synthetic", text="We fly to Kerala in May", language="en"):
    return {"id": f"x-{i}", "source": source, "language": language, "text": text,
            "spans": [{"start": 10, "end": 16, "label": "DESTINATION"}]}


def test_export_refuses_sources_that_may_not_leave_the_laptop():
    for source in ("gold", "heldout", "corrections", "customer"):
        with pytest.raises(ValueError, match="may not go to Colab"):
            export_data.build([example(1, source=source)], FakeIndex())


def test_export_drops_and_counts_text_close_to_a_test_set():
    examples = [example(i) for i in range(20)] + [example(99, text="Protected enquiry text")]
    splits, dropped = export_data.build(examples, FakeIndex({"Protected enquiry text"}))
    assert dropped == Counter({"too_close_to_test_text:exact": 1})
    assert sum(len(v) for v in splits.values()) == 20
    words_tags = next(r for v in splits.values() for r in v)
    assert words_tags["words"] == ["We", "fly", "to", "Kerala", "in", "May"]
    assert words_tags["tags"] == ["O", "O", "O", "B-DESTINATION", "O", "O"]


def test_export_writes_files_and_a_manifest(tmp_path):
    splits, dropped = export_data.build([example(i) for i in range(30)], FakeIndex())
    manifest = export_data.write(splits, tmp_path, {"gold": 60}, dropped)
    assert manifest["tags"] == list(TAGS) and manifest["ignore_tag"] == IGNORE_TAG
    assert manifest["checked_against"] == {"gold": 60} and manifest["dropped"] == {}
    total = 0
    for name in export_data.SPLITS:
        rows = [json.loads(x) for x in (tmp_path / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()]
        assert len(rows) == manifest["files"][name]["examples"]
        total += len(rows)
    assert total == 30
    assert json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8")) == manifest


def test_labels_by_language_needs_enough_examples():
    rows = [{"language": "en", "tags": ["B-DATE"]}] * 3 + [{"language": "fr", "tags": ["B-DATE"]}]
    assert export_data.labels_by_language(rows, minimum=2) == {"en": ["DATE"], "fr": []}


def test_the_export_folder_is_git_ignored():
    assert export_data.OUT_DIR.relative_to(ROOT).parts[0] == "data"


# --- ONNX tagger with a small tokenizer and a fake session -------------------------------------

VOCAB = ["[UNK]", "<s>", "</s>", "we", "fly", "to", "zanzi", "##bar", "in", "may", "and", "then", "home"]
TAG_LIST = ["O", "B-DESTINATION", "I-DESTINATION", "B-DATE", "I-DATE"]


def small_tokenizer():
    tok = Tokenizer(WordPiece({w: i for i, w in enumerate(VOCAB)}, unk_token="[UNK]"))
    tok.normalizer = normalizers.Lowercase()
    tok.pre_tokenizer = WhitespaceSplit()
    tok.post_processor = TemplateProcessing(single="<s> $A </s>", special_tokens=[("<s>", 1), ("</s>", 2)])
    return tok


class FakeSession:
    """Logits from the piece id: 'zanzi' is a destination, 'may' a date; '##bar' says DATE to show
    that only first pieces count."""

    def __init__(self):
        self.calls = []

    def run(self, outputs, feeds):
        ids = feeds["input_ids"][0]
        assert feeds["attention_mask"].shape == feeds["input_ids"].shape
        self.calls.append(len(ids))
        logits = np.zeros((1, len(ids), len(TAG_LIST)), dtype=np.float32)
        for i, piece in enumerate(ids):
            word = VOCAB[piece]
            best = {"zanzi": 1, "##bar": 3, "may": 3}.get(word, 0)
            logits[0, i, best] = 4.0
        return [logits]


def onnx_tagger(max_pieces=512, session=None):
    info = {"tags": TAG_LIST, "max_pieces": max_pieces,
            "labels_by_language": {"en": ["DESTINATION", "DATE"], "fr": ["DATE"], "de": ["DATE"]}}
    return OnnxTokenTagger(session=session or FakeSession(), tokenizer=small_tokenizer(), info=info)


def test_onnx_tagger_tags_words_from_their_first_piece():
    tags, scores = onnx_tagger().predict(["We", "fly", "to", "Zanzibar", "in", "May"], "en")
    assert tags == ["O", "O", "O", "B-DESTINATION", "O", "B-DATE"]
    assert len(scores) == 6 and all(0.0 < s <= 1.0 for s in scores)
    assert scores[3] == pytest.approx(np.exp(4) / (np.exp(4) + 4))


def test_onnx_tagger_splits_long_input_without_splitting_words():
    words = ["We", "fly", "to", "Zanzibar", "in", "May", "and", "then", "home"]
    session = FakeSession()
    short = onnx_tagger(max_pieces=6, session=session)          # 4 pieces per chunk
    assert short.predict(words, "en") == onnx_tagger().predict(words, "en")
    assert len(session.calls) > 1 and max(session.calls) <= 6


def test_onnx_tagger_labels_per_language():
    t = onnx_tagger()
    assert t.labels_for("en") == {"DESTINATION", "DATE"}
    assert t.labels_for("fr") == {"DATE"}
    assert t.labels_for(None) == {"DATE"}                        # only what every language has
    assert t.label_for("ACCOMMODATION", "villa") == (None, 0.0)


def test_onnx_tagger_fills_an_empty_field_with_correct_offsets():
    text = "We fly to Zanzibar in May"
    assert extract_profile(text).destination == []
    p = extract_profile(text, tagger=onnx_tagger())
    assert p.destination == ["Zanzibar"]
    ev = [e for e in p.evidence if e.field == "destination"]
    assert ev and text[ev[0].start:ev[0].end] == "Zanzibar"
    assert check_evidence(p, text) == []


def test_missing_transformer_model_is_reported_not_raised(tmp_path, monkeypatch):
    with pytest.raises(FileNotFoundError, match="trained on Colab"):
        OnnxTokenTagger(tmp_path)
    from src.uc2_extractor.transformer import onnx_tagger as module

    monkeypatch.setattr(module, "default_xlmr_tagger", lambda: OnnxTokenTagger(tmp_path))
    ok, message = tagger_module.check_tagger("xlmr")
    assert ok is False and message.startswith("Transformer tagger (XLM-RoBERTa, ONNX) not available")


# --- API ----------------------------------------------------------------------------------------

spec = importlib.util.spec_from_file_location("uc2_api_transformer", ROOT / "app" / "uc2_api.py")
api = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api)


def test_api_falls_back_to_rules_without_the_transformer():
    with TestClient(api.create_app(load_model=False, load_tagger=False, load_rates=False)) as c:
        health = c.get("/health").json()
        body = c.post("/extract", json={"text": "We fly to Zanzibar in May", "mode": "rules_xlmr"}).json()
    assert health["xlmr_loaded"] is False
    assert body["mode_requested"] == "rules_xlmr" and body["mode_used"] == "rules"
    assert "transformer tagger is not available" in body["note"]
    assert body["profile"]["destination"] == []


def test_api_uses_the_transformer_when_it_is_loaded():
    with TestClient(api.create_app(load_model=False, load_tagger=False, load_rates=False,
                                   xlmr_tagger=onnx_tagger())) as c:
        assert c.get("/health").json()["xlmr_loaded"] is True
        body = c.post("/extract", json={"text": "We fly to Zanzibar in May", "mode": "rules_xlmr"}).json()
    assert body["mode_used"] == "rules_xlmr" and body["note"] is None
    assert body["profile"]["destination"] == ["Zanzibar"]


# --- comparison on labelled sets (tiny made-up set, fake tagger) --------------------------------


def test_compare_scores_each_mode_on_each_set(tmp_path):
    from src.uc2_extractor.transformer import compare

    (tmp_path / "enquiries.csv").write_text("id,language,text\nT1-en,en,We fly to Zanzibar in May\n", encoding="utf-8")
    (tmp_path / "labels.csv").write_text("id,field,gold_value\nT1-en,language,en\nT1-en,destination,Zanzibar\n",
                                         encoding="utf-8")
    result = compare.compare({"tiny": tmp_path}, {"rules only": False, "rules + transformer": onnx_tagger()})
    modes = result["sets"]["tiny"]
    assert "optimistic" in result["note"]
    assert modes["rules only"]["f1_by_field"]["destination"] in (None, 0.0)  # found nothing
    assert modes["rules + transformer"]["f1_by_field"]["destination"] == 1.0
    assert modes["rules + transformer"]["field_errors"] < modes["rules only"]["field_errors"]
    assert modes["rules only"]["f1_by_language"]["fr"] is None
