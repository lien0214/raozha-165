# AWS 部署（雷神副駕）

黑客松環境（us-west-2，到 2026-12-04 21:00 自動刪除）。主辦方規定服務不能對外公開：**所有機器都沒有對外的 inbound**，只能用 SSM 連。

```
筆電瀏覽器 ──SSM 轉 port──▶ raozha165-copilot（t4g.medium）   copilot/compose.yml
                              web（/copilot）＋ api（SOP 引擎、harness、工具）＋ Postgres/pgvector
                                │ Bedrock：Claude Haiku 5.5（理解、改寫提問；每秒 ≤ 1 次）
                                ▼ 內網，只有 copilot 的 Security Group 能連 8100／8102
                              raozha165-models（c7i.4xlarge）   models/compose.yml
                              asr：切句（VAD）＋ Breeze-ASR-26 CPU 備援
                              embed：bge-m3（RAG 向量）  emotion：emotion2vec+（只給 asr 呼叫）
                                │ 有設 ASR_ENDPOINT 時，辨識交給 GPU
                                ▼
                              SageMaker endpoint raozha165-asr（ml.g5.xlarge）   sagemaker-asr/
```

| 資料夾 | 內容 | 更新指令 |
|---|---|---|
| `copilot/` | 雷神副駕的 compose（只帶 `/copilot`、`/copilot/customer`） | `infra/aws/copilot/deploy.sh` |
| `copilot/load-rag.sh` | 把本機 RAG 資料庫可上雲的部分（虛構案例、示範對話）複製上去 | `infra/aws/copilot/load-rag.sh` |
| `copilot/connect.sh` | 連進去用：`http://localhost:3000/copilot`（先停本機的 web、api） | `infra/aws/copilot/connect.sh` |
| `models/` | 開源模型的 compose 與 Dockerfile | `infra/aws/models/deploy.sh`（`ASR_ENDPOINT=` 空白＝只用 CPU） |
| `sagemaker-asr/` | GPU 辨識容器（`/ping`、`/invocations`） | `infra/aws/sagemaker-asr/deploy.sh v3` |
| `teardown.sh` | 刪除全部資源（輸入 yes 確認） | `infra/aws/teardown.sh` |

- 憑證從 repo 根目錄的 `.env` 讀（Workshop Studio 的臨時憑證，幾小時會過期，過期就重新貼）。
- 部署包暫存在私有 bucket 的 `deploy/`；不帶 `data/`、`.env`、真實新聞、句庫音檔。
- 資料庫密碼在機器上隨機產生（`/opt/raozha/.env`），不經過本機。
- 第一次建立（IAM role、Security Group、兩台 EC2 的 user-data）是 2026-12-04 手動做的；步驟見 `docs/50-architecture/aws-setup.md`。

## 費用（us-west-2 牌價）

| 資源 | 每小時 |
|---|---|
| SageMaker ml.g5.xlarge（g6 沒有空機器） | US$1.41 |
| EC2 c7i.4xlarge | US$0.71 |
| EC2 t4g.medium | US$0.034 |
| Bedrock Haiku 5.5 | 用多少算多少；客戶每句約兩次呼叫 |

用完執行 `teardown.sh`。
