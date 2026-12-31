# BillSahi GST field adapter

**Author** [Samia Abid](https://github.com/samiaabid06) · **Task** invoice token classification · **Language** English

## Origin and terms

This checkpoint adapts [Microsoft LayoutLMv3 Base](https://huggingface.co/microsoft/layoutlmv3-base/tree/cfbbbff0762e6aab37086fdd4739ad14fe7d5db4) by Huang et al. ([paper](https://arxiv.org/abs/2204.08387)). The adapter is distributed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/), the license of the base weights. For non-commercial research and portfolio demonstrations only. The original weights are downloaded separately.

## What was trained

The pretrained encoder runs in evaluation mode. A rank-16 low-rank update adjusts the final feed-forward output projection before the residual layer normalization. The layer normalization starts from the pretrained weights. A two-layer classifier predicts 23 BIO labels for 11 core fields. Together these components have **265,751 trainable parameters**. The base weights remain frozen. See [model implementation](../../backend/app/services/layout_adapter.py) and [training loop](../../ml/fit_adapter.py).

- Seed 948, 160 fictional GST invoices, 120 train / 20 validation / 20 test.
- Layouts 0–5 for training, 6 for selection and 7 for evaluation. Text and word positions come from the renderer during training. In the scan experiment RapidOCR supplies both.
- CPU, PyTorch 2.8.0, Transformers 4.57.6. Frozen activations cached in float16, training in float32. Batch size 8, AdamW learning rate 0.001, weight decay 0.01, gradient clipping 1.0, dropout 0.12, background label weight 0.2.
- The first maximum validation macro F1 selected epoch 6 of 18. The file contains only the low-rank factors, normalization and classifier weights. SHA-256 of the published adapter is `1fac4186b4e73d4fa4fae2e7a38fe2206cd86a0ef164166946a8670597c7f984`.

## Intended use and limits

See the [training history](../../ml/results/layout-adapter.json) and [OCR comparison](../../ml/results/layout-ocr.json). Each comparison evaluates the same 20 synthetic documents. A single held-out template cannot establish generalization to new suppliers. OCR mistakes, long documents and unusual layouts can affect results. The input images are synthetic scans and the confidence scores are uncalibrated. No private invoices were used.

The optional hybrid mode preserves rule values. A missing field can receive a model suggestion at a minimum confidence of 0.80, capped by the source OCR confidence. An explicit review flag prevents automatic approval of that suggestion. The model does not extract line items, authorize payments or establish fraud.

[Installation and reproduction](../../docs/training.md)
