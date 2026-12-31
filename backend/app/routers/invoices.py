"""Uploading, for the uploader role."""
import hashlib
import uuid

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from sqlalchemy.orm import Session

from ..config import get_settings
from ..database import get_db
from ..models import AuditLog, Invoice, User
from ..schemas import InvoiceRow, invoice_row
from ..security import require
from ..services.images import detect_type
from ..services.worker import worker

router = APIRouter(prefix="/api/invoices", tags=["Upload"])


@router.post("", response_model=InvoiceRow, status_code=201)
def upload(file: UploadFile, demo: bool = False, user: User = Depends(require("uploader")), db: Session = Depends(get_db)):
    settings = get_settings()
    data = file.file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"This file is larger than {settings.max_upload_mb} MB. Upload a smaller file.")
    kind = detect_type(data)
    if kind is None:
        raise HTTPException(415, "This file is not a PDF, JPG or PNG.")
    stored = f"{uuid.uuid4().hex}.{kind}"  # The user's file name is never used on the disk.
    (settings.upload_dir / stored).write_bytes(data)
    name = (file.filename or f"bill.{kind}").replace("\\", "/").split("/")[-1][:255]
    invoice = Invoice(demo=demo, uploader_id=user.id, original_name=name, stored_name=stored, sha256=hashlib.sha256(data).hexdigest())
    db.add(invoice)
    db.flush()
    db.add(AuditLog(user_id=user.id, invoice_id=invoice.id, action="uploaded", detail=name))
    db.commit()
    worker.wake()
    return invoice_row(invoice)


@router.get("", response_model=list[InvoiceRow])
def my_uploads(user: User = Depends(require("uploader")), db: Session = Depends(get_db)):
    """The newest 50 bills of this uploader. Other people's bills are never included."""
    rows = db.query(Invoice).filter(Invoice.uploader_id == user.id).order_by(Invoice.id.desc()).limit(50)
    return [invoice_row(x) for x in rows]
