"""Check the occasion planner on NEW example sentences (written after the first test scoring).

These examples are NOT the frozen test set in data/common_occasion/testset/ and are never mixed
with it. They were written by the planner's author while improving the timing and "who" rules,
so every number from them is "new examples, not blind" and is optimistic. The frozen test set
keeps its single scoring from 27 November 2026.

File: data/common_occasion/new_examples/examples.jsonl (git-ignored), same format as the test set:
    {"id": "N-en-01", "lang": "en", "text": "...",
     "occasions": [{"occasion": "birthday", "who": "partner", "timing": "during the trip", "trip_day": null}]}

Before scoring, every example is checked against the Inquiry Extractor's gold, held-out and corrections sets and
against the frozen test set (hashes only, with the same rules as for training data). An example
that is too close to any of them stops the run.

    python -m src.common_occasion.new_examples              (writes results.json next to the examples)
    python -m src.common_occasion.new_examples --out FILE
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

from src.uc2_extractor.training.dedupe import ProtectedIndex, protected_texts

from .evaluate import TESTSET, load
from .planner import plan

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES_DIR = ROOT / "data" / "common_occasion" / "new_examples"
EXAMPLES = EXAMPLES_DIR / "examples.jsonl"
RESULTS = EXAMPLES_DIR / "results.json"
LABEL = "new examples, not blind"
CHECKED = ("who", "timing", "trip_day")


def protected_index(testset: Path = TESTSET) -> tuple[ProtectedIndex, dict[str, int]]:
    """Inquiry Extractor gold, held-out and corrections texts, plus the frozen occasion test set (hashes only)."""
    index, counts = ProtectedIndex(), {}
    texts = list(protected_texts())
    if testset.exists():
        texts += [("occasion test set", r["text"]) for r in load(testset)]
    for name, text in texts:
        index.add(text)
        counts[name] = counts.get(name, 0) + 1
    return index, counts


def too_close(records: list[dict], index: ProtectedIndex) -> list[tuple[str, str]]:
    """(id, reason) for every example too close to protected text, or to an earlier example."""
    out, seen = [], ProtectedIndex()
    for r in records:
        reason = index.check(r["text"]) or (seen.check(r["text"]) and "repeats an earlier example")
        if reason:
            out.append((r["id"], reason))
        seen.add(r["text"])
    return out


def score(records: list[dict]) -> dict:
    """Occasions found, and exact match of who / timing / trip day on the occasions found."""
    found = missed = 0
    right = {k: 0 for k in CHECKED}
    errors = []
    for r in records:
        p = plan(r["text"], prices=False)
        by_label = {d.occasion: d for d in p.occasions}
        for gold in r["occasions"]:
            d = by_label.get(gold["occasion"])
            if d is None:
                missed += 1
                errors.append({"id": r["id"], "what": "occasion", "gold": gold["occasion"], "got": None})
                continue
            found += 1
            got = {"who": d.who, "timing": d.timing, "trip_day": d.trip_day}
            for k in CHECKED:
                if got[k] == gold.get(k):
                    right[k] += 1
                else:
                    errors.append({"id": r["id"], "what": k, "gold": gold.get(k), "got": got[k]})
    return {
        "label": LABEL,
        "examples": len(records),
        "occasion_labels": found + missed,
        "occasions_found": found,
        "on_found_occasions": {k: {"right": right[k], "of": found,
                                   "accuracy": round(right[k] / found, 3) if found else None} for k in CHECKED},
        "errors": errors,
    }


def run(examples: Path = EXAMPLES, out: Optional[Path] = RESULTS, testset: Path = TESTSET) -> dict:
    records = load(examples)
    index, counts = protected_index(testset)
    close = too_close(records, index)
    if close:
        raise SystemExit(f"examples too close to protected text, fix them first: {close}")
    result = score(records)
    result["dedupe_checked_against"] = counts
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Check the occasion planner on new example sentences (not blind).")
    ap.add_argument("--examples", type=Path, default=EXAMPLES)
    ap.add_argument("--out", type=Path, default=RESULTS)
    args = ap.parse_args(argv)
    r = run(args.examples, args.out)
    print(f"{r['label']}: {r['examples']} examples, {r['occasions_found']} of {r['occasion_labels']} occasions found")
    for k, v in r["on_found_occasions"].items():
        print(f"  {k}: {v['right']} / {v['of']}")
    print(f"dedupe checked against: {r['dedupe_checked_against']}")


if __name__ == "__main__":
    main()
