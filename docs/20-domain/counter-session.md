---
id: domain.counter-session
title: 臨櫃情境：場景、輸入輸出與開案前流程
version: 0.1
status: draft
last_updated: 2026-11-26
source: ADR-001（2026-11-26）
audience: [all]
tags: [domain, counter, scope, flow]
related: [90-decisions/ADR-001-counter-first.md, 20-domain/case-lifecycle.md, 20-domain/sop-blueprint.md]
---

# 臨櫃情境：場景、輸入輸出與開案前流程

## 場景

```text
          ┌────────────────────── 櫃台 ──────────────────────┐
  客戶 ──▶│ 客戶螢幕                        行員 Instruction 頁 │◀── 行員
          │ ・同意錄音（確認）              ・開案提議與原因     │
          │ ・行員推送的提醒／官方文章       ・Flag / Analysis    │
          │ ・確認已閱讀（確認）            ・SOP 目前步驟與下一步│
          │                                ・建議提問、建議推送內容│
          └───────────────────────────────────────────────────┘
```

## 輸入與輸出

| | 內容 |
|---|---|
| **客戶的行為** | ① 辦理交易 ② 與行員對話 ③ 少量螢幕確認（同意錄音、已閱讀） |
| **AI 讀取** | 客戶資料、過去交易行為、本次交易操作、對話內容（同意錄音後） |
| **AI 產出（給行員）** | Flag（原因）、Analysis（已知／待確認／矛盾）、SOP 目前步驟與下一步指示、建議提問、建議推送給客戶的內容 |
| **行員** | 決定是否開案、依 SOP 進行、決定是否推送內容給客戶、結案 |
| **客戶螢幕** | 只顯示行員確認推送的內容 |

## 開案前流程

```mermaid
sequenceDiagram
    participant C as 客戶螢幕
    participant T as 行員 Instruction 頁
    participant Core as Core
    participant AI as Agent

    T->>Core: 開始臨櫃服務（輸入／帶出交易）
    Core-->>C: 錄音與資料使用告知
    alt 客戶同意錄音
      C->>Core: consent.granted
      Core->>AI: 客戶資料＋歷史交易＋本次交易＋對話串流
      AI->>Core: case_proposal（原因與證據）
      Core->>Core: policy validation
      Core-->>T: 跳出開案提議頁（顯示原因）
      alt 行員同意
        T->>Core: case.created（操作者、原因）
        Note over T,AI: 進入 SOP 導引（見 sop-blueprint）
      else 行員不同意
        T->>Core: case_proposal.declined（理由）
      end
    else 客戶不同意
      C->>Core: consent.declined
      Note over T,AI: 不錄音；後續處理方式見 OQ-23
    end
```

## Session 狀態（開案前）

`SESSION_STARTED → CONSENT_PENDING → {LISTENING | NO_RECORDING} → CASE_PROPOSED → {CASE_OPENED | PROPOSAL_DECLINED} → SESSION_ENDED`

- `SESSION_STARTED`：行員開始一筆臨櫃服務。
- `CONSENT_PENDING`：客戶螢幕顯示告知，等待客戶確認。
- `LISTENING`：客戶已同意，AI 聆聽並分析。
- `NO_RECORDING`：客戶未同意；不擷取音訊。
- `CASE_PROPOSED`：AI 提議開案，等待行員決定。
- `CASE_OPENED`：行員同意，建立 Case，進入 [案件狀態機](case-lifecycle.md)。
- `PROPOSAL_DECLINED`：行員不同意開案，需記錄理由。
- `SESSION_ENDED`：臨櫃服務結束，客戶螢幕清空。

## 不變條件

- AI 不自行開案；開案一定要有行員同意與操作者紀錄（`PRN-01`）。
- 未取得同意不擷取音訊（`INV-02`）。
- 客戶螢幕只顯示行員確認推送的內容；AI 的 Flag 與分析**不會**出現在客戶螢幕（`INV-04`、`MSG-04`）。
- Session 結束後，客戶螢幕不得殘留上一位客戶的資料。

## 待決問題

`OQ-22` 錄音同意的時點、`OQ-23` 客戶不同意錄音時的處理、`OQ-24` 未開案 Session 的資料保留，見 [open-questions.md](../90-decisions/open-questions.md)。
