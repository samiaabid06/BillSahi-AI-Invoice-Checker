"""Correcting and deciding, for the reviewer role."""
import json

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import update
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..models import AuditLog, Correction, Invoice, User, now
from ..schemas import CorrectionIn, DecisionIn, InvoiceRow, invoice_detail, invoice_row
from ..security import require
from ..services import pipeline
from ..services.extraction import AMOUNT_FIELDS, FIELD_LABELS, Item, normalise
from ..services.formats import format_amount, parse_amount

router = APIRouter(prefix="/api/reviews", tags=["Review"], dependencies=[Depends(require("reviewer"))])


def _get(db: Session, invoice_id: int) -> Invoice:
    invoice = db.get(Invoice, invoice_id)
    if invoice is None or invoice.status in ("queued", "processing", "failed"):
        raise HTTPException(404, "This bill was not found or is not ready.")
    return invoice


def _open(db: Session, invoice_id: int) -> Invoice:
    invoice = db.get(Invoice,invoice_id,with_for_update=True)
    if invoice is None:
        raise HTTPException(404,"Unknown invoice.")
    if invoice.status != "needs_review":
        raise HTTPException(409, "This bill was already decided.")
    return invoice


@router.get("", response_model=list[InvoiceRow])
def waiting(db: Session = Depends(get_db)):
    """Bills that wait for a decision, oldest first."""
    return [invoice_row(x) for x in db.query(Invoice).filter(Invoice.status == "needs_review").order_by(Invoice.id).limit(200)]


@router.get("/{invoice_id}")
def detail(invoice_id: int, db: Session = Depends(get_db)):
    invoice=_get(db,invoice_id)
    data=invoice_detail(invoice)
    data["history"]=[dict(action=x.action,at=x.created_at.isoformat()+"Z",actor=x.user_id,detail=x.detail)
                     for x in db.query(AuditLog).filter_by(invoice_id=invoice_id).order_by(AuditLog.id)]
    return data


@router.get("/{invoice_id}/pages/{number}")
def page_image(invoice_id: int, number: int, db: Session = Depends(get_db)):
    invoice = _get(db, invoice_id)
    path = get_settings().page_dir / f"{invoice.id}-{number}.jpg"
    if not 0 <= number < invoice.page_count or not path.exists():
        raise HTTPException(404, "This page was not found.")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, no-store"})


def _read_item(x) -> Item:
    values = {}
    for name in ("rate", "amount", "tax"):
        text = (getattr(x, name) or "").strip()
        values[name] = parse_amount(text)
        if text and values[name] is None:
            raise HTTPException(422, f"Item {name} '{text}' is not an amount. Write it like 1,250.00.")
    return Item(x.description.strip(), x.quantity, values["rate"], values["amount"], values["tax"])


@router.patch("/{invoice_id}")
def correct(invoice_id: int, data: CorrectionIn, user: User = Depends(require("reviewer")), db: Session = Depends(get_db)):
    """Save corrections and run every check again. The old values are kept for later training."""
    invoice = _open(db, invoice_id)
    from ..models import ExtractedField
    from ..services.extraction import EXTRA_FIELDS
    for key in EXTRA_FIELDS:
        if key in data.fields and not any(f.name == key for f in invoice.fields):
            invoice.fields.append(ExtractedField(name=key,source="none",confidence=0))
    current = {f.name: f for f in invoice.fields}
    changed = []
    for name, text in data.fields.items():
        if name not in current:
            raise HTTPException(422, f"Unknown field: {name}")
        value = normalise(name, text) if text and text.strip() else None
        if text and text.strip() and value is None:
            hint = "Write it like 1,250.00." if name in AMOUNT_FIELDS else "Write it like 10 Dec 2026." if name == "invoice_date" else ""
            raise HTTPException(422, f"{FIELD_LABELS[name]} '{text}' cannot be read. {hint}".strip())
        entry = current[name]
        if value == entry.value and entry.confidence >= 1:
            continue
        if value != entry.value:
            box = json.dumps([entry.x0, entry.y0, entry.x1, entry.y1]) if entry.x0 is not None else None
            db.add(Correction(invoice_id=invoice.id, reviewer_id=user.id, field=name, old_value=entry.value, new_value=value, page=entry.page, box=box))
        # The reviewer has looked at this value, so it is certain now, even when it did not change.
        entry.value, entry.confidence, entry.source = value, 1.0 if value else 0.0, "reviewer"
        changed.append(name)
    if data.items is not None:
        items = [item for item in map(_read_item, data.items) if item.description or item.amount is not None]
        old = [[x.description, x.quantity, format_amount(x.rate), format_amount(x.amount), format_amount(x.tax)] for x in invoice.items]
        new = [[x.description, x.quantity, format_amount(x.rate), format_amount(x.amount), format_amount(x.tax)] for x in items]
        if old != new:
            db.add(Correction(invoice_id=invoice.id, reviewer_id=user.id, field="line_items",
                              old_value=json.dumps(old, ensure_ascii=False), new_value=json.dumps(new, ensure_ascii=False)))
            pipeline.set_items(invoice, items)
            changed.append("line_items")
    if changed:
        db.flush()
        pipeline.refresh(db, invoice)
        db.add(AuditLog(user_id=user.id, invoice_id=invoice.id, action="corrected", detail=", ".join(changed)))
    db.commit()
    return invoice_detail(invoice)


@router.post("/{invoice_id}/decision")
def decide(invoice_id: int, data: DecisionIn, user: User = Depends(require("reviewer")), db: Session = Depends(get_db)):
    invoice = _open(db, invoice_id)
    if invoice.uploader_id == user.id:
        raise HTTPException(403, "You uploaded this bill, so another reviewer must decide.")
    if invoice.po_ref:
        pipeline.refresh(db,invoice)
    note = data.note.strip()
    if not note and (data.decision == "rejected" or invoice.flags):
        raise HTTPException(422, "Write a short reason. It is needed when you reject a bill or approve one that still has flags.")
    # The status is part of the condition, so two reviewers cannot both decide.
    result = db.execute(update(Invoice).where(Invoice.id == invoice.id, Invoice.status == "needs_review")
                        .values(status=data.decision, decided_at=now(), decided_by=user.id, note=note or None))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Another reviewer has just decided this bill.")
    db.add(AuditLog(user_id=user.id, invoice_id=invoice.id, action=data.decision, detail=note or None))
    db.commit()
    db.refresh(invoice)
    return invoice_detail(invoice)
