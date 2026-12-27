"""Database models (agent schema), session/conversation store, and LangGraph checkpointer."""

from collections.abc import Generator
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, MetaData, String, Text, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from app.config import get_settings

settings = get_settings()
DB_SCHEMA = settings.db_schema.strip() or "agent"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    metadata = MetaData(schema=DB_SCHEMA)


class UserSession(Base):
    """Server-side session linking an opaque session_id to an encrypted Commerce token."""

    __tablename__ = "user_sessions"

    session_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    encrypted_commerce_token: Mapped[str] = mapped_column(Text, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    is_revoked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Conversation(Base):
    """Ownership and metadata index for LangGraph conversation threads."""

    __tablename__ = "conversations"

    thread_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, default="New conversation")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


def _build_engine(database_url: str):
    is_sqlite = database_url.startswith("sqlite")
    connect_args = {"check_same_thread": False} if is_sqlite else {}
    execution_options = {"schema_translate_map": {DB_SCHEMA: None}} if is_sqlite else {}
    eng = create_engine(
        database_url,
        connect_args=connect_args,
        execution_options=execution_options,
        pool_pre_ping=True,
    )
    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragma(dbapi_conn, _conn_record):
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.close()
    return eng


engine = _build_engine(settings.sqlalchemy_database_url)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def ensure_agent_schema_exists(target_engine=None) -> None:
    eng = target_engine or engine
    if eng.dialect.name == "sqlite":
        return
    quoted = eng.dialect.identifier_preparer.quote_schema(DB_SCHEMA)
    with eng.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA IF NOT EXISTS {quoted}"))


def init_metadata_db(target_engine=None) -> None:
    eng = target_engine or engine
    ensure_agent_schema_exists(eng)
    Base.metadata.create_all(bind=eng)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


class CheckpointerManager:
    """Manages LangGraph's async checkpointer inside the `agent` schema."""

    def __init__(self) -> None:
        self._pool = None
        self._sqlite_ctx = None
        self.checkpointer = None

    async def start(self) -> None:
        current = get_settings()
        ensure_agent_schema_exists()
        init_metadata_db()

        if current.is_postgres:
            from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
            from psycopg_pool import AsyncConnectionPool

            # Setting search_path guarantees AsyncPostgresSaver migrations & tables
            # are created strictly inside the `agent` schema.
            self._pool = AsyncConnectionPool(
                conninfo=current.psycopg_database_url,
                min_size=1,
                max_size=10,
                kwargs={
                    "autocommit": True,
                    "prepare_threshold": 0,
                    "options": f"-csearch_path={current.db_schema},public",
                },
                open=False,
            )
            await self._pool.open()
            self.checkpointer = AsyncPostgresSaver(self._pool)
            await self.checkpointer.setup()
        else:
            from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

            self._sqlite_ctx = AsyncSqliteSaver.from_conn_string(current.sqlite_checkpoint_path)
            self.checkpointer = await self._sqlite_ctx.__aenter__()
            await self.checkpointer.setup()

    async def stop(self) -> None:
        if self._pool is not None:
            await self._pool.close()
            self._pool = None
        if self._sqlite_ctx is not None:
            await self._sqlite_ctx.__aexit__(None, None, None)
            self._sqlite_ctx = None
        self.checkpointer = None


checkpointer_manager = CheckpointerManager()
