"""These tests read the real sample files with the real OCR models."""
from pathlib import Path

from app.models import Invoice, User
from app.services.worker import run_next

SAMPLES = Path(__file__).resolve().parents[2] / "samples"


def process(db, *names) -> list[Invoice]:
    from app.config import get_settings

    uploader = db.query(User).filter_by(role="uploader").one().id
    for name in names:
        data = (SAMPLES / name).read_bytes()
        stored = name.replace("/", "-")
        (get_settings().upload_dir / stored).write_bytes(data)
        db.add(Invoice(uploader_id=uploader, original_name=name, stored_name=stored, sha256=name))
    db.commit()
    while run_next():
        pass
    db.expire_all()
    return db.query(Invoice).order_by(Invoice.id).all()


def test_samples_from_file_to_decision(db):
    correct, duplicate, igst, total, gstin, unreadable = process(
        db, "01-correct.pdf", "02-duplicate-photo.jpg", "03-correct-igst.png", "04-wrong-total.pdf", "05-wrong-gstin.png", "06-unreadable.jpg")
    values = {f.name: f.value for f in correct.fields}
    assert correct.status == "auto_approved"
    assert values["vendor_name"] == "Lotus Paper Mart" and values["invoice_number"] == "INV-2041"
    assert values["invoice_date"] == "2026-11-10" and values["total"] == "11,800.00"
    assert [(x.description, x.quantity, x.amount) for x in correct.items] == [("Laptop stand", 10, 600000), ("USB-C cable", 20, 400000)]
    assert igst.status == "auto_approved"
    assert [f.type for f in duplicate.flags] == ["duplicate"]
    assert [f.type for f in total.flags] == ["total_mismatch"]
    assert [f.type for f in gstin.flags] == ["gstin_invalid"]
    assert unreadable.status == "failed" and "clear" in unreadable.error


def test_one_broken_file_does_not_stop_the_next(db, tmp_path):
    from app.config import get_settings

    (get_settings().upload_dir / "broken.pdf").write_bytes(b"%PDF-1.7 broken")
    db.add(Invoice(uploader_id=1, original_name="broken.pdf", stored_name="broken.pdf", sha256="broken"))
    db.commit()
    broken, good = process(db, "01-correct.pdf")
    assert broken.status == "failed" and "damaged" in broken.error
    assert good.status == "auto_approved"
