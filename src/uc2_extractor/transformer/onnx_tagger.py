"""Run the fine-tuned transformer tagger here, from its ONNX export, without PyTorch.

The model folder (default models/uc2_xlmr/, git-ignored) is what colab_train_xlmr.py writes:
    model.onnx       the token-classification model (inputs input_ids, attention_mask; output logits)
    tokenizer.json   the model's fast tokenizer
    labels.json      {"tags": [...], "labels_by_language": {...}, "max_pieces": 512}

It has the same interface as the CRF taggers (predict, labels_for, label_for), so the rest of the
pipeline is shared: rules first, the tagger only fills fields the rules left empty, spans below
MIN_CONFIDENCE or inside a negation are dropped (tagger.usable_spans).

The confidence of a word is the softmax probability of its tag on its first sub-word piece. It is a
model score, not a calibrated probability.
"""

from __future__ import annotations

import json
import threading
from functools import lru_cache
from pathlib import Path
from typing import Optional, Sequence

import numpy as np

from .align import first_piece_rows

MODEL_DIR = Path(__file__).resolve().parents[3] / "models" / "uc2_xlmr"
SPECIAL_PIECES = 2          # <s> and </s>


class OnnxTokenTagger:
    def __init__(self, model_dir: Path = MODEL_DIR, session=None, tokenizer=None, info: Optional[dict] = None):
        model_dir = Path(model_dir)
        if info is None:
            path = model_dir / "labels.json"
            if not path.exists():
                raise FileNotFoundError(f"transformer tagger not found in {model_dir}; it is trained on Colab "
                                        "(src/uc2_extractor/transformer/colab_train_xlmr.py)")
            info = json.loads(path.read_text(encoding="utf-8"))
        if tokenizer is None:
            from tokenizers import Tokenizer
            tokenizer = Tokenizer.from_file(str(model_dir / "tokenizer.json"))
        if session is None:
            import onnxruntime as ort
            session = ort.InferenceSession(str(model_dir / "model.onnx"), providers=["CPUExecutionProvider"])
        self.session, self.tokenizer = session, tokenizer
        self.tags = list(info["tags"])
        self.max_pieces = int(info.get("max_pieces", 512))
        self.labels_by_language = {lang: set(labels) for lang, labels in info["labels_by_language"].items()}
        self._lock = threading.Lock()

    # --- the tagger interface used by tagger.py ---------------------------------------------

    def labels_for(self, language: Optional[str]) -> set[str]:
        if language in self.labels_by_language:
            return self.labels_by_language[language]
        return set.intersection(*self.labels_by_language.values()) if self.labels_by_language else set()

    def label_for(self, label: str, text: str) -> tuple[Optional[str], float]:
        return None, 0.0                          # no span-to-label classifier; values come from the word lists

    def predict(self, words: Sequence[str], language: Optional[str]) -> tuple[list[str], list[float]]:
        tags: list[str] = []
        scores: list[float] = []
        for chunk in self._chunks(list(words)):
            t, s = self._predict_chunk(chunk)
            tags += t
            scores += s
        return tags, scores

    # --- internals ---------------------------------------------------------------------------

    def _pieces(self, words: list[str]) -> int:
        return len(self.tokenizer.encode(words, is_pretokenized=True, add_special_tokens=False).ids)

    def _chunks(self, words: list[str]) -> list[list[str]]:
        """Split a long enquiry into word groups that fit the model; a word is never split."""
        limit = self.max_pieces - SPECIAL_PIECES
        chunks, current, size = [], [], 0
        for w in words:
            n = max(1, self._pieces([w]))
            if current and size + n > limit:
                chunks.append(current)
                current, size = [], 0
            current.append(w)
            size += n
        if current:
            chunks.append(current)
        return chunks

    def _predict_chunk(self, words: list[str]) -> tuple[list[str], list[float]]:
        enc = self.tokenizer.encode(words, is_pretokenized=True)
        ids = np.array([enc.ids], dtype=np.int64)
        mask = np.ones_like(ids)
        with self._lock:
            logits = self.session.run(None, {"input_ids": ids, "attention_mask": mask})[0][0]
        logits = logits - logits.max(axis=-1, keepdims=True)
        probs = np.exp(logits)
        probs /= probs.sum(axis=-1, keepdims=True)
        tags, scores = [], []
        for row in first_piece_rows(enc.word_ids, len(words)):
            if row is None:
                tags.append("O")
                scores.append(1.0)
                continue
            best = int(probs[row].argmax())
            tags.append(self.tags[best])
            scores.append(float(probs[row][best]))
        # an I- tag after O or another label starts a new span; tagger.spans_from_tags handles that
        return tags, scores


@lru_cache(maxsize=1)
def default_xlmr_tagger() -> OnnxTokenTagger:
    return OnnxTokenTagger()
