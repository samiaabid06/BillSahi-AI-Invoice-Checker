"""One background thread that processes the waiting bills, one at a time."""
import logging
import threading

from sqlalchemy import update

from ..database import SessionLocal
from ..models import AuditLog, Invoice
from .images import UnreadableFile
from .pipeline import process

log = logging.getLogger("billsahi")
MAX_ATTEMPTS = 2


class Worker:
    def __init__(self) -> None:
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop.clear()
        with SessionLocal() as db:  # Bills that were in progress when the app closed are processed again.
            db.execute(update(Invoice).where(Invoice.status == "processing").values(status="queued", step=None))
            db.commit()
        self._thread = threading.Thread(target=self._run, name="invoice-worker", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._thread:
            self._thread.join(timeout=20)

    def wake(self) -> None:
        self._wake.set()

    def _run(self) -> None:
        while not self._stop.is_set():
            self._wake.clear()
            try:
                busy = run_next()
            except Exception:
                log.error("The worker could not take the next bill. It tries again.")
                busy = False
            if not busy:
                self._wake.wait(timeout=5)


def run_next() -> bool:
    """Process the oldest waiting bill. One bad bill never stops the others."""
    with SessionLocal() as db:
        invoice = db.query(Invoice).filter(Invoice.status == "queued").order_by(Invoice.id).first()
        if invoice is None:
            return False
        invoice.status = "processing"
        invoice.attempts += 1
        db.commit()
        invoice_id, attempts = invoice.id, invoice.attempts
        try:
            if attempts > MAX_ATTEMPTS:  # The app closed twice while reading this bill.
                raise UnreadableFile("This bill could not be processed. Upload a smaller or clearer file.")
            process(db, invoice)
        except UnreadableFile as error:
            _fail(db, invoice_id, str(error))
        except Exception:
            log.error("Bill %s could not be processed.", invoice_id)
            _fail(db, invoice_id, "Something went wrong while reading this bill. Upload it again. If it fails again, tell your admin.")
    return True


def _fail(db, invoice_id: int, message: str) -> None:
    db.rollback()
    invoice = db.get(Invoice, invoice_id)
    invoice.status, invoice.step, invoice.error = "failed", None, message
    db.add(AuditLog(invoice_id=invoice_id, action="failed", detail=message))
    db.commit()


worker = Worker()
