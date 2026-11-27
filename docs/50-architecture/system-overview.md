---
id: arch.overview
title: 系統架構與技術選型（參考草案）
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §9.1–9.2）
audience: [engineering]
tags: [architecture]
related: [50-architecture/domain-model.md]
---

# 系統架構與技術選型（參考草案）

> ⚠️ 本資料夾為**實作參考草案**，非本階段（文件／政策）的決策範圍；技術選型仍以 [open-questions](../90-decisions/open-questions.md) 的結論為準。

## 技術選型

| 層 | 技術 | 職責 |
|---|---|---|
| 行員／客戶／後台 Web | **Next.js + TypeScript** | 三個 role-aware UI，依路由與權限顯示功能 |
| 核心 API | **NestJS + TypeScript** | RBAC、Case State Machine、Mock Banking、Event Orchestration、Policy、Audit |
| AI 服務 | **Python + FastAPI** | STT Adapter、特徵抽取、Agent Planning、RAG／工具邏輯、評測 |
| 主資料庫 | **PostgreSQL** | 帳戶／案件／交易／逐字稿版本／決策／稽核／配置 |
| 快取／可選佇列 | **Redis** | Session、短暫狀態、通知、背景工作佇列；非唯一事實來源 |
| 物件儲存 | **S3 或本地 S3 相容層** | 合成錄音、測試集、文件與工件 |
| LLM／ASR | Provider Adapters | Bedrock 或外部合法可用服務，可依環境替換 |
| 即時通訊 | WebSocket 或 SSE | 行員端與客戶端更新，需 Event Replay／Snapshot |
| 可觀測性 | 結構化日誌、Tracing、Metrics | latency、error、tool usage、stream reconnect、model cost |
| 開發環境 | Docker Compose；視需要轉 ECS／EC2／K8s | Local-first、部署可攜、環境配置分離 |

**架構原則**：NestJS 是金融業務狀態與授權的唯一決策入口；Python AI Service 只提出建議、取得授權的只讀工具資料，不直接變更帳戶或執行實際金融動作。

```mermaid
flowchart LR
    T[Next.js Teller] --> N[NestJS Core API]
    C[Next.js Customer] --> N
    A[Next.js Admin] --> N
    N --> P[(PostgreSQL)]
    N --> R[(Redis / Event Stream)]
    N --> B[Mock Banking Service]
    N --> AI[Python FastAPI Agent]
    AI --> KB[Fraud Knowledge Base]
    AI --> LLM[LLM Provider Adapter]
    AI --> ASR[ASR Provider Adapter]
    AI --> OBJ[S3 / Object Store]
    N --> OBJ
```

## 建議的 Monorepo

```text
rao-zha-165/
├── apps/
│   ├── web/                         # Next.js，/teller /customer /admin
│   ├── api/                         # NestJS，REST + WebSocket + policy
│   └── ai/                          # FastAPI，Agent + RAG + ASR
├── packages/
│   ├── contracts/                   # TypeScript / OpenAPI / JSON Schema
│   ├── ui/                          # 共用元件
│   └── config/
├── data/
│   ├── fixtures/                    # 合成客戶／交易／對話，無真實個資
│   ├── benchmarks/                  # 版本化評測資料
│   └── sources.md                   # 公開資料來源與授權
├── features/                         # BDD .feature 檔案
│   ├── teller/
│   ├── customer/
│   ├── admin/
│   └── platform/
├── infra/
│   ├── compose.yaml
│   └── aws/
├── docs/                            # 結構見 docs/README.md 與 docs/index.yaml
└── README.md
```
