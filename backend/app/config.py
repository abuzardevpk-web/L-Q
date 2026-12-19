from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "L&Q AI (Learn & Question)"
    secret_key: str = "change-me-in-production-use-a-long-random-string"
    algorithm: str = "HS256"
    access_token_expire_minutes: int = 60 * 24
    database_url: str = "sqlite:///./codetutor.db"
    ai_provider_type: str = "ollama"
    online_ollama_base_url: str = "https://ollama.com"
    online_ollama_model: str = "qwen3-coder:480b-cloud"
    online_ollama_api_key: str = ""
    max_code_chars: int = 20000
    max_upload_bytes: int = 200_000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    ai_rate_limit: str = "20/minute"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
