from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """環境變數前綴 RAOZHA_，例如 RAOZHA_DATABASE_URL。"""

    model_config = SettingsConfigDict(env_prefix="RAOZHA_", env_file=".env", extra="ignore")

    database_url: str = "postgresql://raozha:raozha-dev@localhost:5432/raozha"
    asr_url: str = "ws://localhost:8100"  # apps/asr 的位址
    cors_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]


settings = Settings()
