"""Compare rules only, rules + CRF tagger v2 and rules + transformer tagger on the gold set and held-out set 1.

    python -m src.uc2_extractor.transformer.compare

Both sets were seen before (the rules were tuned on gold; held-out set 1 was scored and looked at), so
every number here is OPTIMISTIC. Nothing is tuned on these results. The first real number for the
transformer is held-out set 2, scored once (src/uc2_extractor/heldout2.py).

Writes models/uc2_xlmr/comparison.json (git-ignored).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from ..evaluate import LANGS, evaluate, load_gold
from .onnx_tagger import MODEL_DIR

SETS = {"gold": Path("data/uc2_inquiries/gold"), "heldout": Path("data/uc2_inquiries/heldout")}
MODES = {"rules only": False, "rules + CRF tagger v2": "v2", "rules + transformer": "xlmr"}


def _number(text: str):
    return None if text == "-" else float(text)


def score(folder: Path, tagger) -> dict:
    enquiries, labels = load_gold(folder)
    field_table, _, lang_table, error_table, evidence_problems = evaluate(enquiries, labels, tagger=tagger)
    return {"f1_by_language": {r.language: _number(r.f1) for r in lang_table.itertuples()},
            "f1_by_field": {r.field: _number(r.f1) for r in field_table.itertuples()},
            "field_errors": int(len(error_table)), "evidence_problems": len(evidence_problems)}


def compare(sets: dict = SETS, modes: dict = MODES) -> dict:
    out = {"note": "gold and held-out set 1 were both seen before: optimistic", "sets": {}}
    for name, folder in sets.items():
        out["sets"][name] = {mode: score(folder, tagger) for mode, tagger in modes.items()}
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=MODEL_DIR / "comparison.json")
    args = ap.parse_args(argv)
    result = compare()
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    for name, modes in result["sets"].items():
        print(f"{name} (optimistic)")
        for mode, r in modes.items():
            langs = " / ".join(f"{lang} {r['f1_by_language'][lang]:.2f}" for lang in LANGS)
            print(f"  {mode:<24} F1 {langs}; field errors {r['field_errors']}")
    print(f"saved in {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
