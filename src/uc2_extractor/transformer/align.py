"""Pure helpers shared by the Colab training script and the local ONNX tagger.

Labels are given per word (the project tokenizer's tokens). A transformer splits words into
sub-word pieces; only the first piece of each word carries the word's label, the other pieces
and the special tokens get IGNORE_INDEX so the loss skips them. At prediction time the first
piece's scores are the word's scores.
"""

from __future__ import annotations

from typing import Optional, Sequence

IGNORE_INDEX = -100


def align_labels(word_ids: Sequence[Optional[int]], word_label_ids: Sequence[int]) -> list[int]:
    """One label per sub-word piece: the word's label on its first piece, IGNORE_INDEX elsewhere.

    A word label of IGNORE_INDEX (text the source could not label cleanly) stays ignored.
    """
    out, previous = [], None
    for wid in word_ids:
        if wid is None or wid == previous:
            out.append(IGNORE_INDEX)
        else:
            out.append(word_label_ids[wid])
        previous = wid
    return out


def first_piece_rows(word_ids: Sequence[Optional[int]], n_words: int) -> list[Optional[int]]:
    """For each word, the index of its first sub-word piece (None if the word got no piece)."""
    rows: list[Optional[int]] = [None] * n_words
    for i, wid in enumerate(word_ids):
        if wid is not None and wid < n_words and rows[wid] is None:
            rows[wid] = i
    return rows


def word_spans(tags: Sequence[str]) -> set[tuple[int, int, str]]:
    """(first word, last word, label) for each B/I run, by the same rule as labels.bio_to_spans."""
    spans, current = [], None
    for i, tag in enumerate(tags):
        prefix, _, label = tag.partition("-")
        if prefix == "B" or (prefix == "I" and (current is None or current[2] != label)):
            current = [i, i, label]
            spans.append(current)
        elif prefix == "I":
            current[1] = i
        else:
            current = None
    return {tuple(s) for s in spans}


def span_scores(gold: Sequence[Sequence[str]], predicted: Sequence[Sequence[str]],
                ignored: Optional[Sequence[Sequence[bool]]] = None) -> dict[str, dict]:
    """Exact-span precision, recall and F1 per label and for ALL.

    A predicted span that touches an ignored word is not counted (as in train_crf.score).
    """
    counts: dict[str, list[int]] = {}
    for k, (g, p) in enumerate(zip(gold, predicted)):
        gs, ps = word_spans(g), word_spans(p)
        skip = ignored[k] if ignored is not None else [False] * len(p)
        ps = {s for s in ps if not any(skip[s[0]:s[1] + 1])}
        for label in {s[2] for s in gs | ps}:
            c = counts.setdefault(label, [0, 0, 0])
            gl, pl = {s for s in gs if s[2] == label}, {s for s in ps if s[2] == label}
            c[0] += len(gl & pl)
            c[1] += len(pl - gl)
            c[2] += len(gl - pl)
    total = [sum(c[i] for c in counts.values()) for i in range(3)]
    out = {label: _prf(*c) for label, c in sorted(counts.items())}
    out["ALL"] = _prf(*total)
    return out


def _prf(tp: int, fp: int, fn: int) -> dict:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    f = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f, 4), "tp": tp, "fp": fp, "fn": fn}
