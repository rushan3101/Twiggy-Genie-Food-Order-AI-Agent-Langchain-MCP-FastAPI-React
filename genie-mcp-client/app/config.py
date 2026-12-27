import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

GENIE_DIR = Path(__file__).resolve().parent.parent

# Export .env variables (including LANGSMITH_* / LANGCHAIN_*) into os.environ
# so LangSmith tracing picks them up automatically.
load_dotenv(GENIE_DIR / ".env", override=False)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(GENIE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Twiggy Genie Agent API"
    app_version: str = "1.0.0"

    # External services
    commerce_api_base_url: str = "http://localhost:8000"
    mcp_server_url: str = "http://localhost:8001/mcp"
    http_timeout_seconds: float = 20.0

    # Gemini model
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    # Database & checkpointer schema
    database_url: str = f"sqlite:///{(GENIE_DIR / 'genie_dev.db').as_posix()}"
    db_schema: str = "agent"

    # Session & cookies
    session_secret: str = "genie-dev-secret-change-in-production"
    session_expire_minutes: int = 1440
    session_cookie_name: str = "genie_session"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"

    # CORS
    frontend_origin: str = "http://localhost:5173"

    # Live tracking SSE polling
    order_track_poll_interval_seconds: float = 3.0

    # Server
    host: str = "0.0.0.0"
    port: int = 8002

    # Langsmith Tracing
    langchain_tracing_v2: bool = "true"
    langchain_endpoint: str = "https://api.smith.langchain.com"
    langchain_api_key: str = ""
    langchain_project: str = "Twiggy Genie"

    @property
    def normalized_commerce_url(self) -> str:
        return self.commerce_api_base_url.rstrip("/")

    @property
    def sqlalchemy_database_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://"):]
        if url.startswith("postgresql://") and not url.startswith("postgresql+psycopg://"):
            return "postgresql+psycopg://" + url[len("postgresql://"):]
        return url

    @property
    def psycopg_database_url(self) -> str:
        """Return a standard postgresql:// DSN for psycopg AsyncConnectionPool."""
        url = self.database_url.strip()
        if url.startswith("postgresql+psycopg://"):
            return "postgresql://" + url[len("postgresql+psycopg://"):]
        if url.startswith("postgres://"):
            return "postgresql://" + url[len("postgres://"):]
        return url

    @property
    def is_postgres(self) -> bool:
        return self.sqlalchemy_database_url.startswith("postgresql")

    @property
    def sqlite_checkpoint_path(self) -> str:
        url = self.sqlalchemy_database_url
        if url.startswith("sqlite:///"):
            return url[len("sqlite:///"):]
        return str(GENIE_DIR / "genie_checkpoints.db")

    @property
    def cors_origins(self) -> list[str]:
        origins = [o.strip() for o in self.frontend_origin.split(",") if o.strip()]
        return origins or ["http://localhost:5173"]


    @property
    def langsmith_tracing_enabled(self) -> bool:
        val = (
            os.getenv("LANGSMITH_TRACING")
            or os.getenv("LANGCHAIN_TRACING_V2")
            or ""
        ).strip().lower()
        has_key = bool(os.getenv("LANGSMITH_API_KEY") or os.getenv("LANGCHAIN_API_KEY"))
        return val in {"true", "1", "yes"} and has_key

    @property
    def langsmith_project(self) -> str:
        return (
            os.getenv("LANGSMITH_PROJECT")
            or os.getenv("LANGCHAIN_PROJECT")
            or "default"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
