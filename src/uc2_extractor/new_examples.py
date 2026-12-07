"""Check the extractor's trip dates and occasions on NEW example sentences (not a test set).

The examples were written for the date and occasion fixes of December 2026, by the person who made
the fixes, so every number from them is "new examples, not blind" and optimistic. They are never
mixed with the real held-out result (held-out set 1, rules only, first run). Held-out set 1 was not
used for these fixes.

File: data/uc2_inquiries/new_examples/dates_occasions.jsonl (git-ignored). Each line:
    {"id": "D-en-01", "lang": "en", "text": "...", "start": "2027-03-28", "end": "2027-04-06",
     "occasion": ["birthday"]}
"start" and "end" are written as PartialDate.to_str() gives them ("2027-03-28", "--03-28", "2027-03",
"--03") or null.

Before scoring, every example is checked against the gold, held-out and corrections sets and the
frozen occasion test set (hashes only); an example too close to any of them stops the run.

    python -m src.uc2_extractor.new_examples
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

from .extract import extract_profile

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = ROOT / "data" / "uc2_inquiries" / "new_examples" / "dates_occasions.jsonl"
LABEL = "new examples, not blind"


def _str(pd) -> Optional[str]:
    return pd.to_str() if pd is not None else None


def score(records: list[dict]) -> dict:
    right = {"start": 0, "end": 0, "occasion": 0}
    errors = []
    for r in records:
        p = extract_profile(r["text"])
        got = {"start": _str(p.dates.start), "end": _str(p.dates.end), "occasion": sorted(p.occasion)}
        gold = {"start": r["start"], "end": r["end"], "occasion": sorted(r["occasion"])}
        for k in right:
            if got[k] == gold[k]:
                right[k] += 1
            else:
                errors.append({"id": r["id"], "what": k, "gold": gold[k], "got": got[k]})
    n = len(records)
    return {"label": LABEL, "examples": n, "right": {k: f"{v} / {n}" for k, v in right.items()}, "errors": errors}


def run(examples: Path = EXAMPLES, out: Optional[Path] = None) -> dict:
    from src.common_occasion.new_examples import protected_index, too_close
    with open(examples, encoding="utf-8") as f:
        records = [json.loads(line) for line in f if line.strip()]
    index, counts = protected_index()
    close = too_close(records, index)
    if close:
        raise SystemExit(f"examples too close to protected text, fix them first: {close}")
    result = score(records)
    result["dedupe_checked_against"] = counts
    out = out or examples.with_name("results.json")
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return result


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="Check dates and occasions on new example sentences (not blind).")
    ap.add_argument("--examples", type=Path, default=EXAMPLES)
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args(argv)
    r = run(args.examples, args.out)
    print(f"{r['label']}: {r['examples']} examples; right: {r['right']}")
    for e in r["errors"]:
        print(f"  {e['id']} {e['what']}: expected {e['gold']}, got {e['got']}")
    print(f"dedupe checked against: {r['dedupe_checked_against']}")


if __name__ == "__main__":
    main()
