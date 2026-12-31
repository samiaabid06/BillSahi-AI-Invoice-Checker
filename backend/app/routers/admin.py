"""Dashboard, exports and users, for the admin role."""
from collections import Counter

from fastapi import Query, APIRouter, Depends, HTTPException, Response
from sqlalchemy import func
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AuditLog, Benchmark, Flag, Invoice, User, Vendor
from ..schemas import UserChange, UserIn, UserOut, invoice_row
from ..security import hash_password, require
from ..services import layoutlm
from ..services.analytics import insights
from ..services.checks import FLAG_LABELS
from ..services.exports import workbook
from ..services.formats import format_amount

router = APIRouter(prefix="/api/admin", tags=["Admin"], dependencies=[Depends(require("admin"))])


@router.get("/dashboard")
def dashboard(db: Session = Depends(get_db)):
    counts = dict(db.query(Invoice.status, func.count()).group_by(Invoice.status).all())
    flags = Counter()
    for kind, _ in db.query(Flag.type, Flag.invoice_id).distinct():
        flags[kind] += 1
    vendors = (db.query(Vendor.name, func.sum(Invoice.total), func.count()).join(Invoice, Invoice.vendor_id == Vendor.id)
               .filter(Invoice.status.in_(("approved", "auto_approved"))).filter((Invoice.currency=="INR") | Invoice.currency.is_(None)).group_by(Vendor.id).order_by(func.sum(Invoice.total).desc()).limit(6))
    waiting = db.query(Invoice).filter(Invoice.status == "needs_review").order_by(Invoice.id).limit(6)
    speed = db.query(func.avg(Invoice.processing_ms)).scalar()
    return {
        **insights(db),
        "benchmarks":[r.metrics for r in db.query(Benchmark).order_by(Benchmark.name)],
        "counts": {s: counts.get(s, 0) for s in ("queued", "processing", "auto_approved", "needs_review", "approved", "rejected", "failed")},
        "flags": [{"label": FLAG_LABELS[k], "count": n} for k, n in flags.most_common()],
        "vendors": [{"name": name, "rupees": (total or 0) / 100, "total": format_amount(total or 0), "bills": bills} for name, total, bills in vendors],
        "waiting": [invoice_row(x).model_dump(mode="json") for x in waiting],
        "average_seconds": round(speed / 1000, 1) if speed else None,
        "extractor": "layoutlmv3" if layoutlm.available() else "rules",
    }


@router.get("/export.xlsx")
def export(user: User = Depends(require("admin")), db: Session = Depends(get_db)):
    data = workbook(db)
    db.add(AuditLog(user_id=user.id, action="exported"))
    db.commit()
    return Response(data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="billsahi-invoices.xlsx"', "Cache-Control": "no-store"})


@router.get("/users", response_model=list[UserOut])
def users(db: Session = Depends(get_db)):
    return db.query(User).order_by(User.id).all()


@router.post("/users", response_model=UserOut, status_code=201)
def add_user(data: UserIn, admin: User = Depends(require("admin")), db: Session = Depends(get_db)):
    if db.query(User).filter(User.email == data.email).first():
        raise HTTPException(409, "An account with this email already exists.")
    user = User(email=data.email, password_hash=hash_password(data.password), role=data.role)
    db.add(user)
    db.add(AuditLog(user_id=admin.id, action="user_added", detail=f"{data.email} as {data.role}"))
    db.commit()
    return user


@router.patch("/users/{user_id}", response_model=UserOut)
def change_user(user_id: int, data: UserChange, admin: User = Depends(require("admin")), db: Session = Depends(get_db)):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(404, "This user was not found.")
    if user.id == admin.id and (data.role not in (None, "admin") or data.is_active is False):
        raise HTTPException(409, "You cannot remove your own admin access. Ask another admin.")
    changes = []
    if data.role and data.role != user.role:
        changes.append(f"role {user.role} to {data.role}")
        user.role = data.role
    if data.is_active is not None and data.is_active != user.is_active:
        changes.append("turned on" if data.is_active else "turned off")
        user.is_active = data.is_active
    if data.password:
        changes.append("new password")
        user.password_hash = hash_password(data.password)
        user.token_version += 1
    if changes:
        db.add(AuditLog(user_id=admin.id, action="user_changed", detail=f"{user.email}: {', '.join(changes)}"))
    db.commit()
    return user


@router.get("/register")
def register(q:str=Query("",max_length=100),status:str="",sort:str="newest",page:int=Query(1,ge=1,le=1000000),db:Session=Depends(get_db)):
    rows=db.query(Invoice).outerjoin(Vendor)
    if status:
        rows=rows.filter(Invoice.status==status)
    if q.strip():
        rows=rows.filter(Vendor.name.icontains(q.strip(),autoescape=True)|Invoice.invoice_number.icontains(q.strip(),autoescape=True)|Invoice.original_name.icontains(q.strip(),autoescape=True))
    order={"amount":Invoice.total.desc().nullslast(),"oldest":Invoice.id.asc(),"vendor":Vendor.name.asc()}.get(sort,Invoice.id.desc())
    return {"count":rows.count(),"rows":[invoice_row(x) for x in rows.order_by(order,Invoice.id.desc()).offset((page-1)*10).limit(10)]}

@router.get("/export.csv")
def csv_export(user:User=Depends(require("admin")),db:Session=Depends(get_db)):
    import csv,io
    from ..services.exports import _safe
    output=io.StringIO(newline="")
    writer=csv.writer(output)
    writer.writerow(["ID","Vendor","Invoice","Currency","Total","Status","Risk","Flags","PO","Demo"])
    for invoice in db.query(Invoice).order_by(Invoice.id):
        row=invoice_row(invoice)
        writer.writerow([row.id,_safe(row.vendor),_safe(row.invoice_number),row.currency,_safe(row.total),row.status,row.risk,", ".join(row.flags),_safe(row.po_ref),row.demo])
    db.add(AuditLog(user_id=user.id,action="csv_exported"))
    db.commit()
    return Response(output.getvalue().encode("utf-8-sig"),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=invoices.csv"})
