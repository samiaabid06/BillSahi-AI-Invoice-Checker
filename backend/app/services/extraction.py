"""Find the invoice fields in the OCR lines.

Two extractors give the same kind of result:
- the fine-tuned LayoutLMv3 model (layoutlm.py), when a trained model is available
- the position and label rules in this file, as the fallback and for the line items
"""
import re
from dataclasses import dataclass, field

from .formats import clean_gstin, format_amount, gstin_problem, parse_amount, parse_date
from .ocr import Line

FIELD_NAMES = ("vendor_name", "vendor_gstin", "buyer_name", "buyer_gstin", "invoice_number", "invoice_date",
               "taxable_amount", "cgst", "sgst", "igst", "total")
EXTRA_FIELDS = ("currency", "payment_terms", "po_number")
AMOUNT_FIELDS = ("taxable_amount", "cgst", "sgst", "igst", "total")
FIELD_LABELS = {
    "currency":"Currency", "payment_terms":"Payment terms / method", "po_number":"Purchase order",
    "vendor_name": "Vendor", "vendor_gstin": "Vendor GSTIN", "buyer_name": "Buyer", "buyer_gstin": "Buyer GSTIN",
    "invoice_number": "Invoice number", "invoice_date": "Invoice date", "taxable_amount": "Taxable value",
    "cgst": "CGST", "sgst": "SGST", "igst": "IGST", "total": "Total",
}


@dataclass
class Found:
    value: str
    confidence: float
    source: str  # "model" or "rules"
    page: int
    box: tuple[int, int, int, int]


@dataclass
class Item:
    description: str
    quantity: float | None
    rate: int | None
    amount: int | None
    tax: int | None = None


@dataclass
class Extraction:
    fields: dict[str, Found] = field(default_factory=dict)
    items: list[Item] = field(default_factory=list)
    engine: str = "rules"


def normalise(name: str, text: str) -> str | None:
    """One standard form for each field. Returns None when the text cannot be that field."""
    text = " ".join(text.split()).strip(" :;,|")
    if not text:
        return None
    if name == "currency":
        return text.upper() if re.fullmatch("[a-zA-Z]{3}", text) else None
    if name == "po_number":
        return text.upper() if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9./_-]{0,59}", text) else None
    if name in AMOUNT_FIELDS:
        amount = parse_amount(text)
        return format_amount(amount)
    if name == "invoice_date":
        parsed = parse_date(text)
        return parsed.isoformat() if parsed else None
    if name.endswith("gstin"):
        return clean_gstin(text)
    return text[:300]


# ---------------------------------------------------------------- rules

_NUMBER = re.compile(r"(?i)\b(?:tax\s*)?(?:invoice|inv|b[i1l]{3})\s*(?:no|number|num|#)(?![a-z])\.?|\b(?:invoice|inv|b[i1l]{3})\s*#")
_DATE = re.compile(r"(?i)\b(?:invoice|bill)\s*date|\bdate\s*of\s*(?:issue|invoice)|\bdated?(?![a-z])")
_NOT_INVOICE_DATE = re.compile(r"(?i)\b(?:due|delivery|order|supply|p\.?o\.?|ack)\b")
_BUYER = re.compile(r"(?i)^\W*(?:buyer|bill(?:ed)?\s*to|customer|consignee|sold\s*to|invoice\s*to)\b(?:\s*\(.*?\))?")
_TAXABLE = re.compile(r"(?i)\btaxable\s*(?:value|amount|amt)?\b|\bsub\s*-?\s*total\b|\btotal\s*before\s*tax\b")
_GRAND = re.compile(r"(?i)\bgrand\s*total\b|\b(?:invoice|bill)\s*total\b|\btotal\s*after\s*tax\b|\bnet\s*(?:payable|amount)"
                    r"|\bamount\s*(?:payable|due)|\btotal\s*(?:amount|payable|due)")
_TOTAL = re.compile(r"(?i)^\W*total\b(?!\s*(?:qty|quantity|items?|tax|gst|before|discount))")
_TAX = {"cgst": re.compile(r"(?i)\bc\s*gst\b|\bcentral\s*tax\b"), "sgst": re.compile(r"(?i)\b(?:s|ut)\s*gst\b|\bstate\s*tax\b"),
        "igst": re.compile(r"(?i)\bi\s*gst\b|\bintegrated\s*tax\b")}
_TITLE = re.compile(r"(?i)\b(?:tax\s*invoice|invoice|bill\s*of\s*supply|original|duplicate|triplicate|receipt|recipient|e-?way)\b")
_GSTIN_WORDS = re.compile(r"(?i)\bGST\s*(?:IN|NO|REG)?\b[\s.:/#-]*(?:UIN)?|\bGSTIN|\bUIN\b")
_AMOUNT_TOKEN = re.compile(r"(?<![\w.,])(?:rs\.?\s*|inr\s*|₹\s*)?(\d[\d,]*(?:\.\d{1,2})?)(?![\w.,]*%)(?![\d,])", re.I)
_COLUMNS = {
    "description": re.compile(r"(?i)^(?:description|particulars|items?|product|goods|name\s*of\s*(?:item|product))"),
    "quantity": re.compile(r"(?i)^(?:qty|quantity|nos|units?)\b"),
    "rate": re.compile(r"(?i)^(?:rate|price|unit\s*(?:price|rate|cost)|mrp)\b"),
    "tax": re.compile(r"(?i)^(?:gst|tax)(?:\s+amount)?$"),
    "amount": re.compile(r"(?i)^(?:amount|amt|total|value|taxable)\b"),
}


def _same_row(a: Line, b: Line) -> bool:
    return a.page == b.page and abs(a.cy - b.cy) < 0.6 * max(min(a.height, b.height), 8)


def _right_of(label: Line, lines: list[Line]) -> list[Line]:
    return sorted((x for x in lines if x is not label and _same_row(label, x) and x.box[0] >= label.cx), key=lambda x: x.box[0])


def _below(label: Line, lines: list[Line], rows: float = 2.6) -> list[Line]:
    reach = rows * max(label.height, 14)
    return sorted((x for x in lines if x.page == label.page and 0 < x.cy - label.cy <= reach and not _same_row(label, x)
                   and x.box[0] < label.box[2] + 60 and x.box[2] > label.box[0] - 10), key=lambda x: (x.cy, abs(x.box[0] - label.box[0])))


def _found(name: str, text: str, line: Line, weight: float) -> Found | None:
    value = normalise(name, text)
    return Found(value, round(min(0.99, line.score * weight), 4), "rules", line.page, line.box) if value else None


def _labelled(name: str, label: re.Pattern, lines: list[Line], accept, skip: re.Pattern | None = None) -> Found | None:
    """Look for the value after the label, then to its right, then below it."""
    for line in lines:
        match = label.search(line.text)
        if not match or (skip and skip.search(line.text)):
            continue
        rest = line.text[match.end():].strip(" :.-#")
        if rest and (picked := accept(rest)):
            return _found(name, picked, line, 0.99)
        for other in _right_of(line, lines)[:1] + _below(line, lines)[:1]:
            if picked := accept(other.text.strip(" :")):
                return _found(name, picked, other, 0.99)
    return None


def _accept_number(text: str) -> str | None:
    token = re.split(r"\s{2,}|\s(?=(?:date|dated)\b)", text, flags=re.I)[0].strip()
    first = token.split(" ")[0]
    return first if re.search(r"\d", first) and len(first) <= 30 and not parse_date(first) else None


def _accept_date(text: str) -> str | None:
    return text if parse_date(text) else None


def _amounts(text: str) -> list[str]:
    return [m[1] for m in _AMOUNT_TOKEN.finditer(text)]


def _row_amount(name: str, line: Line, start: int, lines: list[Line]) -> Found | None:
    for other in reversed(_right_of(line, lines)):
        tokens = _amounts(other.text)
        if tokens and "%" not in other.text.replace(tokens[-1], "", 1)[-2:]:
            return _found(name, tokens[-1], other, 0.99)
    tokens = _amounts(line.text[start:])
    return _found(name, tokens[-1], line, 0.99) if tokens else None


def _gstins(lines: list[Line]) -> list[tuple[str, Line]]:
    result = []
    for line in lines:
        labelled = bool(_GSTIN_WORDS.search(line.text))
        packed = re.sub(r"[^A-Z0-9]", "", _GSTIN_WORDS.sub(" ", line.text.upper()))
        candidate = None
        for start in range(len(packed) - 14):
            value = clean_gstin(packed[start:start + 15])
            if value and not gstin_problem(value):
                candidate = value
                break
        if candidate is None and labelled and 13 <= len(packed) <= 17 and re.search(r"\d", packed):
            candidate = packed  # Keep the wrong value, so that the GSTIN check can flag it.
        if candidate:
            result.append((candidate, line))
    return result


def _parties(lines: list[Line], out: dict[str, Found]) -> None:
    buyer_label = next((x for x in lines if _BUYER.search(x.text)), None)
    gstins = _gstins(lines)
    if buyer_label:
        rest = buyer_label.text[_BUYER.search(buyer_label.text).end():].strip(" :.-")
        if len(rest) > 3 and re.search(r"[A-Za-z]{3}", rest) and not re.search(r"(?i)gst|address", rest):
            out["buyer_name"] = _found("buyer_name", rest, buyer_label, 0.95)
        else:
            for line in _below(buyer_label, lines, 3.2):
                if re.search(r"[A-Za-z]{3}", line.text) and not _GSTIN_WORDS.search(line.text):
                    out["buyer_name"] = _found("buyer_name", re.sub(r"(?i)^(?:name|m/s\.?)\s*[:.]?\s*", "", line.text), line, 0.95)
                    break
        after = [g for g in gstins if g[1].page == buyer_label.page and g[1].cy > buyer_label.cy
                 and g[1].box[0] < buyer_label.box[2] + 250 and g[1].box[2] > buyer_label.box[0]]
        if after:
            out["buyer_gstin"] = _found("buyer_gstin", after[0][0], after[0][1], 0.99)
            gstins.remove(after[0])
    if gstins:
        out["vendor_gstin"] = _found("vendor_gstin", gstins[0][0], gstins[0][1], 0.99)
        if "buyer_gstin" not in out and len(gstins) > 1 and gstins[1][0] != gstins[0][0]:
            out["buyer_gstin"] = _found("buyer_gstin", gstins[1][0], gstins[1][1], 0.9)

    first_page = [x for x in lines if x.page == 0]
    if not first_page:
        return
    limit = min([buyer_label.cy if buyer_label and buyer_label.page == 0 else 400,
                 out["vendor_gstin"].box[1] if "vendor_gstin" in out and out["vendor_gstin"].page == 0 else 400, 400])
    names = [x for x in first_page if x.cy < max(limit, first_page[0].cy + 1) and len(re.findall(r"[A-Za-z]", x.text)) >= 4
             and not _TITLE.search(x.text) and not _NUMBER.search(x.text) and not _DATE.search(x.text)
             and not re.search(r"(?i)\b(?:phone|mobile|email|e-mail|www|state\s*code)\b|@", x.text)]
    if names:
        best = max(names, key=lambda x: x.height - 0.01 * x.cy)
        out["vendor_name"] = _found("vendor_name", best.text, best, 0.95)


def _money(lines: list[Line], out: dict[str, Found]) -> None:
    from_bottom = sorted(lines, key=lambda x: (-x.page, -x.cy))
    for name, pattern in (("taxable_amount", _TAXABLE), *_TAX.items(), ("total", _GRAND), ("total", _TOTAL)):
        if name in out:
            continue
        for line in from_bottom:
            match = pattern.search(line.text)
            if match and (found := _row_amount(name, line, match.end(), lines)):
                out[name] = found
                break


def find_items(lines: list[Line]) -> list[Item]:
    """Rebuild the item table: find its heading row, then place each text under the nearest heading."""
    for head in lines:
        if not _COLUMNS["description"].search(head.text):
            continue
        row = [head] + [x for x in lines if x is not head and _same_row(head, x)]
        heads = {}
        for line in row:
            for name, pattern in _COLUMNS.items():
                if name not in heads and pattern.search(line.text):
                    heads[name] = line
                    break
        if "amount" not in heads or len(heads) < 3:
            continue
        stop = min([x.cy for x in lines if x.page == head.page and x.cy > head.cy + head.height
                    and (_TAXABLE.search(x.text) or _GRAND.search(x.text) or _TOTAL.search(x.text) or any(p.search(x.text) for p in _TAX.values()))]
                   or [1001])
        body = [x for x in lines if x.page == head.page and head.cy + 0.6 * head.height < x.cy < stop - 4]
        names = {id(line): name for name, line in heads.items()}
        rows: list[list[Line]] = []
        for line in sorted(body, key=lambda x: x.cy):
            if rows and _same_row(rows[-1][0], line):
                rows[-1].append(line)
            else:
                rows.append([line])
        items: list[Item] = []
        for group in rows:
            cells: dict[str, str] = {}
            for line in sorted(group, key=lambda x: x.box[0]):
                near = min(row, key=lambda h: min(abs(h.box[2] - line.box[2]), abs(h.cx - line.cx), abs(h.box[0] - line.box[0])))
                name = names.get(id(near))
                if name:
                    cells[name] = f"{cells[name]} {line.text}" if name in cells else line.text
            amount, rate = parse_amount(cells.get("amount")), parse_amount(cells.get("rate"))
            quantity = re.match(r"[\d,]+(?:\.\d+)?", cells.get("quantity", ""))
            description = cells.get("description", "").strip()
            if amount is None:
                if items and description and rate is None:
                    items[-1].description = f"{items[-1].description} {description}"[:300]
                continue
            items.append(Item(description[:300], float(quantity[0].replace(",", "")) if quantity else None, rate, amount, parse_amount(cells.get("tax"))))
        if items:
            return items
    return []


def extract_with_rules(lines: list[Line]) -> Extraction:
    out: dict[str, Found | None] = {}
    _parties(lines, out)
    out["invoice_number"] = _labelled("invoice_number", _NUMBER, lines, _accept_number)
    out["invoice_date"] = _labelled("invoice_date", _DATE, lines, _accept_date, _NOT_INVOICE_DATE)
    if not out["invoice_date"]:  # No label: take the first date, with a low confidence so that a person checks it.
        line = next((x for x in lines if parse_date(x.text) and not _NOT_INVOICE_DATE.search(x.text)), None)
        out["invoice_date"] = _found("invoice_date", line.text, line, 0.75) if line else None
    out["po_number"] = _labelled("po_number", re.compile(r"(?i)^(?:p\.?o\.?|purchase order)\s*(?:no\.?|number|#|:)\s*"), lines, _accept_number)
    out["payment_terms"] = _labelled("payment_terms", re.compile(r"(?i)^(?:payment\s*(?:terms|mode|method)|terms of payment|mode of payment)\b"), lines, lambda s: s[:120] or None)
    for line in lines:
        match = re.search(r"(?i)\b(INR|USD|EUR|GBP|AED|CAD|AUD|JPY|RS)\b|[₹€£$]", line.text)
        if match:
            code = match[0].upper()
            out["currency"] = _found("currency", {"₹":"INR","RS":"INR","€":"EUR","£":"GBP","$":"USD"}.get(code,code), line, 0.75 if code=="$" else 0.99)
            break
    found = {k: v for k, v in out.items() if v}
    _money(lines, found)
    return Extraction(found, [item for page in sorted({x.page for x in lines}) for item in find_items([x for x in lines if x.page==page])], "rules")


def merge_adapter(rules: dict[str, Found], adapter: dict[str, Found]) -> dict[str, Found]:
    """Keep supported rule values. Route every new model suggestion to review."""
    from dataclasses import replace
    result = rules.copy()
    for name, suggestion in adapter.items():
        if name not in result and suggestion.confidence >= 0.80:
            result[name] = replace(suggestion, source="adapter")
    return result


def extract(lines: list[Line], images: list) -> Extraction:
    """Use the trained model when there is one. The rules fill what the model did not find."""
    from . import layoutlm

    rules = extract_with_rules(lines)
    if not layoutlm.available():
        return rules
    try:
        fields = layoutlm.extract(lines, images)
    except (ValueError, RuntimeError, OSError, KeyError, TypeError, IndexError):
        import logging
        logging.getLogger("billsahi").warning("Layout inference failed. Using field rules.")
        return rules
    if layoutlm.engine_name() == "layoutlmv3-adapter":
        return Extraction(merge_adapter(rules.fields, fields), rules.items, "layoutlmv3-adapter")
    return Extraction({**rules.fields, **fields}, rules.items, "layoutlmv3")
