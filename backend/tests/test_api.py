import io

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.main import app
from app.models import AuditLog, Correction, Invoice

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 50


@pytest.mark.parametrize("role, allowed", [("uploader", {"/api/invoices"}), ("reviewer", {"/api/reviews"}),
                                           ("admin", {"/api/admin/dashboard", "/api/admin/users", "/api/admin/export.xlsx"})])
def test_each_role_opens_only_its_own_pages(login, role, allowed):
    client = login(role)
    for path in ("/api/invoices", "/api/reviews", "/api/admin/dashboard", "/api/admin/users", "/api/admin/export.xlsx"):
        assert client.get(path).status_code == (200 if path in allowed else 403), path


def test_nothing_opens_without_login():
    client = TestClient(app)
    for path in ("/api/auth/me", "/api/invoices", "/api/reviews", "/api/reviews/1/pages/0", "/api/admin/users"):
        assert client.get(path).status_code == 401


def test_other_roles_cannot_decide(login, add_bill):
    bill = add_bill(total="12,800.00")
    for role in ("uploader", "admin"):
        assert login(role).post(f"/api/reviews/{bill.id}/decision", json={"decision": "approved", "note": "ok"}).status_code == 403


def test_wrong_password_locks_after_five_attempts():
    client = TestClient(app)
    codes = [client.post("/api/auth/login", json={"email": "admin@company.example", "password": "wrong"}).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]


def test_upload_checks_the_real_file_type(login):
    client = login("uploader")
    assert client.post("/api/invoices", files={"file": ("bill.pdf", b"<html>not a pdf</html>")}).status_code == 415
    assert client.post("/api/invoices", files={"file": ("bill.png", PNG + b"0" * 2 * 1024 * 1024)}).status_code == 413
    response = client.post("/api/invoices", files={"file": ("..\\..\\evil/../bill.png", PNG)})
    assert (response.status_code, response.json()["file_name"], response.json()["status"]) == (201, "bill.png", "queued")


def test_uploader_sees_only_own_bills(login):
    admin = login("admin")
    assert admin.post("/api/admin/users", json={"email": "Second@Company.example", "password": "another-pass-1", "role": "uploader"}).status_code == 201
    login("uploader").post("/api/invoices", files={"file": ("bill.png", PNG)})
    second = TestClient(app)
    second.post("/api/auth/login", json={"email": "second@company.example", "password": "another-pass-1"})
    assert second.get("/api/invoices").json() == []


def test_correction_is_saved_and_checks_run_again(login, add_bill, db):
    bill = add_bill(total="12,800.00")
    client = login("reviewer")
    assert client.patch(f"/api/reviews/{bill.id}", json={"fields": {"total": "about ten"}}).status_code == 422
    data = client.patch(f"/api/reviews/{bill.id}", json={"fields": {"total": "11800"}}).json()
    assert data["problems"] == []
    saved = db.query(Correction).one()
    assert (saved.field, saved.old_value, saved.new_value, saved.box) == ("total", "12,800.00", "11,800.00", "[1, 2, 3, 4]")
    assert client.post(f"/api/reviews/{bill.id}/decision", json={"decision": "approved"}).status_code == 200


def test_a_reason_is_needed_and_only_one_decision_counts(login, add_bill, db):
    bill = add_bill(total="12,800.00")
    client = login("reviewer")
    url = f"/api/reviews/{bill.id}/decision"
    assert client.post(url, json={"decision": "approved"}).status_code == 422
    assert client.post(url, json={"decision": "rejected", "note": "  "}).status_code == 422
    assert client.post(url, json={"decision": "rejected", "note": "Wrong total"}).json()["status"] == "rejected"
    assert client.post(url, json={"decision": "approved", "note": "Changed my mind"}).status_code == 409
    assert db.query(AuditLog).filter_by(action="rejected").count() == 1


def test_nobody_approves_their_own_upload(login, add_bill, db):
    bill = add_bill(total="12,800.00")
    admin = login("admin")
    uploader = next(u for u in admin.get("/api/admin/users").json() if u["role"] == "uploader")
    client = login("uploader")
    admin.patch(f"/api/admin/users/{uploader['id']}", json={"role": "reviewer"})
    assert client.post(f"/api/reviews/{bill.id}/decision", json={"decision": "approved", "note": "ok"}).status_code == 403


def test_turned_off_user_is_logged_out_at_once(login):
    admin, client = login("admin"), login("uploader")
    uploader = next(u for u in admin.get("/api/admin/users").json() if u["role"] == "uploader")
    admin.patch(f"/api/admin/users/{uploader['id']}", json={"is_active": False})
    assert client.get("/api/invoices").status_code == 401


def test_new_password_ends_old_sessions(login):
    admin, client = login("admin"), login("reviewer")
    reviewer = next(u for u in admin.get("/api/admin/users").json() if u["role"] == "reviewer")
    admin.patch(f"/api/admin/users/{reviewer['id']}", json={"password": "a-new-password"})
    assert client.get("/api/reviews").status_code == 401


def test_admin_cannot_remove_own_access(login):
    admin = login("admin")
    me = admin.get("/api/auth/me").json()["id"]
    assert admin.patch(f"/api/admin/users/{me}", json={"role": "uploader"}).status_code == 409
    assert admin.patch(f"/api/admin/users/{me}", json={"is_active": False}).status_code == 409


def test_dashboard_and_excel(login, add_bill):
    add_bill()
    add_bill(invoice_number="=1+1", total="12,800.00")
    admin = login("admin")
    data = admin.get("/api/admin/dashboard").json()
    assert (data["counts"]["auto_approved"], data["counts"]["needs_review"]) == (1, 1)
    assert data["vendors"][0]["total"] == "11,800.00"
    book = load_workbook(io.BytesIO(admin.get("/api/admin/export.xlsx").content))
    sheet = book["Invoices"]
    assert sheet.max_row == 3
    assert sheet["M2"].value == 11800
    assert sheet["G3"].value == "'=1+1"  # Never a live formula.


def test_unknown_api_address(login):
    assert login("admin").get("/api/nothing").status_code == 404


def test_bill_left_open_is_queued_again(db, add_bill, monkeypatch):
    from app.services import worker as module

    bill = add_bill()
    bill.status = "processing"
    db.commit()
    fresh = module.Worker()
    monkeypatch.setattr(fresh, "_run", lambda: None)
    fresh.start()
    db.expire_all()
    assert db.get(Invoice, bill.id).status == "queued"
