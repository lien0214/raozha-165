---
id: arch.api
title: API Contract（現行實作）
version: 0.2
status: draft
last_updated: 2026-11-29
source: apps/api（FastAPI）；原 §9.4 初稿保留在 _archive/rao_zha_165_bdd_spec.v0.1.md
audience: [engineering, qa]
tags: [api]
related: [50-architecture/agent-and-event-contract.md, 50-architecture/domain-model.md, 50-architecture/telephony.md]
---

# API Contract（現行實作）

**正本是 OpenAPI**：`packages/contracts/openapi/api.openapi.json`（`make contracts` 產生、CI 檢查有沒有同步）。本頁只是導覽。

## 設計（跟 v0.1 初稿的差別）

- v0.1 初稿是「每個動作一個 REST endpoint」（`/api/cases/:id/turns`、`/warnings/:wid/decisions`…）。實作改成**每個櫃台一條 WebSocket**：畫面狀態由伺服器算好推送（`teller_view`／`customer_view`／`supervisor_view`），所有操作是送一個指令 `{cmd, args}`，由 session 引擎驗證後產生 events。這樣兩個瀏覽器（行員、客戶）一定同步，重新整理或 api 重啟也能從 events 重播回來。
- 沒有登入與權限（角色由網址決定）——**這是已知缺口**，見 `00-overview/spec-delta-2026-11-29.md`。

## REST

| Method | Endpoint | 用途 |
|---|---|---|
| GET | `/api/health` | 健康檢查（不含機密） |
| GET | `/api/customers`、`/api/customers/{id}` | 模擬客戶列表；單一客戶（帳戶餘額、家人、指定聯絡人、可選收款人） |
| GET | `/api/meta` | 前端固定選項（不開案理由、註記選項、結案結果、話術特徵名稱…） |
| POST | `/api/counters/{code}/sessions` | 開始服務：`{customer_id, txn:{type, amount, source, payee_id}, channel: counter｜phone}`；餘額不足 422、同櫃台已有服務 409 |
| GET | `/api/counters` | 主管端：櫃台 01–08（加上其他使用中的代號）的狀態 |
| GET | `/api/counters/{code}` | 單一櫃台三種畫面的狀態快照 |
| GET | `/api/transactions` | 臨櫃交易的最後狀態（已入帳／已撤回／暫緩／未處理） |
| GET／POST | `/api/followups`、`/api/followups/{id}/complete` | 3 天後電話關懷：待辦與完成紀錄 |
| GET／POST | `/api/reports`、`/api/reports/{id}/submit` | 警示帳戶通報草稿；主管修改後送出 |
| GET | `/api/notifications` | 通知指定聯絡人的紀錄（模擬家人手機頁） |
| GET | `/api/insights` | SOP 回饋：特徵 × 結果、AI 提議採用率、開案率、交易結果 |
| POST | `/api/telephony/twilio/voice` | Twilio 來電 webhook（驗簽章）→ TwiML |

## WebSocket

| Endpoint | 用途 |
|---|---|
| `/api/counters/{code}/ws?role=teller｜customer｜supervisor` | 收 `{"type":"state", view, toasts, presence, live}`；送 `{"cmd", "args"}`；行員另外收 `{"type":"level"}`（客戶麥克風音量） |
| `/api/counters/{code}/audio?role=teller｜customer` | 瀏覽器麥克風：16 kHz PCM16 二進位；收 `ready`／`final`／`error` |
| `/api/telephony/twilio/stream` | Twilio Media Stream（8 kHz μ-law，雙方音軌） |

## 指令（WebSocket `cmd`）

| 角色 | 指令 |
|---|---|
| 行員 | `say`、`toggle_rec`、`reask_consent`、`verbal_consent`（電話）、`add_note`、`accept_case`、`decline_case`、`set_goal`、`approve_tool`、`reject_tool`、`show_case`、`push_safety`、`call_result`、`decide`、`request_review`、`close` |
| 客戶 | `consent`、`say`、`read` |
| 主管 | `review` |

指令的驗證規則與產生的 events 見 `apps/api/src/raozha_api/session.py`（`Session.{role}_{cmd}`）；event 清單見 `agent-and-event-contract.md` 的〈現行事件〉。
