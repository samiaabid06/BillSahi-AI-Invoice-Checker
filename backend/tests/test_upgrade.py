import pytest
from sqlalchemy import create_engine, inspect
from app.config import ROOT, get_settings
from app.migrations import migrate
from app.services.extraction import extract_with_rules
from app.services.ocr import Line
from app.services.risk import anomaly, similarity, score
from app.services.checks import Problem
from app.models import Invoice
from app.database import SessionLocal

ORDER = dict(
    reference="PO-123",
    supplier="Lotus Paper Mart",
    gstin="27UDMZV1950J1ZW",
    lines=[
        dict(description="Laptop stand", quantity=10, rate=60000),
        dict(description="USB-C cable", quantity=20, rate=20000),
    ],
)


def test_order_flow(login, add_bill, db):
    admin = login("admin")
    reviewer = login("reviewer")
    assert reviewer.post("/api/orders", json=ORDER).status_code == 403
    assert (
        admin.post(
            "/api/admin/users",
            json=dict(email="accountant@company.example", role="accountant", password="test-password-1"),
        ).status_code
        == 201
    )
    buyer = login("accountant")
    assert buyer.get("/api/admin/dashboard").status_code == 403
    assert buyer.post("/api/orders", json=ORDER).status_code == 201
    assert buyer.post("/api/orders", json=ORDER).status_code == 409
    bill = add_bill(total="12,800")
    url = f"/api/reviews/{bill.id}"
    result = reviewer.patch(url, json={"fields": {"po_number": "po-123", "total": "11800"}}).json()
    assert {p["type"] for p in result["problems"]} == {"quantity"}

    def deliver(ref, qty):
        return buyer.post("/api/orders/receipts", json=dict(order_ref="PO-123", reference=ref, quantities=qty))

    assert deliver("D1", [5, 20]).status_code == 201
    assert deliver("D2", [6, 0]).status_code == 422
    assert deliver("D2", [5, 0]).status_code == 201
    assert len(buyer.get("/api/orders").json()[0]["receipts"]) == 2
    assert reviewer.get(url).json()["risk"] == 0
    assert reviewer.post(url + "/decision", json={"decision": "approved"}).status_code == 200
    assert reviewer.get(url).json()["history"][-1]["action"] == "approved"
    with SessionLocal() as fresh:
        assert fresh.get(Invoice, bill.id).status == "approved"


def test_price_supplier_and_policy(login, add_bill, monkeypatch):
    monkeypatch.setattr(get_settings(), "require_po", True)
    monkeypatch.setattr(get_settings(), "approval_limit", 100)
    bill = add_bill()
    assert {x.type for x in bill.flags} == {"policy", "order"}
    payload = {**ORDER, "supplier": "Other", "lines": [dict(ORDER["lines"][0], rate=1)]}
    assert login("admin").post("/api/orders", json=payload).status_code == 201
    data = login("reviewer").patch(f"/api/reviews/{bill.id}", json={"fields": {"po_number": "PO-123"}}).json()
    assert {"supplier", "price", "quantity"} <= {p["type"] for p in data["problems"]}
    assert data["risk"] == 100 and data["level"] == "High"


def test_metrics(login, add_bill):
    add_bill()
    add_bill()
    client = login("admin")
    data = client.get("/api/admin/dashboard").json()
    assert data["exposure"] == 11800 and data["duplicates"] == 1
    assert data["distribution"] == {"High": 1, "Low": 1}
    assert client.get("/api/admin/register?q=lotus&status=needs_review").json()["count"] == 1
    assert client.get("/api/admin/register?page=2").json()["rows"] == []
    assert "INV-1" in client.get("/api/admin/export.csv").text


def test_migrate_legacy(tmp_path):
    db = create_engine(f"sqlite:///{tmp_path}/old.db")
    with db.begin() as c:
        c.exec_driver_sql(
            "CREATE TABLE invoices(id INTEGER PRIMARY KEY, status TEXT, uploader_id INTEGER, sha256 TEXT,vendor_id INTEGER,number_key TEXT,created_at TEXT)"
        )
        c.exec_driver_sql("INSERT INTO invoices(id) VALUES(1)")
        c.exec_driver_sql("CREATE TABLE line_items(id INTEGER PRIMARY KEY)")
    migrate(db)
    migrate(db)
    assert "receipts" in inspect(db).get_table_names()
    with db.connect() as c:
        assert c.exec_driver_sql("SELECT demo FROM invoices WHERE id=1").scalar() == 0
    db.dispose()


def test_terms_tax():
    rows = [
        Line(t, 0.99, (0, i * 50, 200, i * 50 + 20))
        for i, t in enumerate(["PO No: PO-123", "Payment terms: Net 30", "INR"])
    ]
    for y, values in [(300, ["Item", "Qty", "Rate", "Tax", "Amount"]), (340, ["Paper", "2", "100", "36", "200"])]:
        rows.extend(Line(t, 0.99, (x * 180, y, x * 180 + 90, y + 20)) for x, t in enumerate(values))
    result = extract_with_rules(rows)
    assert result.items[0].tax == 3600
    assert [result.fields[k].value for k in ["currency", "payment_terms", "po_number"]] == ["INR", "Net 30", "PO-123"]


def test_risk(add_bill, monkeypatch):
    assert anomaly([1, 2], 50) is None
    assert anomaly(list(range(100, 200)), 1000) > anomaly(list(range(100, 200)), 150)
    monkeypatch.setattr(get_settings(), "risk_weights", {"duplicate": 45})
    assert score([Problem("duplicate", "")] * 2) == 45
    assert "conflict" in [x.type for x in add_bill(text="Grand Total 150\nGrand Total 200").flags]


@pytest.mark.skipif(not (ROOT / "models/minilm/model_quint8_avx2.onnx").exists(), reason="optional MiniLM")
def test_minilm():
    assert similarity("office chair", "chair for the office") > 0.8


def test_auto_policy_and_invalid_request(login, add_bill, monkeypatch):
    monkeypatch.setattr(get_settings(), "auto_approve", False)
    assert add_bill().status == "needs_review"
    assert login("uploader").post("/api/invoices", headers={"sec-fetch-site": "cross-site"}).status_code == 403


def test_supervised_eval_guard():
    from evaluate_amounts import evaluate

    with pytest.raises(ValueError, match="prior approved"):
        evaluate(
            [
                dict(vendor="a", sequence=1, paise=100, label=1, split="test"),
                dict(vendor="a", sequence=2, paise=100, label=0, split="train"),
            ]
        )


def test_semantic_flag(add_bill, monkeypatch):
    from app.services import checks

    add_bill(text="Folding chair for an office")
    monkeypatch.setattr(checks, "similarity", lambda a, b: 0.91)
    bill = add_bill(text="business seating with collapsible frame", invoice_number="B-19")
    assert "semantic" in [x.type for x in bill.flags]
