"""Prepare grouped synthetic splits. Training is explicitly opt-in."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from billsahi_ml.prepare import prepare_gst


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=80)
    parser.add_argument("--seed", type=int, default=421)
    parser.add_argument("--train", action="store_true")
    args = parser.parse_args()
    if args.count < 8:
        parser.error("Need at least one sample per layout")
    folder = ROOT / "ml" / "data" / f"local-{args.seed}-{args.count}"
    rows = prepare_gst(folder, count=args.count, seed=args.seed)
    splits = {k: [x for x in rows if x["split"] == k] for k in ("train", "val", "test")}
    for key, group in splits.items():
        other = [x for x in rows if x["split"] != key]
        for attr in ("layout", "id", "image"):
            if {r[attr] for r in group} & {r[attr] for r in other}:
                raise ValueError("Split overlap in " + attr)
        print(key, len(group), sorted(set(x["layout"] for x in group)))
    if args.train:
        from billsahi_ml.train import fine_tune, measure

        output = folder / "run"
        fine_tune(splits["train"], splits["val"], folder, output, batch_size=1, workers=0)
        report = measure({"gst": splits["test"]}, folder, output / "best")
        (output / "best" / "metrics.json").write_text(json.dumps(report, indent=2), encoding="utf8")
        print(report)


if __name__ == "__main__":
    main()
