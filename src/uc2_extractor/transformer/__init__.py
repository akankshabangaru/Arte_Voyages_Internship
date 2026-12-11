"""Phase 3 of the Inquiry Extractor: a fine-tuned multilingual transformer tagger (XLM-RoBERTa base).

Training runs on Colab once Kenexoft approves it, and only on public and synthetic data
(export_data.py). The trained model comes back as an ONNX file and runs here with
onnxruntime and tokenizers, without PyTorch (onnx_tagger.py). Until then the mode is off
and the API falls back to rules only.
"""
