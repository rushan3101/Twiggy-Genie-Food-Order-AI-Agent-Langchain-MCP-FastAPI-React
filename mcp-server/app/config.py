from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

MCP_SERVER_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(MCP_SERVER_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    server_name: str = "Twiggy Genie"
    server_version: str = "1.0.0"

    commerce_api_url: str = "http://localhost:8000"
    commerce_api_base_url: str | None = None
    commerce_timeout_seconds: float = 15.0

    mcp_host: str = "0.0.0.0"
    mcp_port: int = 8001

    cors_origins: str = "*"

    @property
    def normalized_commerce_url(self) -> str:
        return (self.commerce_api_base_url or self.commerce_api_url).rstrip("/")

    @property
    def cors_origin_list(self) -> list[str]:
        origins = [o.strip() for o in self.cors_origins.split(",") if o.strip()]
        return origins or ["*"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
