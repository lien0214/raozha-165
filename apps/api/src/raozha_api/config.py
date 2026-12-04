from pydantic_settings import BaseSettings, SettingsConfigDict
from raozha_common.config import link, port


class Settings(BaseSettings):
    """環境變數前綴 RAOZHA_，例如 RAOZHA_DATABASE_URL；沒設就用 config.yaml（raozha_common.config）。"""

    model_config = SettingsConfigDict(env_prefix="RAOZHA_", env_file=".env", extra="ignore")

    database_url: str = link("database", "postgresql://raozha:raozha-dev@localhost:5432/raozha")
    asr_url: str = link("asr", "ws://localhost:8100")  # apps/asr 的位址
    # web 與手機銀行 app 的網頁預覽（expo start --web）。手機 app 本身不送 Origin，不受 CORS 限制。
    cors_origins: list[str] = [
        f"http://localhost:{port('web', 3000)}",
        f"http://127.0.0.1:{port('web', 3000)}",
        f"http://localhost:{port('bank_app', 8081)}",
    ]

    # 電話端口（Twilio）：沒設定就不能用；見 docs/50-architecture/telephony.md
    public_url: str = ""  # 對外的 https 網址（Twilio 要連得到），例如 cloudflared tunnel
    twilio_auth_token: str = ""  # 驗 webhook 簽章
    telephony_token: str = ""  # Media Stream 的通關 token（不設就每次啟動隨機產生）
    teller_phone: str = ""  # 電話接到哪位行員（E.164，例如 +8869xxxxxxxx）
    phone_counter: str = "08"  # 電話服務掛在哪個櫃台

    # 通知指定聯絡人：預設只送到「模擬家人手機」頁（/family）；設定 LINE 後同時推播
    line_channel_token: str = ""
    line_to: str = ""  # 收訊者的 LINE userId（demo 用，對方要先加官方帳號為好友）

    # 第三層 AI 語音 agent：句庫音檔（16 kHz mono wav，檔名 = 句子 id；data/ 不進 git）
    voicebank_dir: str = "/data/voicebank/v1"
    agent_demo_slots: int = 3  # demo 模式：問完幾項資訊就進到案例說明（0 = 照 SOP 全部問完）


settings = Settings()
