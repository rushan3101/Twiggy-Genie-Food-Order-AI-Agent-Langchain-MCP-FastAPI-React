from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Twiggy Genie Commerce API"
    app_version: str = "1.0.0"

    # Database
    database_url: str = f"sqlite:///{(BACKEND_DIR / 'twiggy_dev.db').as_posix()}"
    db_schema: str = "commerce"

    # JWT
    secret_key: str = "twiggy-dev-secret-change-in-production"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    # ETA
    delivery_speed_kmph: float = 25.0
    fallback_distance_km: float = 4.0

    # Orders & guardrails
    confirmation_ttl_seconds: int = 300
    high_value_order_threshold: int = 2000

    # Simulator
    enable_order_simulator: bool = True
    order_status_step_seconds: int = 15
    simulator_poll_interval_seconds: float = 2.0

    # CORS
    cors_origins: str = "*"

    # Dataset path
    data_dir: Path = BACKEND_DIR / "data"

    @property
    def sqlalchemy_database_url(self) -> str:
        url = self.database_url.strip()
        if url.startswith("postgres://"):
            return "postgresql+psycopg://" + url[len("postgres://"):]
        if url.startswith("postgresql://") and not url.startswith("postgresql+psycopg://"):
            return "postgresql+psycopg://" + url[len("postgresql://"):]
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        return origins or ["*"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
