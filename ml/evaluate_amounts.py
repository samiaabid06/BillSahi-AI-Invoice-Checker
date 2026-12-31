"""Evaluate the exact vendor-amount detector on chronological held-out events."""

import argparse
import csv
import json
import random
import sys
from pathlib import Path
from sklearn.metrics import (
    precision_recall_curve,
    auc,
    confusion_matrix,
    precision_recall_fscore_support,
    average_precision_score,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.services.risk import anomaly


def simulated():
    rng = random.Random(731)
    for n in range(4):
        base = 50000 * (n + 1)
        for i in range(100):
            planted = i >= 60 and i % 5 == 0
            factor = rng.uniform(1.18, 2.1) if planted else rng.lognormvariate(0, 0.15)
            yield dict(
                vendor=str(n),
                sequence=i,
                paise=round(base * factor),
                label=int(planted),
                split="train" if i < 60 else "test",
            )


def evaluate(rows):
    history = {}
    tests = set()
    last = {}
    labels = []
    scores = []
    skipped = 0
    for row in rows:
        vendor = row["vendor"]
        seq = int(row["sequence"])
        if seq <= last.get(vendor, -1):
            raise ValueError("Provide strictly increasing event sequence per vendor.")
        last[vendor] = seq
        amounts = history.setdefault(vendor, [])
        amount = int(row["paise"])
        label = int(row["label"])
        if row["split"] == "train":
            if vendor in tests or label != 0:
                raise ValueError("Only prior approved normal amounts can train the detector.")
            amounts.append(amount)
        elif row["split"] == "test" and label in (0, 1):
            tests.add(vendor)
            value = anomaly(amounts, amount)
            if value is None:
                skipped += 1
                continue
            labels.append(label)
            scores.append(value)
        else:
            raise ValueError("Invalid split or label.")
    if len(set(labels)) != 2:
        raise ValueError("Both classes required after excluding insufficient histories.")
    predictions = [int(s >= 0.65) for s in scores]
    p, r, f, _ = precision_recall_fscore_support(labels, predictions, average="binary", zero_division=0)
    precision, recall, _ = precision_recall_curve(labels, scores)
    return dict(
        train=sum(map(len, history.values())),
        test=len(scores),
        skipped=skipped,
        threshold=0.65,
        precision=float(p),
        recall=float(r),
        f1=float(f),
        pr_auc=float(auc(recall, precision)),
        average_precision=float(average_precision_score(labels, scores)),
        confusion=confusion_matrix(labels, predictions, labels=[0, 1]).tolist(),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--real-csv", type=Path)
    args = parser.parse_args()
    if args.real_csv:
        with args.real_csv.open(encoding="utf-8-sig", newline="") as f:
            report = dict(source="real-user-labeled", **evaluate(csv.DictReader(f)))
    else:
        report = dict(source="synthetic", seed=731, **evaluate(simulated()))
        (ROOT / "ml/results").mkdir(exist_ok=True)
        (ROOT / "ml/results/synthetic-amounts.json").write_text(json.dumps(report, indent=2), encoding="utf8")
    print(json.dumps(report, indent=2))
