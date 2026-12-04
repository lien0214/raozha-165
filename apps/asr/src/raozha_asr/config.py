from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """環境變數前綴 RAOZHA_ASR_，例如 RAOZHA_ASR_MODEL_PATH。"""

    model_config = SettingsConfigDict(env_prefix="RAOZHA_ASR_", env_file=".env", extra="ignore")

    model_path: str | None = None  # CTranslate2 模型資料夾（預設 Breeze-ASR-26）
    device: str = "cuda"
    compute_type: str = "float16"  # 沒有 GPU 時：device=cpu、compute_type=int8
    cpu_threads: int = 0  # 0 = 讓 CTranslate2 自己決定；CPU 部署時設成機器的 vCPU 數
    language: str = "zh"  # Breeze-ASR-26 台語也用 zh（模型沒有 nan 語言碼；輸出為華語文字）
    emotion_url: str | None = None  # 聲音情緒服務（apps/emotion，例如 http://127.0.0.1:8101）；沒設就不算情緒
    emotion_timeout_s: float = 1.5  # 情緒服務太慢就放棄，不拖慢定稿
    partial_every_s: float = 1.0  # 暫定字幕多久更新一次；0 = 關掉（CPU 跟不上，會拖慢定稿）
    sagemaker_endpoint: str = ""  # 設了就把「辨識」交給 SageMaker GPU（infra/aws/sagemaker-asr）；切句仍在這裡
    sagemaker_region: str = "us-west-2"
    fake: bool = False  # 沒有 GPU 時測試整條管線：回傳「（測試語音 N 秒）」


settings = Settings()
