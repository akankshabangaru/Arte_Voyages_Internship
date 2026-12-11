"""Phase 3 of the Inquiry Extractor: a fine-tuned multilingual transformer tagger (XLM-RoBERTa base).

Training uses only public and synthetic data (export_data.py). The trained model is saved
as an ONNX file and runs here with onnxruntime and tokenizers, without PyTorch
(onnx_tagger.py). When the model files are missing, the API falls back to rules only.
"""
