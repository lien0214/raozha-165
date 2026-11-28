---
id: arch.overview
title: 系統架構與技術選型（現行實作）
version: 0.2
status: draft
last_updated: 2026-11-29
source: 現行 monorepo；v0.1 草案（NestJS＋Python AI Service）保留在 _archive/rao_zha_165_bdd_spec.v0.1.md
audience: [engineering]
tags: [architecture]
related: [50-architecture/domain-model.md, 50-architecture/api-contract.md, 50-architecture/agent-design.md, 50-architecture/telephony.md, 90-decisions/ADR-003-asr-breeze-26.md]
---

# 系統架構與技術選型（現行實作）

## 技術選型

| 層 | 技術 | 職責 | 跟 v0.1 草案的差別 |
|---|---|---|---|
| Web | **Next.js 16 + TypeScript**（`apps/web`） | `/teller`、`/customer`、`/admin`、`/family`；畫面只負責顯示，狀態由 api 推送 | 同 |
| 核心 API | **Python + FastAPI**（`apps/api`） | session 引擎（事件溯源狀態機）、規則引擎、WebSocket hub、音訊橋接、電話端口、通知、交易入帳 | v0.1 是 NestJS 核心＋Python AI Service 兩個服務；合併成一個，減少一層 |
| 語音辨識 | **Breeze-ASR-26** + 自建串流服務（`apps/asr`，faster-whisper） | VAD 切句、暫定字幕、定稿 | v0.1 未定；ADR-002 的 Taiwan-Tongues 已被 ADR-003 取代 |
| AI 判斷 | 規則引擎（`rules.py`）；下一步接閉源 LLM | 話術特徵、確認事項、提議 | 設計見 `agent-design.md` |
| 資料庫 | **PostgreSQL 16**（dbmate migrations） | 只有 `users`、`events` 兩張表（只新增）＋ views | v0.1 是多張業務表 |
| 電話／通知 | Twilio Media Streams；LINE Messaging API（選用） | 電話服務、通知指定聯絡人 | 新增 |
| 快取、佇列、物件儲存 | **沒有** | — | v0.1 的 Redis／S3 目前不需要 |
| 部署 | Docker Compose（db、migrate、api、web；asr 在 `gpu` profile） | 每個 app 可分開部署 | 同 |

**架構原則（不變）**：核心 API 是業務狀態與授權的唯一入口；AI 只提出建議，行員核准才執行，不直接變更帳戶。

```mermaid
flowchart LR
    T[行員 /teller] -- WebSocket 指令／狀態 --> API[核心 API<br/>FastAPI session 引擎]
    C[客戶 /customer] -- WebSocket --> API
    S[主管 /admin] -- WebSocket＋REST --> API
    F[家人手機 /family] -- REST --> API
    T -- 麥克風 PCM16 --> API
    C -- 麥克風 PCM16 --> API
    TW[Twilio 電話] -- Media Stream μ-law --> API
    API -- 音訊 WebSocket --> ASR[apps/asr<br/>Breeze-ASR-26 / GPU]
    API --> DB[(PostgreSQL<br/>users + events)]
    API -. 推播 .-> LINE[LINE Messaging API]
    API -. 下一步 .-> LLM[閉源 LLM API]
```

## Monorepo

```text
rao-zha-165/
├── apps/
│   ├── web/        # Next.js：teller / customer / admin / family
│   ├── api/        # FastAPI：session 引擎、規則、hub、音訊、電話、通知
│   └── asr/        # FastAPI：串流語音辨識（GPU）
├── packages/contracts/openapi/   # OpenAPI（由 api 匯出，CI 檢查同步）
├── db/             # migrations（0001 users+events、0002 服務後工作、0003 通知）、seed、schema 測試
├── e2e/            # Playwright：兩到三個瀏覽器的真實流程
├── eval/           # ASR／TTS 實驗腳本（結果與音檔不進 git）
├── infra/          # compose.yml
├── scripts/        # CI 檢查、OpenAPI 匯出
└── docs/
```
