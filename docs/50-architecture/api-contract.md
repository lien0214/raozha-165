---
id: arch.api
title: API Contract 初稿（參考草案）
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §9.4）
audience: [engineering, qa]
tags: [api]
related: [50-architecture/agent-and-event-contract.md]
---

# API Contract 初稿（參考草案）

所有 API 使用 JSON、ISO 8601 時戳、穩定識別碼；正式版本應以 OpenAPI 與 JSON Schema 產生及檢查客戶端型別。

| Method | Endpoint | 呼叫者 | 行為 |
|---|---|---|---|
| `POST` | `/api/mock/customers` | Admin/Fixture | 建立 Synthetic 客戶 |
| `POST` | `/api/mock/transactions` | Admin/Fixture | 建立 Mock 交易並發布事件 |
| `PATCH` | `/api/mock/transactions/:id` | Authorized Demo Actor | 合法交易狀態轉換 |
| `GET` | `/api/teller/cases` | Teller | 授權案件列表 |
| `GET` | `/api/cases/:id` | Teller/Supervisor | 交易、證據、警示與進度快照 |
| `POST` | `/api/cases/:id/interviews` | Teller | 開始會談與 Consent 驗證 |
| `POST` | `/api/cases/:id/turns` | Teller/ASR Adapter | 新增 finalized 對話輪 |
| `POST` | `/api/cases/:id/questions/:qid/decisions` | Teller | 採用／修改／拒絕提問 |
| `POST` | `/api/cases/:id/warnings/:wid/decisions` | Teller | acknowledge／dismiss／resolve |
| `POST` | `/api/cases/:id/customer-prompts` | Teller | 送出已核准客戶提示 |
| `POST` | `/api/customer/prompts/:token/responses` | Customer | 回覆提醒，需驗證受控 token |
| `POST` | `/api/cases/:id/reviews` | Teller | 請求主管覆核 |
| `POST` | `/api/admin/reviews/:id/decision` | Supervisor | 覆核處理 |
| `POST` | `/api/cases/:id/close` | Teller | 人工結案 |
| `GET` | `/api/admin/audit` | Auditor | 稽核查詢 |
| `POST` | `/api/admin/knowledge` | Content Admin | 建立知識草稿 |
| `POST` | `/api/admin/evaluations` | Risk Admin | 執行離線 Benchmark |
| `GET` | `/api/health` | System | 基礎健康檢查，不含機密資訊 |
| `WS/SSE` | `/api/cases/:id/events` | Authorized Subscribers | 依 seq 串流案件事件 |
