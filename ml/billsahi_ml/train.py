"""Fine-tune LayoutLMv3. A plain PyTorch loop that can continue after Colab disconnects."""
import json
import math
import random
import time
from pathlib import Path

import torch
from PIL import Image
from torch.utils.data import DataLoader, Dataset

from .evaluate import by_model, score
from .labels import IGNORE, KNOWN, LABELS, allowed_labels

BASE_MODEL = "microsoft/layoutlmv3-base"


def load_model(source: str | Path = BASE_MODEL):
    from transformers import AutoModelForTokenClassification, AutoProcessor

    processor = AutoProcessor.from_pretrained(source, apply_ocr=False)
    model = AutoModelForTokenClassification.from_pretrained(
        source, num_labels=len(LABELS), id2label=dict(enumerate(LABELS)), label2id={x: i for i, x in enumerate(LABELS)})
    return processor, model


class Windows(Dataset):
    """Each long page is cut into overlapping windows of 512 tokens."""

    def __init__(self, examples: list[dict], folder: Path, processor):
        self.folder, self.image_processor, self.items = Path(folder), processor.image_processor, []
        for example in examples:
            encoded = processor.tokenizer(example["words"], boxes=example["boxes"], truncation=True, max_length=512, stride=128,
                                          return_overflowing_tokens=True, padding="max_length", return_attention_mask=True)
            for w in range(len(encoded["input_ids"])):
                allowed = torch.zeros(512, len(LABELS), dtype=torch.bool)
                last = None
                for position, word in enumerate(encoded.word_ids(w)):
                    if word is not None and word != last and example["tags"][word] != IGNORE:
                        allowed[position, allowed_labels(example["source"], example["tags"][word])] = True
                    last = word
                self.items.append((example["image"], torch.tensor(encoded["input_ids"][w]), torch.tensor(encoded["bbox"][w]),
                                   torch.tensor(encoded["attention_mask"][w]), allowed))

    def __len__(self):
        return len(self.items)

    def __getitem__(self, index):
        image, input_ids, bbox, attention_mask, allowed = self.items[index]
        with Image.open(self.folder / image) as page:
            pixels = self.image_processor(page.convert("RGB"), return_tensors="pt")["pixel_values"][0]
        return dict(input_ids=input_ids, bbox=bbox, attention_mask=attention_mask, pixel_values=pixels, allowed=allowed)


def partial_loss(logits, allowed):
    """Cross-entropy that accepts any label that may be correct. Words with no allowed label are skipped."""
    use = allowed.any(-1)
    chances = logits[use].float().log_softmax(-1).masked_fill(~allowed[use], -math.inf)
    return -chances.logsumexp(-1).mean()


def fine_tune(train: list[dict], val: list[dict], folder: Path, output: Path, start_from: str | Path = BASE_MODEL,
              epochs: int = 6, lr: float = 3e-5, batch_size: int = 4, val_limit: int = 200, seed: int = 42, workers: int = 2) -> dict:
    """Train, keep the version with the best validation F1 in output/best, and return the training history."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    finished = output / "history.json"
    if finished.exists():
        print(output.name, "was already trained. Delete its folder to train again.")
        return json.loads(finished.read_text())

    random.seed(seed)
    torch.manual_seed(seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor, model = load_model(start_from)
    model.to(device)
    data = Windows(train, folder, processor)
    loader = DataLoader(data, batch_size=batch_size, shuffle=True, num_workers=workers, pin_memory=device == "cuda")
    steps = len(loader) * epochs
    warmup = max(1, steps // 10)
    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    schedule = torch.optim.lr_scheduler.LambdaLR(optimizer, lambda s: min((s + 1) / warmup, max(0.0, (steps - s) / max(1, steps - warmup))))
    scaler = torch.amp.GradScaler(device, enabled=device == "cuda")

    # Validation bills are taken equally from each dataset, so that a large one does not decide alone.
    by_source: dict[str, list] = {}
    for example in random.Random(seed).sample(val, len(val)):
        by_source.setdefault(example["source"], []).append(example)
    share = max(1, val_limit // max(1, len(by_source)))
    groups = {source: rows[:share] for source, rows in by_source.items()}

    checkpoint = output / "last.pt"
    history, best, first_epoch = [], -1.0, 0
    if checkpoint.exists():
        state = torch.load(checkpoint, map_location=device, weights_only=True)
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        schedule.load_state_dict(state["schedule"])
        scaler.load_state_dict(state["scaler"])
        history, best, first_epoch = json.loads(state["history"]), state["best"], state["epoch"] + 1
        print("Continuing from epoch", first_epoch + 1)

    print(f"{output.name}: {len(train)} bills, {len(data)} windows, {epochs} epochs on {device}")
    for epoch in range(first_epoch, epochs):
        model.train()
        started, total = time.time(), 0.0
        for step, batch in enumerate(loader, 1):
            batch = {k: v.to(device, non_blocking=True) for k, v in batch.items()}
            allowed = batch.pop("allowed")
            with torch.autocast(device, dtype=torch.float16 if device == "cuda" else torch.bfloat16, enabled=device == "cuda"):
                logits = model(**batch).logits
            loss = partial_loss(logits[:, :allowed.shape[1]], allowed)
            optimizer.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(optimizer)
            scaler.update()
            schedule.step()
            total += loss.item()
            if step % 100 == 0:
                print(f"  epoch {epoch + 1}, step {step}/{len(loader)}, loss {total / step:.4f}")
        model.eval()
        f1 = {source: score(rows, lambda e: by_model(e, Path(folder), torch, processor, model))["mean_f1"] for source, rows in groups.items()}
        mean = sum(f1.values()) / len(f1) if f1 else 0.0
        history.append(dict(epoch=epoch + 1, loss=round(total / len(loader), 4), val_f1=round(mean, 4), val_by_dataset=f1, minutes=round((time.time() - started) / 60, 1)))
        print(f"Epoch {epoch + 1}: loss {history[-1]['loss']}, validation F1 {mean:.4f} {f1}, {history[-1]['minutes']} min")
        if mean > best:
            best = mean
            model.save_pretrained(output / "best")
            processor.save_pretrained(output / "best")
        temporary = output / "last.tmp"
        torch.save(dict(model=model.state_dict(), optimizer=optimizer.state_dict(), schedule=schedule.state_dict(), scaler=scaler.state_dict(),
                        epoch=epoch, best=best, history=json.dumps(history)), temporary)
        temporary.replace(checkpoint)
    finished.write_text(json.dumps(history, indent=2))
    checkpoint.unlink(missing_ok=True)
    return history


def measure(examples_by_dataset: dict[str, list[dict]], folder: Path, model_folder: Path) -> dict:
    processor, model = load_model(model_folder)
    model.eval().to("cuda" if torch.cuda.is_available() else "cpu")
    return {name: score(rows, lambda e: by_model(e, Path(folder), torch, processor, model)) for name, rows in examples_by_dataset.items() if rows}


assert all(set(names) <= {x[2:] for x in LABELS[1:]} for names in KNOWN.values())
