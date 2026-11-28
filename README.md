# 饒炸165

長者臨櫃防詐輔助：行員和客戶對話時，即時提示下一句該怎麼問，而且不傷長輩面子。產品與設計文件見 [docs/](docs/README.md)。

## 結構

每個 `apps/*` 是一個可獨立部署的服務，彼此只透過 HTTP／WebSocket 溝通，不互相 import。

```
apps/web        Next.js：行員端 /teller、客戶螢幕 /customer、主管 /admin
apps/api        FastAPI 主服務：users/events、觸發規則、AI 協調（唯一連資料庫的服務）
apps/asr        FastAPI 串流 ASR（GPU，無狀態）
packages/contracts  共用的 event／API 格式（JSON Schema → TS、Pydantic）
db/             migrations（dbmate）與模擬資料產生器
eval/           離線評測腳本（ASR、AI 判斷）；結果不進 git
infra/          compose.yml（本機全套）、aws/（部署）
design/         互動 mockup
docs/           產品、政策、架構、研究、決策
```

| 服務 | 部署 | 依賴 |
|---|---|---|
| web | Amplify 或 ECS Fargate | api |
| api | ECS Fargate／App Runner | RDS PostgreSQL、asr、LLM |
| asr | EC2 GPU（g6.xlarge） | 不連資料庫 |

## 開始

```bash
make up            # db + migrate + api + web（需要 Docker）
make seed          # 產生並灌入模擬資料
make test          # 三個 app 的測試
make dev-api       # 不用 Docker 開發 api（:8000）
make dev-web       # 不用 Docker 開發 web（:3000）
```

需要：Docker、[uv](https://docs.astral.sh/uv/)、Node 24。

## 資料

資料不進 git：模擬資料（`db/seed/out/`）、評測結果（`eval/**/results/`）、音檔、模型。模擬資料可以用 `python3 db/seed/generate.py` 重新產生；其他資料之後放 Hugging Face。全部資料都是模擬資料，不放真實個資。
