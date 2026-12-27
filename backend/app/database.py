from collections.abc import Generator

from sqlalchemy import MetaData, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings

settings = get_settings()
DB_SCHEMA = settings.db_schema.strip() or "commerce"


class Base(DeclarativeBase):
    metadata = MetaData(schema=DB_SCHEMA)


def _build_engine(database_url: str):
    is_sqlite = database_url.startswith("sqlite")
    connect_args = {"check_same_thread": False} if is_sqlite else {}
    execution_options = {"schema_translate_map": {DB_SCHEMA: None}} if is_sqlite else {}
    engine = create_engine(
        database_url,
        connect_args=connect_args,
        execution_options=execution_options,
        pool_pre_ping=True,
    )
    if is_sqlite:
        @event.listens_for(engine, "connect")
        def _set_sqlite_pragma(dbapi_conn, _connection_record):
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()
    return engine


def ensure_schema_exists(target_engine=None) -> None:
    """Create the target schema (e.g. `commerce`) on PostgreSQL/Supabase if missing."""
    eng = target_engine or engine
    if eng.dialect.name == "sqlite":
        return
    quoted_schema = eng.dialect.identifier_preparer.quote_schema(DB_SCHEMA)
    with eng.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {quoted_schema}"))


def init_db(target_engine=None) -> None:
    """Ensure the configured schema exists and create all tables."""
    eng = target_engine or engine
    ensure_schema_exists(eng)
    Base.metadata.create_all(bind=eng)


engine = _build_engine(settings.sqlalchemy_database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
