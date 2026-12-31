from collections import Counter, defaultdict
from statistics import mean
from sqlalchemy.orm import Session, selectinload, load_only
from ..models import Invoice, Correction
from .risk import band, score


def insights(db: Session) -> dict:
    monthly = Counter()
    distribution = Counter()
    ranks = defaultdict(list)
    engines = defaultdict(list)
    quality = []
    exposure = demo = foreign = duplicates = gst = 0
    rows = (
        db.query(Invoice)
        .options(
            load_only(
                Invoice.id,
                Invoice.demo,
                Invoice.total,
                Invoice.invoice_date,
                Invoice.vendor_id,
                Invoice.currency,
                Invoice.status,
                Invoice.ocr_mean,
                Invoice.extractor,
                Invoice.processing_ms,
            ),
            selectinload(Invoice.flags),
            selectinload(Invoice.vendor),
        )
        .filter(Invoice.status.in_(("approved", "auto_approved", "needs_review", "rejected")))
    )
    for row in rows:
        demo += int(row.demo)
        points = score(row.flags)
        distribution[band(points)] += 1
        kinds = {f.type for f in row.flags}
        duplicates += bool(kinds & {"semantic", "duplicate"})
        gst += bool(kinds & {"gst_split", "gstin_invalid"})
        if row.vendor:
            ranks[(row.vendor_id, row.vendor.name)].append(points)
        if row.ocr_mean is not None:
            quality.append(row.ocr_mean)
        if row.processing_ms is not None:
            engines[row.extractor].append(row.processing_ms)
        if row.currency not in ("INR", None):
            foreign += 1
            continue
        if row.status == "needs_review" and points:
            exposure += max(0, row.total or 0)
        if row.status in ("approved", "auto_approved") and row.invoice_date:
            monthly[row.invoice_date.isoformat()[:7]] += row.total or 0
    ranked = sorted(
        [dict(id=i, name=n, points=round(mean(v), 1), count=len(v)) for (i, n), v in ranks.items()],
        key=lambda x: -x["points"],
    )
    return dict(
        months=[dict(month=m, spend=v / 100) for m, v in sorted(monthly.items())],
        distribution=distribution,
        exposure=exposure / 100,
        ranked=ranked[:10],
        duplicates=duplicates,
        gst=gst,
        demo=demo,
        foreign=foreign,
        confidence=round(mean(quality) * 100, 1) if quality else None,
        engines=[dict(name=n, count=len(v), ms=round(mean(v))) for n, v in engines.items()],
        corrections=db.query(Correction.invoice_id).distinct().count(),
    )
