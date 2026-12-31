import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "ml")]
_folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
os.environ.update(DB_URL="", AUTO_APPROVE="true", REQUIRE_PO="false", APPROVAL_LIMIT="0", RISK_WEIGHTS="{}", DATA_DIR=_folder.name, JWT_SECRET="test-" + "x" * 40, SEED_PASSWORD="test-password-1", MODEL_DIR=str(Path(_folder.name) / "no-model"),
                  COOKIE_SECURE="false", CONFIDENCE_THRESHOLD="0.8", MAX_UPLOAD_MB="2")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import security  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import ExtractedField, Invoice, User  # noqa: E402
from app.seed import add_sample_users  # noqa: E402
from app.services import pipeline  # noqa: E402
from app.services.extraction import FIELD_NAMES, Item  # noqa: E402

GOOD = {"vendor_name": "Lotus Paper Mart", "vendor_gstin": "27UDMZV1950J1ZW", "buyer_name": "Meridian Office", "buyer_gstin": "27LENZX1791B1ZA",
        "invoice_number": "INV-1", "invoice_date": "2026-11-10", "taxable_amount": "10,000.00", "cgst": "900.00", "sgst": "900.00", "total": "11,800.00"}
ITEMS = [Item("Laptop stand", 10, 60000, 600000), Item("USB-C cable", 20, 20000, 400000)]


@pytest.fixture(autouse=True)
def clean_database():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    security._failures.clear()
    with SessionLocal() as db:
        add_sample_users(db)


@pytest.fixture
def db():
    with SessionLocal() as session:
        yield session


@pytest.fixture
def login():
    """login("reviewer") gives a browser session for that role."""

    def make(role: str) -> TestClient:
        client = TestClient(app)
        response = client.post("/api/auth/login", json={"email": f"{role}@company.example", "password": "test-password-1"})
        assert response.status_code == 200
        return client

    return make


@pytest.fixture
def add_bill(db):
    """Save a bill as if it was just extracted, then run the real checks and decision."""

    def make(items=ITEMS, confidence=0.95, sha=None, text=None, **changes) -> Invoice:
        values = {**GOOD, **changes}
        invoice = Invoice(uploader_id=db.query(User).filter_by(role="uploader").one().id, original_name="bill.png", stored_name="x.png",
                          sha256=sha or os.urandom(8).hex(), page_count=1, extractor="rules", text=text or os.urandom(20).hex())
        db.add(invoice)
        db.flush()
        for name in FIELD_NAMES:
            invoice.fields.append(ExtractedField(name=name, value=values.get(name), confidence=confidence if values.get(name) else 0, source="rules",
                                                 page=0, x0=1, y0=2, x1=3, y1=4))
        pipeline.set_items(invoice, items)
        invoice.status = "needs_review" if pipeline.refresh(db, invoice) else "auto_approved"
        db.commit()
        return invoice

    return make
