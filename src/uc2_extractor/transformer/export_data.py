"""Export the training data for the transformer tagger: public and synthetic enquiries only.

    python -m src.uc2_extractor.transformer.export_data

Writes data/uc2_inquiries/training/transformer/ (git-ignored):
    train.jsonl, dev.jsonl, test.jsonl   one example per line: id, source, language, words, tags
    manifest.json                        counts, label list, labels per language, SHA-256 of each file

This folder is the only input of the training script. It holds:
- MASSIVE 1.0 and Taskmaster-2 (CC BY 4.0, attribution in NOTICE), converted by convert_*.py
- the synthetic enquiries from training/synth (seed 20261106)
It never holds the gold set, held-out sets 1 and 2, the corrections, the occasion test set or any
customer text: every example is checked again against all of them (hashes only), and one that is
too close is dropped (as the converters do) and counted in the manifest. The splits are exactly those of the CRF taggers (train_crf.split_of):
public data train/dev, synthetic 80/10/10 by a hash of the id. The synthetic test part is for one
final check only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Iterable

from ..training.common import TRAINING_DIR, read_jsonl
from ..training.labels import IGNORE_TAG, LABELS, TAGS, spans_to_bio
from ..training.train_crf import MIN_LABEL_EXAMPLES, SOURCES, SYNTHETIC, split_of

OUT_DIR = TRAINING_DIR / "transformer"
ALLOWED_SOURCES = {"massive", "taskmaster2", "synthetic"}
SPLITS = ("train", "dev", "test")


def to_record(example: dict) -> dict:
    words, tags = spans_to_bio(example["text"], example["spans"], example.get("ignore"))
    return {"id": example["id"], "source": example["source"], "language": example["language"],
            "words": words, "tags": tags}


def labels_by_language(records: Iterable[dict], minimum: int = MIN_LABEL_EXAMPLES) -> dict[str, list[str]]:
    """Labels with at least `minimum` training spans in a language (same rule as the CRF taggers)."""
    counts: Counter = Counter()
    for r in records:
        for tag in r["tags"]:
            if tag.startswith("B-"):
                counts[(r["language"], tag[2:])] += 1
    langs = sorted({r["language"] for r in records})
    return {lang: [lab for lab in LABELS if counts[(lang, lab)] >= minimum] for lang in langs}


def build(examples: Iterable[dict], index) -> tuple[dict[str, list[dict]], Counter]:
    """Records per split, and why examples were dropped. Raises if a source may not be used for training."""
    out = {s: [] for s in SPLITS}
    dropped: Counter = Counter()
    for e in examples:
        if e["source"] not in ALLOWED_SOURCES:
            raise ValueError(f"source {e['source']!r} may not be used for training")
        reason = index.check(e["text"])
        if reason:
            dropped[f"too_close_to_test_text:{reason}"] += 1
            continue
        out[split_of(e)].append(to_record(e))
    return out, dropped


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(splits: dict[str, list[dict]], out_dir: Path = OUT_DIR, protected_counts: dict | None = None,
          dropped: Counter | None = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {}
    for name in SPLITS:
        path = out_dir / f"{name}.jsonl"
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            for r in splits[name]:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        files[name] = {"examples": len(splits[name]), "sha256": _sha(path),
                       "by_language": dict(sorted(Counter(r["language"] for r in splits[name]).items())),
                       "by_source": dict(sorted(Counter(r["source"] for r in splits[name]).items()))}
    manifest = {
        "what": "public (MASSIVE 1.0, Taskmaster-2, CC BY 4.0) and synthetic enquiries only; no test or customer text",
        "tags": list(TAGS), "ignore_tag": IGNORE_TAG,
        "labels_by_language": labels_by_language(splits["train"]),
        "files": files,
        "checked_against": protected_counts or {},
        "dropped": dict(dropped or {}),
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Export public + synthetic training data for the transformer tagger.")
    ap.add_argument("--out", type=Path, default=OUT_DIR)
    args = ap.parse_args(argv)
    from src.common_occasion.new_examples import protected_index

    index, counts = protected_index()
    examples = [e for path in (*SOURCES, SYNTHETIC) for e in read_jsonl(path)]
    splits, dropped = build(examples, index)
    manifest = write(splits, args.out, counts, dropped)
    for name, info in manifest["files"].items():
        print(f"{name}: {info['examples']} examples {info['by_language']}")
    print(f"checked against: {counts}; dropped: {dict(dropped)}")
    print(f"saved in {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
