"""App settings loaded from environment / .env file."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed config. Fields map 1:1 to env vars (case-insensitive)."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    host: str = "0.0.0.0"
    port: int = 8000
    groq_api_key: str = ""
    # Free tier: 8b has ~500k TPD vs 70b's ~100k TPD — better for multi-agent.
    groq_model: str = "llama-3.1-8b-instant"
    cors_origin: str = "*"
    # NewsAPI.org — India safety headlines (optional; safety agent degrades without it)
    news_api_key: str = ""

    @property
    def cors_origins(self) -> list[str]:
        if self.cors_origin.strip() == "*":
            return ["*"]
        return [o.strip() for o in self.cors_origin.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    """Cache settings so we don't re-read .env on every request."""
    return Settings()
