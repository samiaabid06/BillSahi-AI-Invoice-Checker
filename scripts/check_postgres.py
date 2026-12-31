"""Run with a native, user-owned PostgreSQL bin directory as the only argument."""

import os
import secrets
import subprocess
import sys
import tempfile
from pathlib import Path


def main():
    binaries = Path(sys.argv[1]).resolve()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
        folder = Path(temp)
        password = secrets.token_hex(24)
        pw = folder / "bootstrap"
        pw.write_text(password)
        cluster = folder / "cluster"
        subprocess.run(
            [
                binaries / "initdb",
                "-D",
                cluster,
                "-U",
                "testuser",
                "-A",
                "scram-sha-256",
                "--pwfile",
                pw,
                "-E",
                "UTF8",
                "--locale=C",
            ],
            check=True,
        )
        cmd = [binaries / "pg_ctl", "-D", cluster]
        subprocess.run(cmd + ["-l", folder / "pg.log", "-o", "-h 127.0.0.1 -p 55483", "-w", "start"], check=True)
        try:
            os.environ.update(
                DB_URL=f"postgresql+psycopg://testuser:{password}@127.0.0.1:55483/postgres",
                SEED_PASSWORD=secrets.token_hex(14),
                JWT_SECRET=secrets.token_hex(32),
                DATA_DIR=temp,
                COOKIE_SECURE="false",
            )
            from app.main import app
            from app.database import engine
            from fastapi.testclient import TestClient

            with TestClient(app) as client:

                def login(role):
                    assert client.post(
                        "/api/auth/login",
                        json={"email": role + "@company.example", "password": os.environ["SEED_PASSWORD"]},
                    ).is_success

                login("admin")
                assert client.post(
                    "/api/orders",
                    json=dict(
                        reference="PO-11",
                        supplier="Example",
                        gstin="27UDMZV1950J1ZW",
                        lines=[dict(description="Paper", quantity=2, rate=3000000000)],
                    ),
                ).is_success
                assert client.post(
                    "/api/orders/receipts", json=dict(reference="GR1", order_ref="PO-11", quantities=[2])
                ).is_success
                assert client.get("/api/orders").json()[0]["receipts"][0]["reference"] == "GR1"
                assert client.get("/api/admin/dashboard").is_success
                assert client.get("/api/admin/register?q=Paper").is_success
            engine.dispose()
            print("PostgreSQL smoke test passed")
        finally:
            subprocess.run(cmd + ["-m", "fast", "-w", "stop"], check=True)


if __name__ == "__main__":
    main()
