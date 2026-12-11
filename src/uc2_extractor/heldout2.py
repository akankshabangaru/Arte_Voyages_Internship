"""Held-out set 2: freeze it once, then score it once.

Held-out set 2 is written by colleagues who have not seen the extractor (see
data/uc2_inquiries/heldout2/INSTRUCTIONS_FOR_WRITERS.txt). It is the first blind test.

    python -m src.uc2_extractor.heldout2 freeze     after the labels are written, before any scoring
    python -m src.uc2_extractor.heldout2 score      once; it refuses a second run

freeze  checks that every enquiry has labels and that no text is in the training data, then writes
        FROZEN.txt with the SHA-256 of enquiries.csv and labels.csv. It refuses if FROZEN.txt exists.
score   checks the files still match FROZEN.txt, runs every mode that is available in the same run
        (rules only first, then the trained taggers and the transformer if their files exist) and
        writes SCORED_ONCE.json. It refuses if SCORED_ONCE.json exists.

Nothing is printed per enquiry, so the text is not seen while scoring. After scoring, the set must
not be used to improve anything; a later change needs a new blind set.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from .evaluate import LANGS, evaluate, load_gold

HELDOUT2 = Path("data/uc2_inquiries/heldout2")
FROZEN = "FROZEN.txt"
SCORED = "SCORED_ONCE.json"
FILES = ("enquiries.csv", "labels.csv")
MODES = (("rules", False), ("rules_tagger", "v1"), ("rules_tagger_v2", "v2"), ("rules_xlmr", "xlmr"))


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def freeze(folder: Path = HELDOUT2, training_texts=None, today: str | None = None) -> dict:
    if (folder / FROZEN).exists():
        raise SystemExit(f"{folder / FROZEN} exists: the set is already frozen")
    for name in FILES:
        if not (folder / name).exists():
            raise SystemExit(f"{folder / name} is missing")
    enquiries, _ = load_gold(folder)                  # raises if an enquiry has no labels
    if len(enquiries) == 0:
        raise SystemExit("no enquiries yet")
    if training_texts is None:
        training_texts = _training_texts()
    seen = set(training_texts)
    overlap = sorted(r.id for r in enquiries.itertuples() if r.text.strip() in seen)
    if overlap:
        raise SystemExit(f"enquiries also in the training data: {overlap}")
    hashes = {name: sha256(folder / name) for name in FILES}
    today = today or datetime.now(timezone.utc).date().isoformat()
    lines = [f"Held-out set 2 for the Inquiry Extractor. FROZEN on {today} before any scoring.",
             "Do not edit these files. Score once with: python -m src.uc2_extractor.heldout2 score",
             ""] + [f"SHA-256 {name:<14} {h}" for name, h in hashes.items()]
    (folder / FROZEN).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return hashes


def frozen_hashes(folder: Path) -> dict:
    path = folder / FROZEN
    if not path.exists():
        raise SystemExit(f"{path} is missing: freeze the set first")
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0] == "SHA-256":
            out[parts[1]] = parts[2].upper()
    return out


def score(folder: Path = HELDOUT2, modes=MODES, available=None) -> dict:
    if (folder / SCORED).exists():
        raise SystemExit(f"{folder / SCORED} exists: held-out set 2 was already scored once")
    expected = frozen_hashes(folder)
    for name in FILES:
        if expected.get(name) != sha256(folder / name):
            raise SystemExit(f"{name} does not match {FROZEN}: the set changed after freezing")
    if available is None:
        available = _available
    enquiries, labels = load_gold(folder)
    result = {"what": "held-out set 2: written by colleagues, frozen, scored once (blind)",
              "scored_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "enquiries": {lang: int((enquiries["language"] == lang).sum()) for lang in LANGS},
              "sha256": expected, "modes": {}, "not_available": []}
    for name, tagger in modes:
        if tagger and not available(tagger):
            result["not_available"].append(name)
            continue
        field_table, field_lang_table, lang_table, error_table, evidence_problems = evaluate(
            enquiries, labels, tagger=tagger)
        result["modes"][name] = {
            "f1_by_language": {r.language: _number(r.f1) for r in lang_table.itertuples()},
            "f1_by_field": {r.field: _number(r.f1) for r in field_table.itertuples()},
            "field_errors": int(len(error_table)),
            "evidence_problems": len(evidence_problems),
        }
    (folder / SCORED).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result


def _number(text: str):
    """F1 as written by metrics.fmt; "-" (nothing to score) becomes None."""
    return None if text == "-" else float(text)


def _available(version: str) -> bool:
    from .tagger import check_tagger

    return check_tagger(version)[0]


def _training_texts() -> list[str]:
    from .training.common import read_jsonl
    from .training.train_crf import SOURCES, SYNTHETIC

    return [e["text"].strip() for path in (*SOURCES, SYNTHETIC) if Path(path).exists() for e in read_jsonl(path)]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Freeze held-out set 2, then score it once.")
    ap.add_argument("step", choices=("freeze", "score"))
    ap.add_argument("--folder", type=Path, default=HELDOUT2)
    args = ap.parse_args(argv)
    if args.step == "freeze":
        for name, h in freeze(args.folder).items():
            print(f"{name}: {h}")
        print(f"frozen: {args.folder / FROZEN}")
        return 0
    result = score(args.folder)
    print(f"enquiries: {result['enquiries']}")
    for name, m in result["modes"].items():
        langs = ", ".join(f"{k} {v}" for k, v in m["f1_by_language"].items())
        print(f"{name}: F1 {langs}; field errors {m['field_errors']}")
    if result["not_available"]:
        print(f"not available (not scored): {', '.join(result['not_available'])}")
    print(f"saved in {args.folder / SCORED}; do not score this set again")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
