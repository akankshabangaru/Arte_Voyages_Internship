"""Tests for the occasion planner's review module, demo page and API endpoint."""

import importlib.util
import json
import threading
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.common_occasion import review as R
from src.common_occasion.planner import plan

ROOT = Path(__file__).resolve().parents[1]


def _load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "app" / file)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


demo = _load("common_occasion_demo", "common_occasion_demo.py")
api = _load("uc2_api_for_occasion", "uc2_api.py")

TEXT = "My husband turns 50 on 14 March and we will be in Udaipur from 10 to 20 March 2027."


# --- review ----------------------------------------------------------------------------------

def test_review_is_checked_against_a_fresh_plan_and_saved(tmp_path):
    path = tmp_path / "reviews.jsonl"
    first = plan(TEXT).suggestions[0].experience_id
    req = R.ReviewRequest(text=TEXT, decisions=[{"experience_id": first, "decision": "approved", "note": "nice"}])
    record = R.save_review(req, path)
    assert record["decisions"][0]["title"] and record["occasions"] == ["birthday"]
    assert R.count_reviews(path) == 1
    assert json.loads(path.read_text(encoding="utf-8").splitlines()[0])["decisions"][0]["decision"] == "approved"


def test_review_rejects_experiences_that_were_not_suggested_or_decided_twice(tmp_path):
    path = tmp_path / "reviews.jsonl"
    with pytest.raises(ValueError):
        R.save_review(R.ReviewRequest(text=TEXT, decisions=[{"experience_id": "maldives-spa-for-two",
                                                             "decision": "approved"}]), path)
    first = plan(TEXT).suggestions[0].experience_id
    twice = [{"experience_id": first, "decision": "approved"}, {"experience_id": first, "decision": "rejected"}]
    with pytest.raises(ValueError):
        R.save_review(R.ReviewRequest(text=TEXT, decisions=twice), path)
    assert R.count_reviews(path) == 0


def test_reviews_file_is_inside_the_ignored_data_folder():
    assert R.REVIEWS_FILE.relative_to(ROOT).parts[0] == "data"


# --- demo page --------------------------------------------------------------------------------

def test_page_is_safe_and_lists_samples_and_progress(tmp_path):
    page = demo.render_page(tmp_path / "none.jsonl").decode("utf-8")
    assert "innerHTML" not in page and "document.write" not in page and "insertAdjacentHTML" not in page
    assert "Special Occasion Journey Planner" in page and "Experience list" in page
    assert all(s["label"] in page for s in demo.SAMPLES)
    assert "</script>" not in page.split("const STATE = ", 1)[1].split(";\n", 1)[0]
    # all 8 steps are done
    assert all(status == "done" for _, status in demo.PROGRESS)
    assert [step for step, _ in demo.PROGRESS if step[0].isdigit()][-1].startswith("8.")


def test_results_table_reads_the_single_scoring_and_says_when_there_is_none(tmp_path):
    assert demo.test_results(tmp_path / "missing.json") is None
    f = tmp_path / "results.json"
    f.write_text(json.dumps({"enquiries": 3, "occasion_found": {"all": {"precision": 1.0, "recall": 0.5, "f1": 0.667}},
                             "details_on_correct_occasions": {"timing": {"accuracy": 0.25}}}), encoding="utf-8")
    rows = demo.test_results(f)
    assert rows[0][1].startswith("3 synthetic enquiries") and "not blind" in rows[0][1]
    assert ["Occasion found (all)", "P 1.00 / R 0.50 / F1 0.67"] in rows
    assert ["During / outside the trip", "accuracy 0.25"] in rows
    page = demo.render_page(tmp_path / "none.jsonl", f).decode("utf-8")
    assert "P 1.00 / R 0.50 / F1 0.67" in page


def test_samples_are_not_from_the_test_sets():
    # the samples were written for the demo; none may be (or be close to) a gold, held-out or corrections text
    # also checked against the frozen occasion test set (hashes only; it is never scored again)
    from src.common_occasion.new_examples import protected_index

    index, counts = protected_index()
    if not sum(counts.values()):
        pytest.skip("test sets are not on this computer")
    assert [s["label"] for s in demo.SAMPLES if index.check(s["text"])] == []
    # the same for every sentence-length text in the planner's tests
    import ast
    close = []
    for f in ("test_common_occasion.py", "test_common_occasion_demo.py", "test_common_occasion_timing.py",
              "test_common_occasion_price.py"):
        if not (ROOT / "tests" / f).exists():
            continue
        for node in ast.walk(ast.parse((ROOT / "tests" / f).read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value.split()) >= 5:
                if index.check(node.value):
                    close.append((f, node.lineno))
    assert close == []


def test_handle_plan_and_errors():
    status, out = demo.handle_plan({"text": TEXT})
    assert status == 200 and out["plan"]["suggestions"][0]["experience_id"] == "udaipur-lake-dinner"
    assert demo.handle_plan({"text": "   "})[0] == 400
    assert demo.handle_plan(None)[0] == 400
    assert demo.handle_plan({"text": "x" * (demo.MAX_CHARS + 1)})[0] == 400
    assert demo.handle_plan({"text": TEXT, "occasions": ["wedding"]})[0] == 400
    assert demo.handle_plan({"text": TEXT, "occasions": "birthday"})[0] == 400
    status, out = demo.handle_plan({"text": "Two weeks in Rajasthan.", "occasions": ["anniversary"]})
    assert status == 200 and out["plan"]["occasion_source"] == "set by travel manager"


def test_handle_review(tmp_path):
    path = tmp_path / "r.jsonl"
    first = plan(TEXT).suggestions[0].experience_id
    ok = demo.handle_review({"text": TEXT, "occasions": None,
                             "decisions": [{"experience_id": first, "decision": "rejected", "note": ""}]}, path)
    assert ok == (200, {"saved": True, "review_count": 1})
    assert demo.handle_review({"text": TEXT, "decisions": []}, path)[0] == 400
    assert demo.handle_review({"text": TEXT, "decisions": [{"experience_id": "nope", "decision": "approved"}]},
                              path)[0] == 400
    assert demo.handle_review("not json", path)[0] == 400


def test_server_answers_on_a_free_port(tmp_path):
    server = demo.make_server(0, tmp_path / "r.jsonl")
    port = server.server_address[1]
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    try:
        for path in ("/", "/?sample=0"):
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5) as r:
                assert r.status == 200 and b"Special Occasion" in r.read()
        req = urllib.request.Request(f"http://127.0.0.1:{port}/plan", data=json.dumps({"text": TEXT}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as r:
            assert json.loads(r.read())["plan"]["status"].startswith("draft")
    finally:
        server.shutdown()
        server.server_close()


# --- API endpoint ------------------------------------------------------------------------------

@pytest.fixture
def client():
    with TestClient(api.create_app(load_model=False, load_tagger=False, load_rates=False)) as c:
        yield c


def test_api_occasion_plan(client):
    r = client.post("/occasion/plan", json={"text": TEXT})
    assert r.status_code == 200
    body = r.json()
    assert body["status"].startswith("draft") and body["suggestions"][0]["experience_id"] == "udaipur-lake-dinner"
    assert body["occasions"][0]["milestone"] == 50


def test_api_occasion_plan_errors_never_echo_the_text(client):
    secret = "Secret enquiry about Udaipur"
    for payload in ({"text": secret, "occasions": ["wedding"]}, {"text": "   "}, {"text": secret, "extra": 1}):
        r = client.post("/occasion/plan", json=payload)
        assert r.status_code == 422 and secret not in r.text
