"""What the API accepts and returns."""
import re
from datetime import date, datetime, timezone
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, PlainSerializer

from .models import Invoice
from .services.risk import ACTIONS, score, band
from .services.checks import FLAG_LABELS
from .services.extraction import FIELD_LABELS
from .services.formats import format_amount

Role = Literal["uploader", "reviewer", "accountant", "admin"]
# Times are stored in UTC. The Z tells the browser to show them in the user's own time zone.
UtcTime = Annotated[datetime, PlainSerializer(lambda t: t.replace(tzinfo=timezone.utc).isoformat().replace("+00:00", "Z"), when_used="json")]


def _email(value: object) -> str:
    text = str(value or "").strip().lower()
    if len(text) > 254 or not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text):
        raise ValueError("Enter a full email address, such as name@company.com.")
    return text


Email = Annotated[str, BeforeValidator(_email)]
NewPassword = Annotated[str, Field(min_length=10, max_length=72)]


class LoginIn(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=200)


class UserOut(BaseModel):
    model_config = {"from_attributes": True}
    id: int
    email: str
    role: Role
    is_active: bool
    created_at: UtcTime


class UserIn(BaseModel):
    email: Email
    password: NewPassword
    role: Role


class UserChange(BaseModel):
    role: Role | None = None
    is_active: bool | None = None
    password: NewPassword | None = None


class ItemIn(BaseModel):
    description: str = Field("", max_length=300)
    quantity: float | None = Field(None, ge=0, le=10_000_000)
    rate: str | None = Field(None, max_length=30)
    tax: str | None = Field(None, max_length=30)
    amount: str | None = Field(None, max_length=30)


class CorrectionIn(BaseModel):
    fields: dict[str, Annotated[str,Field(max_length=300)] | None] = Field(default_factory=dict,max_length=20)
    items: list[ItemIn] | None = Field(None, max_length=200)


class DecisionIn(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str = Field("", max_length=500)


class InvoiceRow(BaseModel):
    risk:int
    level:str
    demo:bool
    currency:str
    po_ref:str|None
    id: int
    file_name: str
    status: str
    step: str | None
    error: str | None
    vendor: str | None
    invoice_number: str | None
    total: str | None
    flags: list[str]
    created_at: UtcTime
    decided_at: UtcTime | None
    note: str | None


def invoice_row(invoice: Invoice) -> InvoiceRow:
    points=score(invoice.flags)
    return InvoiceRow(risk=points,level=band(points),demo=invoice.demo,currency=invoice.currency or "INR",po_ref=invoice.po_ref,
        id=invoice.id, file_name=invoice.original_name, status=invoice.status, step=invoice.step, error=invoice.error,
        vendor=invoice.vendor.name if invoice.vendor else None, invoice_number=invoice.invoice_number,
        total=format_amount(invoice.total), flags=list(dict.fromkeys(FLAG_LABELS[f.type] for f in invoice.flags)),
        created_at=invoice.created_at, decided_at=invoice.decided_at, note=invoice.note)


def _shown(field) -> str | None:
    if field.name == "invoice_date" and field.value:
        return f"{date.fromisoformat(field.value):%d %b %Y}"
    return field.value


def invoice_detail(invoice: Invoice) -> dict:
    from .config import get_settings
    return {
        "threshold":get_settings().confidence_threshold,
        **invoice_row(invoice).model_dump(mode="json"),
        "page_count": invoice.page_count,
        "extractor": invoice.extractor,
        "processing_ms": invoice.processing_ms,
        "fields": [{
            "name": f.name, "label": FIELD_LABELS[f.name], "value": _shown(f), "confidence": f.confidence, "source": f.source,
            "page": f.page, "box": [f.x0, f.y0, f.x1, f.y1] if f.x0 is not None else None,
        } for f in invoice.fields],
        "items": [{"description": x.description, "quantity": x.quantity, "rate": format_amount(x.rate), "amount": format_amount(x.amount), "tax":format_amount(x.tax)}
                  for x in invoice.items],
        "problems": [{"type": f.type, "label": FLAG_LABELS[f.type], "action": ACTIONS.get(f.type,"Verify the original and correct any discrepancies."), "reason": f.reason, "field": f.field} for f in invoice.flags],
    }
