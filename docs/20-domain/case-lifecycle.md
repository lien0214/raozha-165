---
id: domain.lifecycle
title: End-to-End Journey 與狀態機
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §3）
audience: [product, engineering, qa]
tags: [state-machine, case, warning]
related: [10-policy/product-principles.md, 50-architecture/agent-and-event-contract.md]
---

# End-to-End Journey 與狀態機

## 主流程（臨櫃版）

> 2026-11-26 依 [ADR-001](../90-decisions/ADR-001-counter-first.md) 改為臨櫃流程。開案前的 Session 流程見 [counter-session.md](counter-session.md)；原始版本見 `_archive/`。

```mermaid
sequenceDiagram
    participant Customer as 客戶螢幕
    participant Teller as 行員 Instruction 頁
    participant Core as Core
    participant AI as Agent
    participant Admin as 主管／後台

    Teller->>Core: 開始臨櫃服務（本次交易）
    Core-->>Customer: 錄音與資料使用告知
    Customer->>Core: consent.granted
    Core->>AI: 客戶資料＋歷史交易＋本次交易＋對話
    AI->>Core: case_proposal（原因、證據）
    Core-->>Teller: 開案提議頁
    Teller->>Core: 同意開案 → case.created
    loop 每一個 SOP 步驟
      AI->>Core: analysis＋SOP 步驟建議＋建議提問＋建議推送內容
      Core->>Core: policy validation + dedup + audit
      Core-->>Teller: 目前步驟、指示、警示與依據
      Teller->>Core: 採用／修改／拒絕建議；確認進入下一步
      opt 行員確認推送
        Core-->>Customer: 已核准的提醒／官方文章
        Customer->>Core: 確認已閱讀
      end
    end
    opt 需要主管覆核
      Core->>Admin: review.requested
      Admin->>Core: review.decided
    end
    Teller->>Core: 結案
    Core-->>Teller: 結果與稽核時間軸
    Core-->>Customer: 清空畫面
```

## 案件狀態

`CREATED → TRIAGE → INTERVIEWING → VERIFYING → {RESOLVED_SAFE | ESCALATED | CUSTOMER_WITHDREW | UNRESOLVED} → CLOSED`

- `CREATED`：行員同意 AI 的開案提議後產生（見 [counter-session.md](counter-session.md)）。
- `TRIAGE`：基本資料可用、待行員接手。
- `INTERVIEWING`：依 SOP 訪談中；Agent 持續整理已確認事實、待查證問題與目前 SOP 步驟。
- `VERIFYING`：啟動受控查證工作（如官方管道驗證或主管覆核）。
- `RESOLVED_SAFE`：行員依據充分資訊判斷可結束關懷；**不等於已證明永遠不會受詐**。
- `ESCALATED`：交由主管或既有人工流程；Agent 不自行阻斷真實金流。
- `CUSTOMER_WITHDREW`：客戶在 Demo 中自主撤回交易請求。
- `UNRESOLVED`：缺乏證據、當事人拒絕繼續或系統故障。
- `CLOSED`：由授權人員完成結案原因與紀錄。

**狀態不變條件**：已關閉案件不能無痕重開；需使用 `case.reopened` 並留下操作者與原因。未經同意，不得錄音；文字手動輸入可以在符合告知與業務規則下繼續。

## 警示狀態

`PROPOSED → VALIDATED → ACTIVE → {ACKNOWLEDGED | DISMISSED | SUPERSEDED | RESOLVED}`

- `PROPOSED`：模型給出候選訊號；尚未證實且不可直接對客戶顯示。
- `VALIDATED`：符合 JSON Schema、證據引用、Policy 與權限檢查。
- `ACTIVE`：可顯示給行員，觸發 UI 事件。
- `ACKNOWLEDGED`：行員已看見；不代表接受結論。
- `DISMISSED`：有理由地排除；保留稽核。
- `SUPERSEDED`：對話或工具更新後，舊警示被新版本取代。
- `RESOLVED`：已完成後續查證或處理。

**重要**：不以 LLM 輸出字面上的 `<warning/>` 直接當成可信事件。模型應輸出結構化的 `warning_proposal`，由 NestJS 驗證後發布 `warning.created`。可以保留特殊標記作為串流 UI 的暫態提示，但它不是授權／稽核依據。
