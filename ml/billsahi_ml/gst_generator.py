"""Draw fictional Indian GST invoices together with their exact labels.

The bills are used for the sample files, the tests and the first training stage. All names are invented,
and the GSTINs use an impossible PAN type ("Z" as the fourth letter), so they cannot belong to anyone.
"""
import io
import random
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from app.services.formats import format_amount, gstin_check_char

FONT_DIR = Path(__file__).resolve().parents[1] / "assets" / "fonts"
FAMILIES = ("IBMPlexSans", "Lora", "RobotoMono")
STATES = {"07": "Delhi", "09": "Uttar Pradesh", "24": "Gujarat", "27": "Maharashtra", "29": "Karnataka", "33": "Tamil Nadu"}
CITIES = {"07": "New Delhi", "09": "Lucknow", "24": "Surat", "27": "Pune", "29": "Mysuru", "33": "Madurai"}
VENDOR_FIRST = ("Ashoka", "Bluepeak", "Chetan", "Deepam", "Everline", "Girnar", "Himgiri", "Indus", "Jalpari", "Kaveri",
                "Lotus", "Meridian", "Navkar", "Orchid", "Prakash", "Riverstone", "Sahyadri", "Triveni", "Urja", "Vindhya")
VENDOR_LAST = ("Traders", "Enterprises", "Stationers", "Electricals", "Packaging", "Supplies", "Industries", "Hardware",
               "Textiles", "Office Solutions", "Agencies", "Paper Mart")
STREETS = ("Market Road", "Station Road", "Industrial Area", "Gandhi Chowk", "Ring Road", "Mill Compound")
ITEMS = (("Laptop stand", 600), ("USB-C cable", 200), ("A4 paper ream", 280), ("Ball pen box", 120), ("LED bulb 9W", 95),
         ("Extension board", 450), ("Office chair", 4200), ("Steel cupboard", 9800), ("Packing tape", 45), ("Corrugated box", 32),
         ("Wireless mouse", 550), ("Keyboard", 780), ("Desk lamp", 990), ("File folder", 38), ("Whiteboard marker", 25),
         ("Printer toner", 2350), ("Ethernet cable 5m", 260), ("Wall clock", 640), ("Hand sanitiser 5L", 720), ("Cotton gloves", 18))


@dataclass
class Bill:
    vendor_name: str
    vendor_gstin: str
    buyer_name: str
    buyer_gstin: str
    invoice_number: str
    invoice_date: date
    items: list[tuple[str, int, int]]  # description, quantity, rate in rupees
    rate_percent: int = 18
    layout: int = 0
    total_override: int | None = None  # Paise. Used to plant a wrong total.

    @property
    def taxable(self) -> int:
        return sum(q * r for _, q, r in self.items) * 100

    @property
    def interstate(self) -> bool:
        return self.vendor_gstin[:2] != self.buyer_gstin[:2]

    @property
    def tax(self) -> int:
        """Total tax in paise."""
        half = round(self.taxable * self.rate_percent / 200)
        return round(self.taxable * self.rate_percent / 100) if self.interstate else 2 * half

    @property
    def total(self) -> int:
        return self.total_override if self.total_override is not None else self.taxable + self.tax

    def truth(self) -> dict[str, str]:
        values = {
            "vendor_name": self.vendor_name, "vendor_gstin": self.vendor_gstin, "buyer_name": self.buyer_name,
            "buyer_gstin": self.buyer_gstin, "invoice_number": self.invoice_number,
            "invoice_date": self.invoice_date.isoformat(), "taxable_amount": format_amount(self.taxable),
            "total": format_amount(self.total),
        }
        if self.interstate:
            values["igst"] = format_amount(self.tax)
        else:
            values["cgst"] = values["sgst"] = format_amount(self.tax // 2)
        return values


@dataclass
class Drawn:
    image: Image.Image
    bill: Bill
    # (text, (x0, y0, x1, y1) in pixels, field name or None), one entry for each piece of text
    segments: list[tuple[str, tuple[int, int, int, int], str | None]] = field(default_factory=list)


def make_gstin(state: str, rng: random.Random) -> str:
    letters = "".join(rng.choice("ABCDEFGHJKLMNPRSTUVWXY") for _ in range(4))
    first = f"{state}{letters[:3]}Z{letters[3]}{rng.randint(1000, 9999)}{rng.choice('ABCDEFGHJKLMNP')}1Z"
    return first + gstin_check_char(first)


def random_bill(rng: random.Random, layout: int | None = None) -> Bill:
    states = list(STATES)
    vendor_state = rng.choice(states)
    buyer_state = vendor_state if rng.random() < 0.6 else rng.choice(states)
    names = rng.sample(VENDOR_FIRST, 2)
    number = rng.choice(("INV-{n}", "{y}/{n}", "GST/{y}/{n}", "{p}-{n}", "{n}", "{p}{n}/{y}")).format(
        n=rng.randint(101, 9999), y=rng.choice(("25-26", "26-27", "2026")), p="".join(rng.sample("ABCDEFGHKLMNPRST", 2)))
    items = [(name, rng.randint(1, 40), max(5, round(price * rng.uniform(0.8, 1.3))))
             for name, price in rng.sample(ITEMS, rng.randint(1, 7))]
    return Bill(
        f"{names[0]} {rng.choice(VENDOR_LAST)}{rng.choice(('', '', ' Pvt Ltd'))}", make_gstin(vendor_state, rng),
        f"{names[1]} {rng.choice(VENDOR_LAST)}{rng.choice(('', ' Pvt Ltd'))}", make_gstin(buyer_state, rng),
        number, date(2026, 1, 1) + timedelta(days=rng.randint(0, 330)), items,
        rng.choice((5, 12, 18, 18, 18, 28)), rng.randrange(LAYOUTS) if layout is None else layout)


LAYOUTS = 8
_STYLE = (  # font, accent colour, number label, date label, date format, buyer label, taxable label, total label
    ("IBMPlexSans", "#1f3f66", "Invoice No:", "Date:", "%d %b %Y", "Bill To", "Taxable Value", "Total"),
    ("Lora", "#222222", "Invoice Number", "Invoice Date", "%d/%m/%Y", "Buyer", "Taxable Amount", "Grand Total"),
    ("RobotoMono", "#222222", "Bill No.", "Dated", "%d-%m-%Y", "Billed To", "Sub Total", "Total Amount"),
    ("IBMPlexSans", "#7a2e1d", "Invoice #", "Invoice Date:", "%d-%b-%Y", "Customer", "Taxable Value", "Invoice Total"),
    ("Lora", "#25543c", "Inv No:", "Date:", "%d.%m.%Y", "Bill To", "Total Before Tax", "Total After Tax"),
    ("IBMPlexSans", "#222222", "Tax Invoice No.", "Dated", "%d-%b-%y", "Buyer (Bill to)", "Taxable Value", "Grand Total"),
    ("RobotoMono", "#1f3f66", "Invoice No", "Date", "%d/%m/%Y", "Consignee", "Sub-Total", "Amount Payable"),
    ("Lora", "#3b2a57", "Invoice No.", "Date of Issue", "%d %B %Y", "Billed To", "Taxable Amount", "Net Payable"),
)


def draw(bill: Bill, seed: int = 0) -> Drawn:
    rng = random.Random(seed)
    family, accent, number_label, date_label, date_format, buyer_label, taxable_label, total_label = _STYLE[bill.layout]
    width, height, margin = 1240, 1754, 80
    image = Image.new("RGB", (width, height), "white")
    pen = ImageDraw.Draw(image)
    drawn = Drawn(image, bill)
    fonts: dict = {}

    def font(size: int, bold: bool = False):
        key = (size, bold)
        if key not in fonts:
            fonts[key] = ImageFont.truetype(str(FONT_DIR / f"{family}-{'Bold' if bold else 'Regular'}.ttf"), size)
        return fonts[key]

    def put(x: float, y: float, text: str, label: str | None = None, size: int = 24, bold: bool = False,
            right: bool = False, color: str = "#1b1b1b") -> int:
        f = font(size, bold)
        if right:
            x -= pen.textlength(text, font=f)
        pen.text((x, y), text, font=f, fill=color)
        drawn.segments.append((text, tuple(map(int, pen.textbbox((x, y), text, font=f))), label))
        return int(x + pen.textlength(text, font=f))

    def pair(x: float, y: float, name: str, value: str, label: str, value_x: float | None = None) -> None:
        end = put(x, y, name, color="#444444")
        put(value_x if value_x is not None else end + 12, y, value, label)

    vendor_state, buyer_state = bill.vendor_gstin[:2], bill.buyer_gstin[:2]
    right_side = bill.layout in (0, 3, 4, 7)
    y = margin
    if bill.layout in (1, 5):
        put((width - pen.textlength("TAX INVOICE", font=font(30, True))) / 2, y, "TAX INVOICE", size=30, bold=True)
        y += 60
    if bill.layout in (3, 6):
        pen.rectangle((0, 0, width, 24), fill=accent)
    put(margin, y, bill.vendor_name, "vendor_name", 40, True, color=accent)
    if bill.layout not in (1, 5):
        put(width - margin, y + 6, rng.choice(("Tax Invoice", "TAX INVOICE")), size=28, bold=True, right=True)
    put(margin, y + 60, f"{rng.randint(2, 180)} {rng.choice(STREETS)}, {CITIES[vendor_state]}, {STATES[vendor_state]}", color="#444444")
    pair(margin, y + 96, rng.choice(("GSTIN:", "GSTIN")), bill.vendor_gstin, "vendor_gstin")
    shown_date = bill.invoice_date.strftime(date_format)
    if right_side:
        pair(760, y + 60, number_label, bill.invoice_number, "invoice_number", 980)
        pair(760, y + 96, date_label, shown_date, "invoice_date", 980)
        y += 170
    else:
        y += 160
        pen.line((margin, y - 12, width - margin, y - 12), fill="#999999", width=2)
        pair(margin, y, number_label, bill.invoice_number, "invoice_number")
        pair(760, y, date_label, shown_date, "invoice_date")
        y += 66
    put(margin, y, buyer_label, bold=True, color=accent)
    put(margin, y + 36, bill.buyer_name, "buyer_name")
    put(margin, y + 72, f"{rng.randint(2, 180)} {rng.choice(STREETS)}, {CITIES[buyer_state]}, {STATES[buyer_state]}", color="#444444")
    pair(margin, y + 108, "GSTIN:", bill.buyer_gstin, "buyer_gstin")
    y += 180

    columns = (margin + 12, 760, 930, width - margin - 12)
    grid = bill.layout in (1, 5, 6)
    pen.rectangle((margin, y, width - margin, y + 46), fill=accent if bill.layout in (0, 3, 7) else "#eeeeee")
    head_color = "white" if bill.layout in (0, 3, 7) else "#1b1b1b"
    heads = rng.choice((("Description", "Qty", "Rate", "Amount"), ("Item", "Qty", "Rate", "Amount"), ("Particulars", "Quantity", "Price", "Amount")))
    put(columns[0], y + 8, heads[0], bold=True, color=head_color)
    for x, name in zip(columns[1:], heads[1:]):
        put(x, y + 8, name, bold=True, right=True, color=head_color)
    top = y
    y += 46
    for name, quantity, rate in bill.items:
        put(columns[0], y + 10, name)
        put(columns[1], y + 10, str(quantity), right=True)
        put(columns[2], y + 10, format_amount(rate * 100), right=True)
        put(columns[3], y + 10, format_amount(quantity * rate * 100), right=True)
        y += 50
        pen.line((margin, y, width - margin, y), fill="#bbbbbb", width=1)
    if grid:
        pen.rectangle((margin, top, width - margin, y), outline="#555555", width=2)
        for x in (620, 790, 950):
            pen.line((x, top, x, y), fill="#555555", width=1)
    y += 26

    half = f"{bill.rate_percent / 2:g}%"
    rows = [(taxable_label, bill.taxable, "taxable_amount")]
    if bill.interstate:
        rows.append((f"IGST {bill.rate_percent}%", bill.tax, "igst"))
    else:
        rows += [(f"CGST {half}", bill.tax // 2, "cgst"), (f"SGST {half}", bill.tax // 2, "sgst")]
    left = 600 if family == "RobotoMono" else 700  # This font is wide, so its labels need more room.
    for name, amount, label in rows:
        put(left, y, name)
        put(columns[3], y, format_amount(amount), label, right=True)
        y += 42
    pen.line((left, y, width - margin, y), fill="#1b1b1b", width=2)
    put(left, y + 12, total_label, size=28, bold=True)
    put(columns[3], y + 12, rng.choice(("", "Rs. ")) + format_amount(bill.total), "total", 28, True, right=True)
    y += 110
    put(margin, y, rng.choice(("Goods once sold will not be taken back.", "Payment due within 30 days.", "Thank you for your business.")), size=20, color="#555555")
    put(width - margin, y + 90, "Authorised Signatory", size=20, right=True, color="#555555")
    return drawn


def scan(image: Image.Image, seed: int = 0, strength: float = 1.0, turn: bool = True) -> Image.Image:
    """Make a clean bill look like a phone photo or an office scan. Use turn=False to keep the label positions."""
    rng = random.Random(seed)
    noise = np.random.default_rng(seed)
    if turn:
        image = image.rotate(rng.uniform(-2.2, 2.2) * strength, expand=True, fillcolor=(236, 236, 232), resample=Image.Resampling.BICUBIC)
    pixels = np.asarray(image, dtype=np.float32)
    shade = np.linspace(1.0, 1 - 0.12 * strength, pixels.shape[1])[None, :, None]
    pixels = pixels * shade + noise.normal(0, 6 * strength, pixels.shape)
    image = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6 * strength))
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=int(88 - 25 * min(1.0, strength)))
    return Image.open(io.BytesIO(buffer.getvalue())).convert("RGB")


def with_total(bill: Bill, total_paise: int) -> Bill:
    return replace(bill, total_override=total_paise)
