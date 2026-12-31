from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import get_settings

settings = get_settings()
for folder in (settings.data_dir, settings.upload_dir, settings.page_dir):
    folder.mkdir(parents=True, exist_ok=True)

sqlite = settings.database_url.startswith("sqlite:")
engine = create_engine(settings.database_url, hide_parameters=True, pool_pre_ping=True,
                       connect_args={"check_same_thread": False, "timeout": 30} if sqlite else {})


@event.listens_for(engine, "connect")
def _sqlite_options(connection, _record):
    if not sqlite:
        return
    cursor = connection.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.close()


SessionLocal = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    with SessionLocal() as db:
        yield db
