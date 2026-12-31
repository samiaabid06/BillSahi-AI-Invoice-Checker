"""Measure the whole app, from image to decision, on new generated GST bills with planted errors.

Run it from the project folder:  .venv\\Scripts\\python ml\\evaluate_app.py --bills 100
The bills are generated, so the scores show how the app works on clear layouts. They are not a promise for real bills.
"""
import argparse
from rapidfuzz.distance import Levenshtein
import json
import os
import random
import secrets
import sys
import tempfile
from collections import Counter
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "ml")]


def plan(count: int, seed: int):
    """Yield (image, correct values, planted error or None)."""
    from billsahi_ml.gst_generator import draw, random_bill, scan

    rng = random.Random(seed)
    clean = []
    for i in range(count):
        kind = "duplicate" if i % 10 == 9 else "total_mismatch" if i % 10 == 4 else "gstin_invalid" if i % 10 == 7 else None
        bill = random_bill(rng, i % 8)
        if kind == "duplicate":
            bill = rng.choice(clean)
        elif kind == "total_mismatch":
            bill = replace(bill, total_override=bill.total + rng.choice((-1, 1)) * rng.randint(5, 40) * 1000)
        elif kind == "gstin_invalid":
            at = rng.randint(7, 10)
            old = bill.vendor_gstin
            bill = replace(bill, vendor_gstin=old[:at] + str((int(old[at]) + rng.randint(1, 8)) % 10) + old[at + 1:])
        else:
            clean.append(bill)
        image = draw(bill, seed + i).image
        reference=" ".join(s[0] for s in sorted(draw(bill,seed+i).segments,key=lambda s:(s[1][1]//15,s[1][0])))
        yield (scan(image, seed + i, rng.uniform(0.3, 1.0)) if i % 2 or kind == "duplicate" else image), bill, kind, reference


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--bills", type=int, default=100)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args()
    if args.bills<1:
        parser.error("At least one invoice is required")
    errors=Counter()
    labels,scores,predictions=[],[],[]
    from sklearn.metrics import average_precision_score,confusion_matrix,precision_recall_fscore_support
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        os.environ.update(AUTO_APPROVE="true", REQUIRE_PO="false", APPROVAL_LIMIT="0", RISK_WEIGHTS="{}", DB_URL="", DATA_DIR=folder, JWT_SECRET=secrets.token_hex(32), SEED_PASSWORD=secrets.token_hex(8))
        from app.database import Base, SessionLocal, engine
        from app.models import Invoice, User
        from app.services.extraction import FIELD_NAMES
        from app.services.risk import score
        from app.services.worker import run_next
        from app.config import get_settings

        Base.metadata.create_all(engine)
        fields, flags, decisions, seconds = Counter(), Counter(), Counter(), []
        kinds = ("duplicate", "total_mismatch", "gstin_invalid")
        with SessionLocal() as db:
            db.add(User(id=1, email="test@company.example", password_hash="-", role="uploader"))
            db.commit()
            for i, (image, bill, planted, reference) in enumerate(plan(args.bills, args.seed)):
                image.save(get_settings().upload_dir / f"{i}.png")
                db.add(Invoice(uploader_id=1, original_name=f"{i}.png", stored_name=f"{i}.png", sha256=str(i)))
                db.commit()
                run_next()
                db.expire_all()
                invoice = db.query(Invoice).order_by(Invoice.id.desc()).first()
                truth, got = bill.truth(), {f.name: f.value for f in invoice.fields}
                ref=" ".join(reference.split())
                hyp=" ".join((invoice.text or "").split())
                errors["chars"]+=len(ref)
                errors["words"]+=len(ref.split())
                errors["cer"]+=Levenshtein.distance(ref,hyp)
                errors["wer"]+=Levenshtein.distance(ref.split(),hyp.split())
                expected_items=[(n,q,r*100,q*r*100) for n,q,r in bill.items]
                actual=[(x.description,x.quantity,x.rate,x.amount) for x in invoice.items]
                errors["rows"]+=max(len(actual),len(expected_items))
                errors["matched"]+=sum(x==y for x,y in zip(actual,expected_items))
                correct = True
                for name in FIELD_NAMES:
                    expected, value = truth.get(name), got.get(name)
                    fields[name, "expected"] += expected is not None
                    fields[name, "predicted"] += value is not None
                    fields[name, "right"] += value is not None and value == expected
                    correct &= value == expected
                found = {f.type for f in invoice.flags}
                labels.append(int(planted is not None))
                predictions.append(int(bool(found.intersection(kinds))))
                scores.append(score([f for f in invoice.flags if f.type in kinds]))
                for kind in kinds:
                    flags[kind, "right"] += kind in found and planted == kind
                    flags[kind, "predicted"] += kind in found
                    flags[kind, "expected"] += planted == kind
                decisions["all fields correct"] += correct
                if invoice.status == "auto_approved":
                    decisions["auto-approved"] += 1
                    decisions["auto-approved with an error"] += planted is not None or not correct
                decisions["correct bills"] += planted is None
                decisions["correct bills auto-approved"] += planted is None and invoice.status == "auto_approved"
                if invoice.processing_ms is not None:
                    seconds.append(invoice.processing_ms / 1000)
                if not correct or invoice.status == "failed":
                    print(f"bill {i} ({planted or 'no planted error'}):", {k: (truth.get(k), got.get(k)) for k in FIELD_NAMES if truth.get(k) != got.get(k)}, invoice.status)
        extractor = invoice.extractor
        engine.dispose()

    def table(counts: Counter, names) -> dict:
        result = {}
        for name in names:
            right, predicted, expected = (counts[name, k] for k in ("right", "predicted", "expected"))
            p, r = right / predicted if predicted else 0, right / expected if expected else 0
            result[name] = dict(precision=round(p, 3), recall=round(r, 3), f1=round(2 * p * r / (p + r), 3) if p + r else 0, bills=expected)
        return result

    report = dict(bills=args.bills, seed=args.seed, extractor=extractor, fields=table(fields, FIELD_NAMES), flags=table(flags, kinds),
                  decisions=dict(decisions), average_seconds=round(sum(seconds)/len(seconds),3) if seconds else None)
    p,r,f,_=precision_recall_fscore_support(labels,predictions,average="binary",zero_division=0)
    report.update(source="synthetic", completed=len(seconds),cer=errors["cer"]/errors["chars"],wer=errors["wer"]/errors["words"],
        exact_all_fields=decisions["all fields correct"]/args.bills,line_accuracy=errors["matched"]/errors["rows"],
        planted_rules=dict(precision=float(p),recall=float(r),f1=float(f),
            average_precision=float(average_precision_score(labels,scores)) if len(set(labels))==2 else None,
            confusion=confusion_matrix(labels,predictions,labels=[0,1]).tolist()))
    path = ROOT / "ml" / "results" / f"synthetic-{extractor}-{args.seed}-{args.bills}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
