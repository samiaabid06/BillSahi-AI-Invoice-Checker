"""Process one bill from file to decision."""
import logging
import time

from PIL import Image
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AuditLog, ExtractedField, Flag, Invoice, LineItem, Vendor, now
from . import extraction, ocr
from .checks import run_checks
from .extraction import FIELD_NAMES, EXTRA_FIELDS, Item
from .formats import gstin_problem, name_key, number_key, parse_amount, parse_date
from .images import UnreadableFile, clean_page, load_pages, quality_issue

log = logging.getLogger("billsahi")


def process(db: Session, invoice: Invoice) -> None:
    started = time.perf_counter()
    settings = get_settings()

    def step(name: str) -> None:
        invoice.step = name
        db.commit()

    step("clean")
    pages = [clean_page(page) for page in load_pages(settings.upload_dir / invoice.stored_name, settings.max_pdf_pages)]
    for number, page in enumerate(pages):
        Image.fromarray(page).save(settings.page_dir / f"{invoice.id}-{number}.jpg", quality=88)
    invoice.page_count = len(pages)

    step("read")
    lines = [line for number, page in enumerate(pages) for line in ocr.read_page(page, number)]
    if len(lines) < 5 or sum(line.score for line in lines) / len(lines) < 0.6:
        raise UnreadableFile("The text on this bill cannot be read. Take a clear, well-lit photo of the whole bill and upload it again.")

    invoice.ocr_mean = sum(line.score for line in lines)/len(lines)
    invoice.quality_issue = quality_issue(pages)
    step("extract")
    result = extraction.extract(lines, pages)
    invoice.extractor = result.engine
    invoice.text = "\n".join(line.text for line in lines)
    invoice.fields.clear()
    invoice.items.clear()
    db.flush()
    for name in FIELD_NAMES + EXTRA_FIELDS:
        found = result.fields.get(name)
        box = found.box if found else (None,) * 4
        invoice.fields.append(ExtractedField(
            name=name, value=found.value if found else None, confidence=found.confidence if found else 0,
            source=found.source if found else "none", page=found.page if found else None, x0=box[0], y0=box[1], x1=box[2], y1=box[3]))
    set_items(invoice, result.items)

    step("rules")
    flags = refresh(db, invoice, on_history=lambda: step("history"))
    invoice.status = "needs_review" if flags else "auto_approved"
    invoice.step = None
    invoice.error = None
    invoice.processed_at = now()
    invoice.processing_ms = round((time.perf_counter() - started) * 1000)
    if not flags:
        invoice.decided_at = invoice.processed_at
    db.add(AuditLog(invoice_id=invoice.id, action=invoice.status, detail=", ".join(sorted({f.type for f in flags})) or "All checks passed"))
    db.commit()


def set_items(invoice: Invoice, items: list[Item]) -> None:
    invoice.items = [LineItem(position=i, description=x.description, quantity=x.quantity, rate=x.rate, amount=x.amount, tax=x.tax) for i, x in enumerate(items)]


def refresh(db: Session, invoice: Invoice, on_history=None) -> list[Flag]:
    """Copy the main values to the invoice and run every check again. Also used after a correction."""
    values = {f.name: f.value for f in invoice.fields}
    invoice.vendor = find_vendor(db, values.get("vendor_name"), values.get("vendor_gstin"))
    invoice.vendor_id = invoice.vendor.id if invoice.vendor else None
    invoice.invoice_number = (values.get("invoice_number") or "")[:100] or None
    invoice.number_key = number_key(invoice.invoice_number)
    invoice.invoice_date = parse_date(values.get("invoice_date"))
    invoice.currency = values.get("currency") or "INR"
    invoice.po_ref = values.get("po_number")
    invoice.total = parse_amount(values.get("total"))
    if on_history:
        on_history()
    items = [Item(x.description, x.quantity, x.rate, x.amount, x.tax) for x in invoice.items]
    problems = run_checks(db, invoice, values, {f.name: f.confidence for f in invoice.fields}, items)
    import re
    from .checks import Problem
    totals={parse_amount(x) for x in re.findall(r"(?im)^\s*grand\s*total\s*:?\s*(?:INR|Rs\.?|₹)?\s*([\d,.]+)",invoice.text or "")}
    if len(totals-{None})>1:
        problems.append(Problem("conflict","Different grand totals are visible. Check for edits or combined invoices.","total"))
    invoice.flags = [Flag(type=p.type, reason=p.reason, field=p.field) for p in problems]
    db.flush()
    return invoice.flags


def find_vendor(db: Session, name: str | None, gstin: str | None) -> Vendor | None:
    """A valid GSTIN identifies the vendor. Without one, the name is used."""
    gstin = gstin if gstin and not gstin_problem(gstin) else None
    key = name_key(name) if name else ""
    vendor = db.query(Vendor).filter(Vendor.gstin == gstin).first() if gstin else None
    if vendor is None and key:
        same_name = db.query(Vendor).filter(Vendor.name_key == key)
        vendor = same_name.filter(Vendor.gstin.is_(None)).first() if gstin else same_name.first()
        if vendor and gstin:
            vendor.gstin = gstin
    if vendor is None and (key or gstin):
        vendor = Vendor(name=(name or gstin)[:200], name_key=key[:200], gstin=gstin)
        db.add(vendor)
        db.flush()
    return vendor
