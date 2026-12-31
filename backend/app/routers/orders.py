"""Immutable purchase and receipt register. Quantities are aligned by order line."""

from typing import Annotated
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload
from ..database import get_db
from ..models import AuditLog, Invoice, PurchaseOrder, Receipt, User
from ..security import require
from ..services.formats import gstin_problem
from ..services.pipeline import refresh

router = APIRouter(prefix="/api/orders", tags=["Purchasing"])
buyer = require("admin", "accountant")
Ref = Annotated[
    str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^[A-Za-z0-9][A-Za-z0-9./_-]{0,59}$")
]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


class Line(BaseModel):
    description: Name
    quantity: int = Field(gt=0, le=10_000_000)
    rate: int = Field(gt=0, le=10**13, description="Unit price in paise")


class OrderIn(BaseModel):
    reference: Ref
    supplier: Name
    gstin: Name
    lines: list[Line] = Field(min_length=1, max_length=200)


class Delivery(BaseModel):
    reference: Ref
    order_ref: Ref
    quantities: list[Annotated[int, Field(ge=0, le=10_000_000)]] = Field(min_length=1, max_length=200)


def save(db: Session, user: User, ref: str, action: str, identifier: str):
    try:
        db.flush()
        db.add(AuditLog(user_id=user.id, action=action, detail=identifier))
        for invoice in db.query(Invoice).filter_by(po_ref=ref, status="needs_review").with_for_update():
            refresh(db, invoice)
            db.add(AuditLog(user_id=user.id, invoice_id=invoice.id, action="order_rechecked", detail=identifier))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Reference already recorded.") from None
    return {"reference": identifier}


@router.get("")
def register(user: User = Depends(buyer), db: Session = Depends(get_db)):
    rows = (
        db.query(PurchaseOrder).options(selectinload(PurchaseOrder.receipts)).order_by(PurchaseOrder.created_at.desc())
    )
    return [
        dict(
            reference=x.reference,
            supplier=x.supplier,
            gstin=x.gstin,
            lines=x.lines,
            receipts=[dict(reference=r.reference, quantities=r.quantities, date=r.created_at) for r in x.receipts],
        )
        for x in rows
    ]


@router.post("", status_code=201)
def create(data: OrderIn, user: User = Depends(buyer), db: Session = Depends(get_db)):
    data.gstin = data.gstin.upper()
    if gstin_problem(data.gstin):
        raise HTTPException(422, "Check the supplier GSTIN including the checksum.")
    if len(set(x.description.casefold() for x in data.lines)) != len(data.lines):
        raise HTTPException(422, "Combine repeated product descriptions.")
    db.add(PurchaseOrder(**data.model_dump()))
    return save(db, user, data.reference, "order_created", data.reference)


@router.post("/receipts", status_code=201)
def receive(data: Delivery, user: User = Depends(buyer), db: Session = Depends(get_db)):
    # Serialize receipt totals even on SQLite, where FOR UPDATE is ignored.
    if db.get_bind().dialect.name == "sqlite":
        from sqlalchemy import update

        db.execute(
            update(PurchaseOrder)
            .where(PurchaseOrder.reference == data.order_ref)
            .values(supplier=PurchaseOrder.supplier)
        )
    order = db.get(PurchaseOrder, data.order_ref, with_for_update=True)
    if not order:
        raise HTTPException(404, "Purchase order not found.")
    if len(data.quantities) != len(order.lines) or not any(data.quantities):
        raise HTTPException(422, "Record one quantity per order line and at least one received unit.")
    for i, line in enumerate(order.lines):
        if sum(r.quantities[i] for r in order.receipts) + data.quantities[i] > line["quantity"]:
            raise HTTPException(422, "Delivery exceeds remaining order quantity.")
    order.receipts.append(Receipt(**data.model_dump()))
    return save(db, user, data.order_ref, "receipt_created", data.reference)
