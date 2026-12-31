"""Compare extracted values with the correct ones, using the same code as the web app."""
import json
from collections import defaultdict
from pathlib import Path

from PIL import Image

from app.services.extraction import extract_with_rules, normalise
from app.services.layoutlm import predict_words, spans
from app.services.ocr import Line

from .labels import FIELDS, IGNORE, KNOWN

SETS = {
    "sroie": "SROIE test (real scans)",
    "midd": "MIDD, unseen layout (real text, no scans)",
    "gst": "Generated GST bills, unseen layout",
    "fatura": "FATURA, unseen templates (generated)",
    "cord": "CORD test (real photos)",
}


def truth(example: dict) -> dict[str, str]:
    values = defaultdict(list)
    for word, tag in zip(example["words"], example["tags"]):
        if tag not in ("O", IGNORE) and (tag[0] == "B" and tag[2:] in values) is False:
            values[tag[2:]].append(word)
    return {name: value for name, words in values.items() if (value := normalise(name.lower(), " ".join(words)))}


def by_rules(example: dict) -> dict[str, str]:
    lines, last = [], None
    for word, box in zip(example["words"], example["boxes"]):
        if box == last:
            lines[-1].text += f" {word}"
        else:
            lines.append(Line(word, 1.0, tuple(box)))
        last = box
    return {name.upper(): found.value for name, found in extract_with_rules(lines).fields.items()}


def by_model(example: dict, folder: Path, torch, processor, model) -> dict[str, str]:
    image = Image.open(folder / example["image"]).convert("RGB")
    id2label = {int(k): v for k, v in model.config.id2label.items()}
    best: dict[str, tuple[float, str]] = {}
    for name, positions, confidence in spans(predict_words(torch, processor, model, image, example["words"], example["boxes"]), id2label):
        value = normalise(name.lower(), " ".join(example["words"][i] for i in positions))
        if value and (name not in best or confidence > best[name][0]):
            best[name] = (confidence, value)
    return {name: value for name, (_, value) in best.items()}


def _same(name: str, a: str, b: str) -> bool:
    return a == b if not name.endswith("_NAME") else " ".join(a.lower().split()) == " ".join(b.lower().split())


def score(examples: list[dict], predict) -> dict:
    """Precision, recall and F1 for each field, and the share of bills with every labelled field correct."""
    counts = defaultdict(lambda: [0, 0, 0])  # correct, predicted, expected
    perfect = 0
    for example in examples:
        known, expected, got = KNOWN[example["source"]], truth(example), predict(example)
        for name in known:
            right = name in expected and name in got and _same(name, got[name], expected[name])
            counts[name][0] += right
            counts[name][1] += name in got
            counts[name][2] += name in expected
        perfect += all(name in got and _same(name, got[name], value) for name, value in expected.items())
    fields = {}
    for name in FIELDS:
        correct, predicted, expected_count = counts[name]
        if expected_count:
            precision = correct / predicted if predicted else 0.0
            recall = correct / expected_count
            fields[name] = dict(precision=round(precision, 4), recall=round(recall, 4),
                                f1=round(2 * precision * recall / (precision + recall), 4) if correct else 0.0, bills=expected_count)
    mean = sum(f["f1"] for f in fields.values()) / len(fields) if fields else 0.0
    return dict(bills=len(examples), mean_f1=round(mean, 4), all_fields_correct=round(perfect / len(examples), 4) if examples else 0.0, fields=fields)


def markdown(results: dict[str, dict[str, dict]]) -> str:
    """results[method][dataset] -> a table for the README."""
    datasets = [d for d in SETS if any(d in r for r in results.values())]
    lines = ["| Method | " + " | ".join(SETS[d] for d in datasets) + " |", "| --- |" + " ---: |" * len(datasets)]
    for method, result in results.items():
        cells = [f"{result[d]['mean_f1']:.1%}" if d in result else "Not measured" for d in datasets]
        lines.append(f"| {method} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def save_results(results: dict, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(results, indent=2), encoding="utf-8")
