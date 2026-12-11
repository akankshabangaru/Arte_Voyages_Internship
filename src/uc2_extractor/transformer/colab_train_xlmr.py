"""Fine-tune XLM-RoBERTa base as a token tagger for the inquiry extractor (Colab GPU or local CPU).

Only the folder written by export_data.py (public MASSIVE / Taskmaster-2 data and synthetic
enquiries) is used, nothing else.

On the project laptop (CPU, about 25 minutes per epoch), with a separate environment:
    python -m venv .venv-train
    .venv-train/Scripts/pip install torch --index-url https://download.pytorch.org/whl/cpu
    .venv-train/Scripts/pip install transformers accelerate onnx onnxruntime
    .venv-train/Scripts/python src/uc2_extractor/transformer/colab_train_xlmr.py
        --data data/uc2_inquiries/training/transformer --out models/uc2_xlmr --epochs 3 --max-length 128

Colab steps (GPU, faster):
    1. Runtime -> Change runtime type -> GPU.
    2. Upload this file, align.py and the folder data/uc2_inquiries/training/transformer/.
    3. !pip install transformers accelerate onnx onnxruntime
    4. !python colab_train_xlmr.py --data transformer --out uc2_xlmr
    5. Download the folder uc2_xlmr/ and put it in models/uc2_xlmr/ (git-ignored).

What the script does:
- reads train/dev/test.jsonl (words + BIO tags per word) and manifest.json
- gives the label of each word to its first sub-word piece only (align.align_labels); words tagged
  IGN and the other pieces are skipped by the loss
- trains for --epochs epochs and keeps the epoch with the best exact-span F1 on dev
- scores the synthetic test split ONCE and writes results.json; it refuses to run again into a
  folder that already has a test score
- exports model.onnx (inputs input_ids, attention_mask; output logits), tokenizer.json and
  labels.json, then checks that ONNX and PyTorch give the same tags on some dev examples

The test split is synthetic text from the same generator as the training data, so its score is
optimistic. The real check is the gold and held-out sets, run locally through the API.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

try:
    from align import IGNORE_INDEX, align_labels, first_piece_rows, span_scores   # on Colab, next to this file
except ImportError:  # inside the project
    from .align import IGNORE_INDEX, align_labels, first_piece_rows, span_scores

IGNORE_TAG = "IGN"
MAX_PIECES = 512


def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def word_label_ids(tags: list[str], tag_index: dict[str, int]) -> list[int]:
    return [IGNORE_INDEX if t == IGNORE_TAG else tag_index[t] for t in tags]


def encode(record: dict, tokenizer, tag_index: dict[str, int], max_length: int) -> dict:
    enc = tokenizer(record["words"], is_split_into_words=True, truncation=True, max_length=max_length)
    labels = align_labels(enc.word_ids(), word_label_ids(record["tags"], tag_index))
    return {"input_ids": enc["input_ids"], "attention_mask": enc["attention_mask"], "labels": labels}


def word_tags(logits_rows, word_ids, n_words: int, tags: list[str]) -> list[str]:
    """Tag of each word from the scores of its first piece; a word cut off by truncation gets O."""
    out = []
    for row in first_piece_rows(word_ids, n_words):
        out.append("O" if row is None else tags[int(logits_rows[row].argmax())])
    return out


def gold_for_scoring(record: dict) -> tuple[list[str], list[bool]]:
    ignored = [t == IGNORE_TAG for t in record["tags"]]
    return ["O" if t == IGNORE_TAG else t for t in record["tags"]], ignored


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data", type=Path, required=True, help="folder written by export_data.py")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--model", default="xlm-roberta-base")
    ap.add_argument("--epochs", type=int, default=5)
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--max-length", type=int, default=256)
    ap.add_argument("--seed", type=int, default=20261106)
    ap.add_argument("--checkpoints", type=Path, default=None, help="folder for epoch checkpoints (default OUT/checkpoints)")
    args = ap.parse_args(argv)

    if (args.out / "results.json").exists():
        raise SystemExit(f"{args.out}/results.json exists: the test split was already scored; use a new --out")

    import numpy as np
    import torch
    from transformers import (AutoModelForTokenClassification, AutoTokenizer, DataCollatorForTokenClassification,
                              Trainer, TrainingArguments, set_seed)

    set_seed(args.seed)
    random.seed(args.seed)
    manifest = json.loads((args.data / "manifest.json").read_text(encoding="utf-8"))
    tags = list(manifest["tags"])
    tag_index = {t: i for i, t in enumerate(tags)}
    splits = {name: read_jsonl(args.data / f"{name}.jsonl") for name in ("train", "dev", "test")}
    print({name: len(rows) for name, rows in splits.items()})

    tokenizer = AutoTokenizer.from_pretrained(args.model)
    model = AutoModelForTokenClassification.from_pretrained(
        args.model, num_labels=len(tags), id2label=dict(enumerate(tags)), label2id=tag_index)
    data = {name: [encode(r, tokenizer, tag_index, args.max_length) for r in rows] for name, rows in splits.items()}

    def predict_tags(rows: list[dict]) -> list[list[str]]:
        model.eval()
        out = []
        with torch.no_grad():
            for r in rows:
                enc = tokenizer(r["words"], is_split_into_words=True, truncation=True,
                                max_length=MAX_PIECES, return_tensors="pt").to(model.device)
                logits = model(**enc).logits[0].cpu().numpy()
                out.append(word_tags(logits, enc.word_ids(), len(r["words"]), tags))
        return out

    def scores(rows: list[dict]) -> dict:
        gold, ignored = zip(*(gold_for_scoring(r) for r in rows))
        return span_scores(gold, predict_tags(rows), ignored)

    class DevSpanF1(Trainer):
        def evaluate(self, *a, **k):
            metrics = {"eval_span_f1": scores(splits["dev"])["ALL"]["f1"], "epoch": self.state.epoch}
            self.log(metrics)
            self.control = self.callback_handler.on_evaluate(self.args, self.state, self.control, metrics)
            return metrics

    import inspect

    # transformers 4 calls the warm-up share warmup_ratio; transformers 5 takes it as a float warmup_steps
    params = inspect.signature(TrainingArguments.__init__).parameters
    warmup = {"warmup_ratio": 0.1} if "warmup_ratio" in params else {"warmup_steps": 0.1}
    # batches of similar length waste far less work on padding (it matters a lot on a CPU)
    grouping = ({"train_sampling_strategy": "group_by_length"} if "train_sampling_strategy" in params
                else {"group_by_length": True})
    training_args = TrainingArguments(
        output_dir=str(args.checkpoints or args.out / "checkpoints"), num_train_epochs=args.epochs,
        learning_rate=args.lr, per_device_train_batch_size=args.batch, weight_decay=0.01, **warmup, **grouping,
        eval_strategy="epoch", save_strategy="epoch", save_total_limit=2, save_only_model=True,
        load_best_model_at_end=True, metric_for_best_model="span_f1", greater_is_better=True,
        fp16=torch.cuda.is_available(), seed=args.seed, report_to=[], logging_steps=100)
    trainer = DevSpanF1(model=model, args=training_args, train_dataset=data["train"], eval_dataset=data["dev"],
                        data_collator=DataCollatorForTokenClassification(tokenizer))
    trainer.train()
    model = trainer.model.cpu().eval()
    args.out.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(str(args.out / "pytorch"))    # kept so the export can be redone without training
    dev = scores(splits["dev"])
    print("dev span F1 (best epoch)", dev["ALL"]["f1"])

    # ---- export --------------------------------------------------------------------------
    tokenizer.save_pretrained(str(args.out))            # writes tokenizer.json (fast tokenizer)
    export_onnx(model, tokenizer, args.out / "model.onnx")
    info = {"tags": tags, "labels_by_language": manifest["labels_by_language"], "max_pieces": MAX_PIECES,
            "base_model": args.model}
    (args.out / "labels.json").write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")

    import onnxruntime as ort
    session = ort.InferenceSession(str(args.out / "model.onnx"), providers=["CPUExecutionProvider"])
    same = 0
    check = splits["dev"][:50]
    for r in check:
        enc = tokenizer(r["words"], is_split_into_words=True, truncation=True, max_length=MAX_PIECES, return_tensors="np")
        onnx_logits = session.run(None, {"input_ids": enc["input_ids"].astype(np.int64),
                                         "attention_mask": enc["attention_mask"].astype(np.int64)})[0][0]
        with torch.no_grad():
            torch_logits = model(input_ids=torch.tensor(enc["input_ids"]),
                                 attention_mask=torch.tensor(enc["attention_mask"])).logits[0].numpy()
        n = len(r["words"])
        same += word_tags(onnx_logits, enc.word_ids(), n, tags) == word_tags(torch_logits, enc.word_ids(), n, tags)
    print(f"ONNX and PyTorch give the same tags on {same}/{len(check)} dev examples")

    # ---- the synthetic test split, once, only after the export worked -------------------
    test = scores(splits["test"])
    results = {"model": args.model, "epochs": args.epochs, "lr": args.lr, "batch": args.batch,
               "max_length": args.max_length, "seed": args.seed,
               "best_checkpoint": trainer.state.best_model_checkpoint,
               "dev_by_epoch": [x for x in trainer.state.log_history if "eval_span_f1" in x],
               "onnx_same_tags": f"{same}/{len(check)}",
               "dev": dev, "test_synthetic_scored_once": test,
               "note": "test is synthetic text from the training generator: optimistic"}
    (args.out / "results.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print("test span F1 (synthetic, scored once)", test["ALL"]["f1"])
    print(f"saved in {args.out}: model.onnx, tokenizer.json, labels.json, results.json")
    return 0


def export_onnx(model, tokenizer, path: Path) -> None:
    """ONNX with a free batch size and length. The older TorchScript exporter is used where the
    installed PyTorch still has it (its output is one plain file)."""
    import inspect

    import torch

    sample = tokenizer(["warm", "up"], is_split_into_words=True, return_tensors="pt")
    options = dict(input_names=["input_ids", "attention_mask"], output_names=["logits"],
                   dynamic_axes={"input_ids": {0: "batch", 1: "pieces"}, "attention_mask": {0: "batch", 1: "pieces"},
                                 "logits": {0: "batch", 1: "pieces"}},
                   opset_version=17)
    if "dynamo" in inspect.signature(torch.onnx.export).parameters:
        options["dynamo"] = False
    torch.onnx.export(model, (sample["input_ids"], sample["attention_mask"]), str(path), **options)


if __name__ == "__main__":
    raise SystemExit(main())
