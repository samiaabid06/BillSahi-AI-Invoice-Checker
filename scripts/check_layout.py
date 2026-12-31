"""Exercise actual OCR, adapter inference, API and SQL on one disposable invoice."""

from pathlib import Path
import tempfile
import os
import secrets
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        password = secrets.token_hex(14)
        os.environ.update(
            DATA_DIR=folder,
            DB_URL="",
            MODEL_DIR=str(ROOT / "models/gst-adapter"),
            JWT_SECRET=secrets.token_hex(32),
            SEED_PASSWORD=password,
            COOKIE_SECURE="false",
            REQUIRE_PO="false",
            AUTO_APPROVE="true",
            APPROVAL_LIMIT="0",
        )
        from app.main import app
        from app.database import engine
        from fastapi.testclient import TestClient

        with TestClient(app) as client:

            def login(role):
                assert client.post(
                    "/api/auth/login", json=dict(email=role + "@company.example", password=password)
                ).is_success

            login("uploader")
            doc = ROOT / "samples/01-correct.pdf"
            with doc.open("rb") as f:
                assert client.post(
                    "/api/invoices?demo=true", files={"file": (doc.name, f, "application/pdf")}
                ).is_success
            for _ in range(180):
                bill = client.get("/api/invoices").json()[0]
                if bill["status"] not in {"queued", "processing"}:
                    break
                time.sleep(1)
            assert bill["status"] in {"needs_review", "auto_approved"}, bill["status"]
            login("reviewer")
            detail = client.get(f"/api/reviews/{bill['id']}").json()
            assert detail["extractor"] == "layoutlmv3-adapter", detail["extractor"]
            assert detail["invoice_number"] == "INV-2041"
            login("admin")
            dashboard = client.get("/api/admin/dashboard").json()
            assert dashboard["extractor"] == detail["extractor"]
            assert any(b.get("scans") == 20 for b in dashboard["benchmarks"])
            print(detail["extractor"], detail["invoice_number"], detail["status"], "dashboard verified")
        engine.dispose()


if __name__ == "__main__":
    main()
