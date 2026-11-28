from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """環境變數前綴 RAOZHA_ASR_，例如 RAOZHA_ASR_MODEL_PATH。"""

    model_config = SettingsConfigDict(env_prefix="RAOZHA_ASR_", env_file=".env", extra="ignore")

    model_path: str | None = None      # CTranslate2 模型資料夾；未設定時服務照常啟動但不載入模型
    device: str = "cuda"
    compute_type: str = "float16"
    language: str = "zh"               # Breeze-ASR-26 台語也用 zh（模型沒有 nan 語言碼）


settings = Settings()
