from sqlalchemy.orm import Session

from .config import get_settings
from .models import User
from .security import hash_password

SAMPLE_USERS = (("uploader@company.example", "uploader"), ("reviewer@company.example", "reviewer"), ("admin@company.example", "admin"))


def add_sample_users(db: Session) -> None:
    """Runs at every start, but only adds users to an empty database."""
    if db.query(User).first():
        return
    users = SAMPLE_USERS[-1:] if get_settings().db_url else SAMPLE_USERS
    for email, role in users:
        db.add(User(email=email, role=role, password_hash=hash_password(get_settings().seed_password)))
    db.commit()


def add_benchmarks(db:Session)->None:
    """Keep the packaged synthetic evaluations separate from operational records."""
    import json
    from .config import ROOT
    from .models import Benchmark
    for name,keys in {
        "synthetic-rules-7301-30":["bills","seed","cer","wer","line_accuracy","exact_all_fields"],
        "synthetic-amounts":["test","seed","precision","recall","f1","pr_auc"],
    }.items():
        path=ROOT/"ml"/"results"/(name+".json")
        if path.is_file():
            report=json.loads(path.read_text(encoding="utf8"))
            if report.get("source")=="synthetic":
                db.merge(Benchmark(name=name,metrics={key:report[key] for key in keys}))
    layout = ROOT / "ml" / "results" / "layout-ocr.json"
    if layout.is_file():
        report = json.loads(layout.read_text(encoding="utf8"))
        if report.get("source") == "Synthetic GST scans with RapidOCR, test layout 7":
            db.merge(Benchmark(name="layout-ocr", metrics={
                "seed":report["seed"], "scans":report["adapter"]["bills"],
                "scores":{key:report[key]["mean_f1"] for key in ("rules","adapter","hybrid")}
            }))
    db.commit()
