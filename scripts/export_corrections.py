"""Save reviewer corrections as training data in data/corrections.jsonl.

Run it from the project folder:  .venv\\Scripts\\python scripts\\export_corrections.py
Nothing is trained automatically. Check the file before you use it.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import get_settings  # noqa: E402
from app.database import Base, SessionLocal, engine  # noqa: E402
from app.services.exports import corrections_jsonl  # noqa: E402

Base.metadata.create_all(engine)
with SessionLocal() as db:
    text = corrections_jsonl(db)
path = get_settings().data_dir / "corrections.jsonl"
path.write_text(text, encoding="utf-8")
print(f"{text.count(chr(10))} corrections were saved in {path}")
