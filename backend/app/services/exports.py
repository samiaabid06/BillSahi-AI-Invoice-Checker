"""Excel export for the admin, and the training export of reviewer corrections."""
import io
import json

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from sqlalchemy.orm import Session

from ..models import Correction, Invoice
from .risk import score
from .checks import FLAG_LABELS
from .formats import parse_amount

STATUS_LABELS = {"queued": "Waiting", "processing": "Processing", "auto_approved": "Approved automatically", "needs_review": "Needs review",
                 "approved": "Approved", "rejected": "Rejected", "failed": "Not processed"}
_HEAD = ("ID", "Status", "Vendor", "Vendor GSTIN", "Buyer", "Buyer GSTIN", "Invoice number", "Invoice date", "Taxable value", "CGST", "SGST", "IGST",
         "Total", "Flags", "Reasons", "Reviewer note", "Uploaded (UTC)", "File","Currency","PO","Demo","Risk")
_WIDTHS = (6, 22, 30, 19, 30, 19, 18, 13, 15, 13, 13, 13, 15, 28, 60, 30, 18, 30,12,20,10,10)


def _safe(text: str | None) -> str | None:
    """Text from a bill must never run as a formula in Excel."""
    return f"'{text}" if text and (text.startswith(("\t","\r","\n")) or text.lstrip().startswith(("=","+","-","@"))) else text


def _sheet(book: Workbook, title: str, head: tuple, widths: tuple):
    sheet = book.create_sheet(title)
    sheet.append(head)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="003366")
    for index, width in enumerate(widths):
        sheet.column_dimensions[chr(65 + index)].width = width
    sheet.freeze_panes = "A2"
    return sheet


def workbook(db: Session) -> bytes:
    book = Workbook()
    book.remove(book.active)
    bills = _sheet(book, "Invoices", _HEAD, _WIDTHS)
    items = _sheet(book, "Line items", ("Invoice ID", "Invoice number", "Item", "Quantity", "Rate", "Amount","Tax"), (11, 18, 40, 10, 14, 15,15))
    for invoice in db.query(Invoice).order_by(Invoice.id):
        values = {f.name: f.value for f in invoice.fields}

        def money(name: str) -> float | None:
            paise = parse_amount(values.get(name))
            return paise / 100 if paise is not None else None

        bills.append([
            invoice.id, STATUS_LABELS[invoice.status], _safe(values.get("vendor_name")), _safe(values.get("vendor_gstin")), _safe(values.get("buyer_name")),
            _safe(values.get("buyer_gstin")), _safe(invoice.invoice_number), invoice.invoice_date, money("taxable_amount"), money("cgst"), money("sgst"),
            money("igst"), money("total"), ", ".join(dict.fromkeys(FLAG_LABELS[f.type] for f in invoice.flags)), "\n".join(f.reason for f in invoice.flags),
            _safe(invoice.note), invoice.created_at, _safe(invoice.original_name), invoice.currency or "INR",_safe(invoice.po_ref),invoice.demo,score(invoice.flags)])
        for x in invoice.items:
            items.append([invoice.id, _safe(invoice.invoice_number), _safe(x.description), x.quantity,
                          x.rate / 100 if x.rate is not None else None, x.amount / 100 if x.amount is not None else None,x.tax/100 if x.tax is not None else None])
    for row in bills.iter_rows(min_row=2):
        row[7].number_format = "dd mmm yyyy"
        row[16].number_format = "dd mmm yyyy hh:mm"
        row[14].alignment = Alignment(wrap_text=True, vertical="top")
        for cell in row[8:13]:
            cell.number_format = "#,##0.00"
    for row in items.iter_rows(min_row=2):
        for cell in row[4:6]:
            cell.number_format = "#,##0.00"
    for sheet in (bills, items):
        sheet.auto_filter.ref = sheet.dimensions
    output = io.BytesIO()
    book.save(output)
    return output.getvalue()


def corrections_jsonl(db: Session) -> str:
    """One JSON line for each correction on a bill that has a final decision."""
    rows = (db.query(Correction, Invoice).join(Invoice, Correction.invoice_id == Invoice.id)
            .filter(Invoice.status.in_(("approved", "rejected"))).order_by(Correction.id))
    return "".join(json.dumps({
        "invoice_id": c.invoice_id, "field": c.field, "old_value": c.old_value, "new_value": c.new_value, "page": c.page,
        "box": json.loads(c.box) if c.box else None, "page_image": f"{c.invoice_id}-{c.page}.jpg" if c.page is not None else None,
        "extractor": invoice.extractor, "decision": invoice.status, "corrected_at": c.created_at.isoformat() + "Z",
    }, ensure_ascii=False) + "\n" for c, invoice in rows)
