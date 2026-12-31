"""Checks that run after extraction. Each problem gives one flag with a reason a person can read.

A flag means "check this bill". It does not mean fraud.
"""
import statistics
from dataclasses import dataclass
from datetime import date, timedelta

from rapidfuzz import fuzz
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import Invoice, PurchaseOrder
from .risk import anomaly, similarity
from .extraction import FIELD_LABELS, Item
from .formats import format_amount, gstin_problem, number_key, parse_amount

KEY_FIELDS = ("vendor_name", "vendor_gstin", "invoice_number", "invoice_date", "taxable_amount", "total")
FLAG_LABELS = {
    "model_suggestion": "Verify model suggestion",
    "semantic":"Similar content", "quality":"Image quality", "conflict":"Conflicting totals",
    "anomaly":"Unusual spending pattern", "policy":"Manual approval", "currency":"Check currency",
    "order":"Order check", "supplier":"Supplier mismatch", "quantity":"Quantity mismatch", "price":"Price mismatch",
    "missing_field": "Missing field", "low_confidence": "Not sure", "item_mismatch": "Items do not add up",
    "total_mismatch": "Total does not match", "gst_split": "GST does not match", "gstin_invalid": "GSTIN is not valid",
    "duplicate": "Possible duplicate", "unusual_amount": "Unusual amount", "date_check": "Check the date",
}


@dataclass
class Problem:
    type: str
    reason: str
    field: str | None = None


def rs(paise: int) -> str:
    return f"₹{format_amount(paise).removesuffix('.00')}"


def check_fields(values: dict[str, str | None], confidence: dict[str, float]) -> list[Problem]:
    threshold = get_settings().confidence_threshold
    problems = []
    for name in KEY_FIELDS:
        if not values.get(name):
            problems.append(Problem("missing_field", f"{FIELD_LABELS[name]} was not found on the bill.", name))
    for name, value in values.items():
        if value and confidence.get(name, 0) < threshold:
            problems.append(Problem("low_confidence", f"{FIELD_LABELS[name]} was read with only {confidence.get(name, 0):.0%} confidence.", name))
    if values.get("invoice_date"):
        bill_date = date.fromisoformat(values["invoice_date"])
        if bill_date > date.today() + timedelta(days=1):
            problems.append(Problem("date_check", f"The bill date {bill_date:%d %b %Y} is in the future.", "invoice_date"))
    return problems


def check_amounts(values: dict[str, str | None], items: list[Item]) -> list[Problem]:
    tolerance = round(get_settings().amount_tolerance * 100)
    taxable, cgst, sgst, igst, total = (parse_amount(values.get(k)) for k in ("taxable_amount", "cgst", "sgst", "igst", "total"))
    problems = []

    for item in items:
        if item.quantity is not None and item.rate is not None and item.amount is not None:
            expected = round(item.quantity * item.rate)
            if abs(expected - item.amount) > tolerance:
                problems.append(Problem("item_mismatch", f"{item.description or 'An item'}: {item.quantity:g} × {rs(item.rate)} is {rs(expected)}, "
                                                         f"but the bill shows {rs(item.amount)}."))
    amounts = [item.amount for item in items if item.amount is not None]
    if amounts and taxable is not None and abs(sum(amounts) - taxable) > tolerance:
        problems.append(Problem("item_mismatch", f"The items add up to {rs(sum(amounts))}, but the taxable value is {rs(taxable)}.", "taxable_amount"))

    tax = sum(x or 0 for x in (cgst, sgst, igst))
    if items and all(i.tax is not None for i in items) and abs(sum(i.tax for i in items)-tax)>tolerance:
        problems.append(Problem("gst_split","Line taxes differ from the invoice tax total.","taxable_amount"))
    if taxable is not None and total is not None and abs(taxable + tax - total) > tolerance:
        problems.append(Problem("total_mismatch", f"Taxable value + tax is {rs(taxable + tax)}, but the bill total is {rs(total)}.", "total"))

    if igst and (cgst or sgst):
        problems.append(Problem("gst_split", "The bill has IGST together with CGST or SGST. Only one kind should be used.", "igst"))
    elif (cgst or sgst) and abs((cgst or 0) - (sgst or 0)) > tolerance:
        problems.append(Problem("gst_split", f"CGST is {rs(cgst or 0)} and SGST is {rs(sgst or 0)}. They should be equal.", "cgst"))
    return problems


def check_gstins(values: dict[str, str | None]) -> list[Problem]:
    problems = []
    for name in ("vendor_gstin", "buyer_gstin"):
        if values.get(name) and (problem := gstin_problem(values[name])):
            problems.append(Problem("gstin_invalid", f"{FIELD_LABELS[name]} {values[name]} {problem}.", name))
    vendor, buyer = values.get("vendor_gstin"), values.get("buyer_gstin")
    if vendor and buyer and not problems:
        same_state = vendor[:2] == buyer[:2]
        if same_state and parse_amount(values.get("igst")):
            problems.append(Problem("gst_split", "Vendor and buyer are registered in the same state, but the bill charges IGST.", "igst"))
        if not same_state and (parse_amount(values.get("cgst")) or parse_amount(values.get("sgst"))):
            problems.append(Problem("gst_split", "Vendor and buyer are registered in different states, but the bill charges CGST and SGST.", "cgst"))
    return problems


def check_history(db: Session, invoice: Invoice) -> list[Problem]:
    """Compare the bill with earlier uploads: the same file, the same bill, or an unusual amount."""
    settings = get_settings()
    earlier = db.query(Invoice).filter(Invoice.id < invoice.id, Invoice.status != "failed")
    status = {"auto_approved": "approved automatically", "approved": "approved", "rejected": "rejected", "needs_review": "sent for review"}

    def when(other: Invoice) -> str:
        return f"uploaded on {other.created_at + timedelta(hours=5, minutes=30):%d %b %Y} and {status.get(other.status, 'not decided yet')}"

    problems = []
    same_file = earlier.filter(Invoice.sha256 == invoice.sha256).first()
    if same_file:
        return [Problem("duplicate", f"This exact file was already {when(same_file)}.")]
    if invoice.vendor_id is None:
        return []

    active = earlier.filter(Invoice.vendor_id == invoice.vendor_id, Invoice.status != "rejected")
    key = number_key(invoice.invoice_number)
    twin = active.filter(Invoice.number_key == key).first() if key else None
    if twin:
        problems.append(Problem("duplicate", f"The same vendor and invoice number {twin.invoice_number} was {when(twin)}, "
                                             f"with a total of {rs(twin.total) if twin.total is not None else 'unknown amount'}.", "invoice_number"))
    elif invoice.total is not None and invoice.invoice_date:
        for other in active.filter(Invoice.total == invoice.total, Invoice.invoice_date == invoice.invoice_date):
            if fuzz.token_sort_ratio(other.text or "", invoice.text or "") >= 85:
                problems.append(Problem("duplicate", f"{'Bill ' + other.invoice_number if other.invoice_number else 'An earlier bill'} from this vendor has the same date, the same total and almost "
                                                     f"the same text. It was {when(other)}.", "invoice_number"))
                break

            if len((invoice.text or "").split())>=4 and len((other.text or "").split())>=4:
                match=similarity(invoice.text,other.text)
                if match is not None and match>=0.88:
                    problems.append(Problem("semantic",f"Invoice #{other.id} has the same vendor, date and total with similar wording (cosine {match:.2f}).","invoice_number"))
                    break

    active=active.filter(Invoice.demo==invoice.demo,(Invoice.currency==invoice.currency) | ((Invoice.currency.is_(None)) & (invoice.currency=="INR")))
    totals = [t for (t,) in active.filter(Invoice.status.in_(("approved", "auto_approved")), Invoice.total.is_not(None)).order_by(Invoice.id).with_entities(Invoice.total)]
    if invoice.total is not None and len(totals) >= settings.unusual_min_history:
        outlier=anomaly(totals,invoice.total)
        if outlier is not None and outlier>=0.65:
            problems.append(Problem("anomaly",f"Isolation Forest scored this total {outlier:.2f} against {min(500,len(totals))} approved vendor amounts.","total"))
        mean = statistics.fmean(totals)
        # A vendor with nearly equal bills would make every small change look unusual, so use at least 10% of the mean.
        spread = max(statistics.stdev(totals), 0.10 * mean, 1)
        score = (invoice.total - mean) / spread
        if abs(score) > settings.unusual_z_score:
            problems.append(Problem("unusual_amount", f"The total {rs(invoice.total)} is unusually {'high' if score > 0 else 'low'}. This vendor's "
                                                      f"{len(totals)} approved bills average {rs(round(mean / 100) * 100)}.", "total"))
    return problems


def run_checks(db: Session, invoice: Invoice, values: dict[str, str | None], confidence: dict[str, float], items: list[Item]) -> list[Problem]:
    settings=get_settings()
    extra=match_order(db,invoice,values,items)
    for field in invoice.fields:
        if field.source == "adapter":
            extra.append(Problem("model_suggestion", f"LayoutLMv3 suggested {FIELD_LABELS[field.name]}. Confirm it against the source.", field.name))
    if invoice.quality_issue:
        extra.append(Problem("quality",invoice.quality_issue))
    if invoice.currency!="INR":
        extra.append(Problem("currency","Only INR is supported for spend reporting.","currency"))
    if not settings.auto_approve or (settings.approval_limit and (invoice.total or 0)>settings.approval_limit*100) or (invoice.total or 0)<=0:
        extra.append(Problem("policy","This invoice falls outside the automatic approval policy.","total"))
    return extra + check_history(db, invoice) + check_amounts(values, items) + check_gstins(values) + check_fields(values, confidence)


def match_order(db:Session, invoice:Invoice, values:dict, items:list[Item])->list[Problem]:
    ref=invoice.po_ref
    if not ref and not get_settings().require_po:
        return []
    order=db.get(PurchaseOrder,ref,with_for_update=True) if ref else None
    if not order:
        return [Problem("order","No matching purchase order on file.","po_number")]
    issues=[]
    if db.query(Invoice.id).filter(Invoice.id!=invoice.id,Invoice.po_ref==ref,Invoice.status.in_(("approved","auto_approved"))).first():
        issues.append(Problem("order","Another approved invoice already uses this order.","po_number"))
    if order.gstin!=values.get("vendor_gstin") or order.supplier.casefold()!=(values.get("vendor_name") or "").casefold():
        issues.append(Problem("supplier",f"Order {ref} specifies {order.supplier} ({order.gstin}).","vendor_name"))
    billed={x.description.strip().casefold():x for x in items}
    if len(billed)!=len(items) or len(items)!=len(order.lines):
        issues.append(Problem("quantity","Invoice and purchase order line counts or unique descriptions differ.","po_number"))
    for i,line in enumerate(order.lines):
        name=line["description"]
        item=billed.get(name.casefold())
        received=sum(r.quantities[i] for r in order.receipts)
        if not item or item.quantity!=line["quantity"] or received!=line["quantity"]:
            issues.append(Problem("quantity",f"{name}: ordered {line['quantity']}, received {received}, billed {item.quantity if item else 'missing'}.","po_number"))
        if item and (item.rate!=line["rate"] or item.amount!=line["quantity"]*line["rate"]):
            issues.append(Problem("price",f"{name}: agreed unit rate {rs(line['rate'])} differs from invoice.","po_number"))
    return issues
