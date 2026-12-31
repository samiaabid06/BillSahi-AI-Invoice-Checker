"""Forward-only startup upgrades for the single-worker deployment."""

from sqlalchemy import Engine, inspect
from .database import Base
from .models import Invoice


def migrate(engine: Engine) -> None:
    with engine.begin() as conn:
        Base.metadata.create_all(conn)
        conn.exec_driver_sql("CREATE TABLE IF NOT EXISTS schema_versions (version INTEGER PRIMARY KEY)")
        if conn.exec_driver_sql("SELECT version FROM schema_versions WHERE version=1").first():
            return
        for table, columns in {
            "invoices": {
                "ocr_mean": "FLOAT",
                "quality_issue": "TEXT",
                "currency": "VARCHAR(10)",
                "po_ref": "VARCHAR(60)",
                "demo": "BOOLEAN NOT NULL DEFAULT FALSE",
            },
            "line_items": {"tax": "BIGINT"},
        }.items():
            existing = {col["name"] for col in inspect(conn).get_columns(table)}
            for name, kind in columns.items():
                if name not in existing:
                    conn.exec_driver_sql(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
        for index in Invoice.__table__.indexes:
            index.create(conn, checkfirst=True)
        conn.exec_driver_sql("INSERT INTO schema_versions VALUES (1)")
