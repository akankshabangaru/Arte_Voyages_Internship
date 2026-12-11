"""Score the Special Occasion Journey Planner once on its frozen synthetic test set.

The test set is data/common_occasion/testset/occasion_test.jsonl (git-ignored). Each line:
    {"id": "E01", "lang": "en", "text": "...",
     "occasions": [{"occasion": "birthday", "milestone": 70, "who": "parent", "date": "02-06",
                    "timing": "during the trip", "trip_day": 5}]}
An enquiry without an occasion has "occasions": []. "date" is "MM-DD", "--MM" (month only) or null.
The labelling rules are in docs/common_occasion_planner.md and were written before the set.

Steps:
    python -m src.common_occasion.evaluate --freeze    (once: records the SHA-256 of the test set)
    python -m src.common_occasion.evaluate             (once: scores it and writes results.json)

Scoring refuses to run if the test set changed after freezing, or if results.json already exists.
What is measured:
- occasion found: precision, recall and F1 over (enquiry, occasion) pairs, end to end (Inquiry Extractor
  rules find the occasion; an occasion found in an enquiry without one is a false alarm)
- for each occasion found correctly: milestone, who, date, timing and trip day, exact match.
  A value given where the label is empty counts as invented; an empty value where the label
  has one counts as missed.
- suggestions: enquiries with an occasion found that got at least one suggestion, and two rule
  checks (a suggestion away from the requested destinations; an adults-only one with children).
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Optional

from .catalogue import default_catalogue
from .details import OccasionDetail
from .places import relation
from .planner import OccasionPlan, plan

ROOT = Path(__file__).resolve().parents[2]
TESTSET_DIR = ROOT / "data" / "common_occasion" / "testset"
TESTSET = TESTSET_DIR / "occasion_test.jsonl"
FROZEN = TESTSET_DIR / "FROZEN.txt"
RESULTS = TESTSET_DIR / "results.json"
DETAILS = ("milestone", "who", "date", "timing", "trip_day")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def _date_value(d: OccasionDetail) -> Optional[str]:
    if d.date is None:
        return None
    return f"{d.date.month:02d}-{d.date.day:02d}" if d.date.day else f"--{d.date.month:02d}"


def _system_value(d: OccasionDetail, key: str):
    return _date_value(d) if key == "date" else getattr(d, key)


def _ratio(a: int, b: int) -> Optional[float]:
    return round(a / b, 3) if b else None


def _prf(tp: int, fp: int, fn: int) -> dict:
    p, r = _ratio(tp, tp + fp), _ratio(tp, tp + fn)
    f1 = round(2 * p * r / (p + r), 3) if p and r else (0.0 if p is not None and r is not None else None)
    return {"tp": tp, "fp": fp, "fn": fn, "precision": p, "recall": r, "f1": f1}


def score(records: list[dict], plans: list[OccasionPlan]) -> dict:
    """Pure scoring: labelled records and the plans made for them, in the same order."""
    counts = {lang: {"tp": 0, "fp": 0, "fn": 0} for lang in ("en", "fr", "de")}
    details = {k: {"correct": 0, "wrong": 0, "invented": 0, "missed": 0, "both_empty": 0} for k in DETAILS}
    errors = []
    with_occasion = with_suggestion = away = adults_with_children = 0
    for rec, p in zip(records, plans):
        gold = {o["occasion"]: o for o in rec["occasions"]}
        found = {d.occasion: d for d in p.occasions}
        c = counts[rec["lang"]]
        for label in found:
            if label in gold:
                c["tp"] += 1
            else:
                c["fp"] += 1
                errors.append({"id": rec["id"], "what": "occasion", "label": None, "system": label})
        for label in gold:
            if label not in found:
                c["fn"] += 1
                errors.append({"id": rec["id"], "what": "occasion", "label": label, "system": None})
        for label in set(gold) & set(found):
            for key in DETAILS:
                want, got = gold[label].get(key), _system_value(found[label], key)
                if want is None and got is None:
                    details[key]["both_empty"] += 1
                elif want == got:
                    details[key]["correct"] += 1
                else:
                    kind = "invented" if want is None else "missed" if got is None else "wrong"
                    details[key][kind] += 1
                    errors.append({"id": rec["id"], "what": f"{label} {key}", "label": want, "system": got})
        if found:
            with_occasion += 1
            with_suggestion += bool(p.suggestions)
            ids = {s.experience_id for s in p.suggestions}
            children = bool(p.profile.travellers.children) or any(a < 18 for a in p.profile.travellers.ages)
            for e in default_catalogue().experience:
                if e.id not in ids:
                    continue
                if p.destinations and not any(relation(pl, d) for pl in e.places for d in p.destinations):
                    away += 1
                if e.adults_only and children:
                    adults_with_children += 1
    total = {k: sum(c[k] for c in counts.values()) for k in ("tp", "fp", "fn")}
    for k in DETAILS:
        d = details[k]
        d["accuracy"] = _ratio(d["correct"] + d["both_empty"], sum(d[x] for x in ("correct", "wrong", "invented",
                                                                                  "missed", "both_empty")))
    return {
        "enquiries": len(records),
        "occasion_labels": sum(len(r["occasions"]) for r in records),
        "occasion_found": {"all": _prf(**total), **{lang: _prf(**c) for lang, c in counts.items()}},
        "details_on_correct_occasions": details,
        "suggestions": {"enquiries_with_occasion_found": with_occasion,
                        "with_at_least_one_suggestion": with_suggestion,
                        "suggestions_away_from_destinations": away,
                        "adults_only_suggested_with_children": adults_with_children},
        "errors": errors,
    }


def freeze(testset: Path = TESTSET, frozen: Path = FROZEN) -> str:
    if frozen.exists():
        raise SystemExit("already frozen; the test set must not change")
    digest = sha256(testset)
    frozen.write_text(f"{digest}  {testset.name}\n", encoding="utf-8")
    return digest


def run_once(testset: Path = TESTSET, frozen: Path = FROZEN, results: Path = RESULTS) -> dict:
    if not frozen.exists():
        raise SystemExit("freeze the test set first: python -m src.common_occasion.evaluate --freeze")
    if frozen.read_text(encoding="utf-8").split()[0] != sha256(testset):
        raise SystemExit("the test set changed after it was frozen; not scoring")
    if results.exists():
        raise SystemExit("this test set was already scored once; not scoring again")
    records = load(testset)
    out = score(records, [plan(r["text"]) for r in records])
    out["scored_once"] = True
    out["test_set_sha256"] = sha256(testset)
    results.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Score the occasion planner once on its frozen test set.")
    ap.add_argument("--freeze", action="store_true", help="record the SHA-256 of the test set (once)")
    args = ap.parse_args(argv)
    if args.freeze:
        print("frozen:", freeze())
        return
    out = run_once()
    print(json.dumps({k: v for k, v in out.items() if k != "errors"}, indent=2))
    print(f"{len(out['errors'])} errors listed in {RESULTS}")


if __name__ == "__main__":
    main()
