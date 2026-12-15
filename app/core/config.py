from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "Criador de currículo"
    app_env: str = "development"
    app_base_url: str = "http://localhost:8000"
    render_external_url: str = ""
    contact_email: str = ""
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai"
    assistant_rate_limit: int = 20
    assistant_rate_window: int = 600

    @property
    def is_development(self) -> bool:
        return self.app_env.lower() in {"development", "dev", "local", "test"}

    @property
    def assistant_enabled(self) -> bool:
        return bool(self.openai_api_key.strip() or self.gemini_api_key.strip())

    @property
    def base_url(self) -> str:
        custom = self.app_base_url.rstrip("/")
        if custom and "localhost" not in custom and "127.0.0.1" not in custom:
            return custom
        if self.render_external_url:
            return self.render_external_url.rstrip("/")
        return custom or "http://localhost:8000"


@lru_cache
def get_settings() -> Settings:
    return Settings()
