"""Create the sample invoices in the samples folder. Every company, GSTIN and amount is invented."""
import random
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "ml")]

from PIL import ImageFilter  # noqa: E402

from billsahi_ml.gst_generator import Bill, draw, make_gstin, scan  # noqa: E402


def main(folder: Path = ROOT / "samples") -> None:
    rng = random.Random(7)
    office = ("Meridian Office Solutions", make_gstin("27", rng))
    lotus = ("Lotus Paper Mart", make_gstin("27", rng))
    girnar = ("Girnar Electricals Pvt Ltd", make_gstin("24", rng))
    kaveri = ("Kaveri Packaging", make_gstin("27", rng))
    history = folder / "vendor-history"
    history.mkdir(parents=True, exist_ok=True)

    correct = Bill(*lotus, *office, "INV-2041", date(2026, 11, 10), [("Laptop stand", 10, 600), ("USB-C cable", 20, 200)], 18, 0)
    draw(correct, 1).image.save(folder / "01-correct.pdf", resolution=150)
    scan(draw(correct, 1).image, 5, 0.9).save(folder / "02-duplicate-photo.jpg", quality=85)

    other_state = Bill(*girnar, *office, "GST/26-27/318", date(2026, 11, 14), [("LED bulb 9W", 40, 95), ("Extension board", 12, 450)], 18, 3)
    draw(other_state, 2).image.save(folder / "03-correct-igst.png")

    wrong = Bill(*lotus, *office, "INV-2057", date(2026, 11, 18), [("A4 paper ream", 25, 280), ("File folder", 50, 38)], 12, 1)
    draw(replace(wrong, total_override=wrong.total + 100000), 3).image.save(folder / "04-wrong-total.pdf", resolution=150)

    gstin = girnar[1][:7] + str((int(girnar[1][7]) + 1) % 10) + girnar[1][8:]
    draw(replace(other_state, vendor_name="Urja Hardware", vendor_gstin=gstin, invoice_number="UH-77", layout=4), 4).image.save(folder / "05-wrong-gstin.png")

    blurred = draw(replace(correct, invoice_number="INV-2099"), 6).image.resize((310, 438)).filter(ImageFilter.GaussianBlur(4))
    blurred.save(folder / "06-unreadable.jpg", quality=60)

    for i, boxes in enumerate((210, 180, 240, 200, 225)):
        bill = Bill(*kaveri, *office, f"KP-{901 + i}", date(2026, 6 + i, 5), [("Corrugated box", boxes, 32), ("Packing tape", 30, 45)], 18, 7)
        draw(bill, 20 + i).image.save(history / f"kaveri-{901 + i}.png")
    unusual = Bill(*kaveri, *office, "KP-907", date(2026, 11, 20), [("Corrugated box", 1900, 32), ("Packing tape", 30, 45)], 18, 7)
    draw(unusual, 30).image.save(folder / "07-unusual-amount.png")
    print("Sample invoices are in", folder)


if __name__ == "__main__":
    main()
