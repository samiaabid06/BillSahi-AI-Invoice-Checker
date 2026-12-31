"""Run each held-out scan through RapidOCR once. Evaluate both extractors on that same input."""

import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
from dataclasses import asdict

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
DATA = ROOT / "ml/data/local-948-160"


def main():
    from app.services import images, ocr, layoutlm, extraction
    from billsahi_ml.evaluate import score

    rows = [json.loads(line) for line in (DATA / "gst.jsonl").read_text(encoding="utf8").splitlines()]
    rows = [r for r in rows if r["split"] == "test"]
    assert len(rows) == 20
    cache = DATA / "ocr"
    cache.mkdir(exist_ok=True)
    for row in rows:
        file = cache / (row["id"] + ".json")
        if not file.exists():
            page = images.clean_page(images.load_pages(DATA / row["image"], 1)[0])
            lines = ocr.read_page(page)
            file.write_text(json.dumps([asdict(line) for line in lines]), encoding="utf8")
            print(row["id"], len(lines), flush=True)
    if "--ocr-only" in sys.argv:
        return
    assert layoutlm.available() and "adapter" in layoutlm._state, "GST adapter did not load"
    predictions = {name: {} for name in ("rules", "adapter", "hybrid")}
    for row in rows:
        key = row["id"]
        lines = [ocr.Line(**d) for d in json.loads((cache / (key + ".json")).read_text(encoding="utf8"))]
        page = images.clean_page(images.load_pages(DATA / row["image"], 1)[0])
        rules = extraction.extract_with_rules(lines).fields
        adapter = layoutlm.extract(lines, [page])
        for name, fields in [
            ("rules", rules),
            ("adapter", adapter),
            ("hybrid", extraction.merge_adapter(rules, adapter)),
        ]:
            predictions[name][key] = {k.upper(): v.value for k, v in fields.items()}
    report = {name: score(rows, lambda row: values[row["id"]]) for name, values in predictions.items()}
    report.update(source="Synthetic GST scans with RapidOCR, test layout 7", seed=948)
    for name in predictions:
        print(name, report[name]["mean_f1"], report[name]["all_fields_correct"])
    (ROOT / "ml/results/layout-ocr.json").write_text(json.dumps(report, indent=2), encoding="utf8")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        os.environ.update(
            DB_URL="",
            DATA_DIR=folder,
            MODEL_DIR=str(ROOT / "models/gst-adapter"),
            JWT_SECRET=secrets.token_hex(32),
            SEED_PASSWORD=secrets.token_hex(16),
        )
        main()
