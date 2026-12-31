"""Train a small final-layer LayoutLMv3 LoRA adapter on disjoint GST layouts."""

import json
import sys
from pathlib import Path
import random
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import torch
from PIL import Image
from safetensors.torch import save_file, load_file
from app.services.layout_adapter import Encoder, InvoiceAdapter
from app.services.layoutlm import spans
from app.services.extraction import normalise
from billsahi_ml.labels import LABELS, LABEL_ID
from billsahi_ml.evaluate import score, by_rules

DATA = ROOT / "ml/data/local-948-160"
RESULT = ROOT / "ml/results/layout-adapter.json"
OUT = ROOT / "models/gst-adapter"
BASE = ROOT / "models/layoutlmv3-base"
SEED = 948
EPOCHS = 18


def prepare(rows):
    cache = DATA / "features-v1"
    cache.mkdir(exist_ok=True)
    encoder = Encoder(BASE)
    for n, row in enumerate(rows, 1):
        file = cache / (row["id"] + ".safetensors")
        if not file.exists():
            with Image.open(DATA / row["image"]) as image:
                windows = list(encoder.features(image.convert("RGB"), row["words"], row["boxes"]))
            assert len(windows) == 1
            ids, hidden, residual = windows[0]
            assert ids == list(range(len(row["words"])))
            save_file(dict(hidden=hidden.half(), residual=residual.half()), file)
        row["features"] = file
        if n % 10 == 0:
            print("Encoded", n, flush=True)
    return encoder.output.LayerNorm.state_dict()


def batch(rows):
    data = [load_file(r["features"]) for r in rows]
    inputs = [torch.cat([item[key] for item in data]).float() for key in ("hidden", "residual")]
    targets = torch.tensor([LABEL_ID[t] for row in rows for t in row["tags"]])
    return (*inputs, targets)


@torch.no_grad()
def predict(adapter, row):
    hidden, residual, _ = batch([row])
    probs = adapter(hidden, residual).softmax(-1)
    best = {}
    for name, positions, confidence in spans(probs, dict(enumerate(LABELS))):
        value = normalise(name.lower(), " ".join(row["words"][i] for i in positions))
        if value and (name not in best or confidence > best[name][0]):
            best[name] = (confidence, value)
    return {name: value for name, (_, value) in best.items()}


def main():
    torch.set_num_threads(3)
    random.seed(SEED)
    torch.manual_seed(SEED)
    rows = [json.loads(s) for s in (DATA / "gst.jsonl").read_text(encoding="utf8").splitlines()]
    train, val, test = ([r for r in rows if r["split"] == key] for key in ("train", "val", "test"))
    assert list(map(len, (train, val, test))) == [120, 20, 20]
    assert len(set(r["id"] for r in rows)) == len(rows)
    assert sum(len(set(r["layout"] for r in group)) for group in (train, val, test)) == len(
        set(r["layout"] for r in rows)
    )
    OUT.mkdir(exist_ok=True)
    start = time.monotonic()
    print("Loading frozen backbone", flush=True)
    norm = prepare(rows)
    model = InvoiceAdapter(len(LABELS))
    model.norm.load_state_dict(norm)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.001, weight_decay=0.01)
    weights = torch.ones(len(LABELS))
    weights[0] = 0.2
    loss_fn = torch.nn.CrossEntropyLoss(weight=weights)
    history = []
    best = -1
    path = OUT / "adapter.safetensors"
    for epoch in range(1, EPOCHS + 1):
        random.shuffle(train)
        model.train()
        losses = []
        for i in range(0, len(train), 8):
            x, r, y = batch(train[i : i + 8])
            optimizer.zero_grad(set_to_none=True)
            loss = loss_fn(model(x, r), y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            optimizer.step()
            losses.append(loss.item())
        model.eval()
        result = score(val, lambda row: predict(model, row))
        item = dict(
            epoch=epoch, training_loss=round(sum(losses) / len(losses), 5), validation_macro_f1=result["mean_f1"]
        )
        history.append(item)
        print(item, flush=True)
        if result["mean_f1"] > best:
            best = result["mean_f1"]
            selected = epoch
            save_file(model.state_dict(), path)
    model.load_state_dict(load_file(path))
    model.eval()
    config = dict(
        base="microsoft/layoutlmv3-base",
        revision="cfbbbff0762e6aab37086fdd4739ad14fe7d5db4",
        rank=16,
        labels=LABELS,
    )
    (OUT / "adapter.json").write_text(json.dumps(config, indent=2), encoding="utf8")
    report = dict(
        source="synthetic GST, generator words and boxes",
        seed=SEED,
        train=120,
        validation=20,
        test=20,
        trainable_parameters=sum(p.numel() for p in model.parameters()),
        selected_epoch=selected,
        history=history,
        rules=score(test, by_rules),
        adapter=score(test, lambda row: predict(model, row)),
        elapsed_seconds=round(time.monotonic() - start, 1),
    )
    RESULT.write_text(json.dumps(report, indent=2), encoding="utf8")
    print("Selected", selected, "test macro-F1", report["adapter"]["mean_f1"], "rules", report["rules"]["mean_f1"])


if __name__ == "__main__":
    main()
