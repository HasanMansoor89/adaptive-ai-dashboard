from collections.abc import Generator
from pathlib import Path

from sqlalchemy import Engine, create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import Settings, get_settings


class Base(DeclarativeBase):
    """Declarative base for SQLAlchemy ORM models."""


def create_db_engine(settings: Settings) -> Engine:
    """Create a SQLAlchemy engine for PostgreSQL or local SQLite."""
    url = settings.database_url
    connect_args: dict[str, object] = {}
    if url.startswith("sqlite:///"):
        db_path = Path(url.removeprefix("sqlite:///"))
        if db_path.as_posix() != ":memory:":
            db_path.parent.mkdir(parents=True, exist_ok=True)
        connect_args["check_same_thread"] = False
    return create_engine(url, connect_args=connect_args, future=True)


_settings = get_settings()
engine = create_db_engine(_settings)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def init_db(target_engine: Engine | None = None) -> None:
    """Create database tables if they do not exist and apply safe column additions."""
    from app.models import entities  # noqa: F401

    eng = target_engine or engine
    Base.metadata.create_all(bind=eng)
    inspector = inspect(eng)
    if "jobs" in inspector.get_table_names():
        job_cols = {col["name"] for col in inspector.get_columns("jobs")}
        if "dispatched_at" not in job_cols:
            with eng.begin() as conn:
                conn.execute(text("ALTER TABLE jobs ADD COLUMN dispatched_at TIMESTAMP"))


def get_db() -> Generator[Session]:
    """FastAPI dependency yielding a transactional database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
