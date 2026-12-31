"""Parameter-efficient LayoutLMv3 token classification on a frozen base.

The rank-16 update acts on the final FFN output projection, immediately
before residual layer normalization. Only first subtokens need classification.
"""

from pathlib import Path

import torch
from torch import nn
from transformers import LayoutLMv3Model, LayoutLMv3Processor


class InvoiceAdapter(nn.Module):
    def __init__(self, num_labels: int, rank: int = 16):
        super().__init__()
        self.down = nn.Linear(3072, rank, bias=False)
        self.up = nn.Linear(rank, 768, bias=False)
        nn.init.zeros_(self.up.weight)
        self.norm = nn.LayerNorm(768, eps=1e-5)
        self.classifier = nn.Sequential(
            nn.Dropout(0.12), nn.Linear(768, 256), nn.GELU(), nn.Dropout(0.12), nn.Linear(256, num_labels)
        )

    def forward(self, hidden, residual):
        # Equivalent to W' = W + up @ down (alpha = rank).
        return self.classifier(self.norm(residual + self.up(self.down(hidden))))


class Encoder:
    def __init__(self, base: Path):
        self.processor = LayoutLMv3Processor.from_pretrained(str(base), apply_ocr=False, local_files_only=True)
        self.model = LayoutLMv3Model.from_pretrained(str(base), local_files_only=True, use_safetensors=True)
        self.model.requires_grad_(False).eval()
        self.output = self.model.encoder.layer[-1].output

    @torch.no_grad()
    def features(self, image, words, boxes):
        """Yield first-subtoken features per overlapping window without padding."""
        tokens = self.processor.tokenizer(
            words,
            boxes=[list(b) for b in boxes],
            max_length=512,
            truncation=True,
            stride=128,
            return_overflowing_tokens=True,
        )
        pixels = self.processor.image_processor(image, return_tensors="pt").pixel_values
        for w, ids in enumerate(tokens["input_ids"]):
            indices = tokens.word_ids(w)
            starts = [i for i, x in enumerate(indices) if x is not None and (i == 0 or indices[i - 1] != x)]
            owners = [indices[i] for i in starts]
            cache = {}

            def capture(_module, inputs):
                hidden, skip = inputs
                cache["hidden"] = hidden[0, starts, :]
                cache["skip"] = skip[0, starts, :]

            hook = self.output.register_forward_pre_hook(capture)
            try:
                self.model(
                    input_ids=torch.tensor([ids]),
                    bbox=torch.tensor([tokens["bbox"][w]]),
                    attention_mask=torch.ones(1, len(ids), dtype=torch.long),
                    pixel_values=pixels,
                )
            finally:
                hook.remove()
            hidden = cache["hidden"]
            yield owners, hidden, self.output.dense(hidden) + cache["skip"]

    @torch.no_grad()
    def predict(self, adapter, image, words, boxes):
        sums = torch.zeros(len(words), adapter.classifier[-1].out_features)
        counts = torch.zeros(len(words), 1)
        for owners, hidden, residual in self.features(image, words, boxes):
            sums[owners] += adapter(hidden, residual).softmax(-1)
            counts[owners] += 1
        return sums / counts.clamp(min=1)
