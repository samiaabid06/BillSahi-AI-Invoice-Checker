"""Tests for the optional LayoutLMv3 integration without downloading a backbone."""

from app.services.extraction import Found, merge_adapter
from app.services import pipeline, layoutlm
from app.config import get_settings


def test_model_can_only_supply_missing_confident_fields():
    original = Found("100", 0.91, "rules", 0, (0, 0, 1, 1))
    extra = Found("200", 0.93, "model", 0, (0, 0, 1, 1))
    weak = Found("300", 0.4, "model", 0, (0, 0, 1, 1))
    merged = merge_adapter({"total": original}, {"total": extra, "cgst": extra, "igst": weak})
    assert merged["total"] is original
    assert merged["cgst"].source == "adapter" and merged["cgst"].confidence == 0.93
    assert "igst" not in merged and extra.source == "model"


def test_model_suggestion_requires_confirmation(db, add_bill, login):
    invoice = add_bill()
    field = next(f for f in invoice.fields if f.name == "invoice_number")
    field.source = "adapter"
    assert "model_suggestion" in {f.type for f in pipeline.refresh(db, invoice)}
    invoice.status = "needs_review"
    db.commit()
    reviewer = login("reviewer")
    url = f"/api/reviews/{invoice.id}"
    assert reviewer.post(url + "/decision", json={"decision": "approved"}).status_code == 422
    result = reviewer.patch(url, json={"fields": {"invoice_number": field.value}})
    assert result.status_code == 200 and result.json()["problems"] == []


def test_missing_weights_leave_ocr_enabled(tmp_path, monkeypatch):
    monkeypatch.setattr(get_settings(), "model_dir", tmp_path)
    monkeypatch.setattr(layoutlm, "_state", {})
    assert not layoutlm.available()
