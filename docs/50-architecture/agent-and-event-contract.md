---
id: arch.agent-event
title: Agent 內部契約與 Event Contract（參考草案）
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §9.5–9.6）
audience: [engineering, qa]
tags: [agent, event]
related: [20-domain/case-lifecycle.md, 30-stories/platform.md]
---

# Agent 內部契約與 Event Contract（參考草案）

## Agent 的內部契約

建議每一輪 final transcript 更新時進行下列作業：

1. 取得當前 `CaseSnapshot` 與授權的只讀資料。
2. 進行事實抽取（`observations`）、不確定性標示（`unknowns`）與矛盾偵測（`contradictions`）。
3. 維護多個可能假設，不過度鎖定單一詐騙類型。
4. 必要時檢索公開詐騙案例與 Demo Policy；附 source ID。
5. 提出 `warning_proposals[]`、`next_question_candidates[]`、`recommended_actions[]`。
6. 由核心 API 執行 Schema、Evidence Link、RBAC 與 Policy 驗證。
7. 發布事件、保存決策版本，再讓行員選擇是否採用。

**JSON 警示提案樣例（不是直接執行指令）**：

```json
{
  "case_id": "case_001",
  "analysis_revision": 7,
  "agent_version": "agent-v0.1",
  "warning_proposals": [
    {
      "severity": "HIGH",
      "reason_codes": ["UNUSUAL_TRANSFER", "SECRECY_REQUEST"],
      "evidence_ids": ["e_tx_first_beneficiary", "e_turn_08"],
      "hypothesis": "疑似受到外部指示，但尚未確認是否為詐騙",
      "unverified_questions": ["收款人如何認識", "是否有獨立核實對方身分"],
      "recommended_next_question": "您是透過什麼方式認識這位收款人？是否曾在其他管道確認對方身分？"
    }
  ],
  "recommended_actions": ["ASK_NEXT_QUESTION", "OFFER_OFFICIAL_VERIFICATION"]
}
```

**風險等級規則**：MVP 可以採 `UNKNOWN / LOW / MEDIUM / HIGH` 與可解釋 reason codes，不強制顯示 0–100 分。若要顯示數值，須註明它是 Demo 規則分數還是經獨立資料校準的機率；沒有校準不能寫「87% 詐騙機率」。

## 現行事件（2026-11-29 實作）

下表是 `apps/api` 實際寫進 `events` 表的型別（正本：`session.py` 的 `apply()` 與 `EVENT_TEXT`）。下方〈Event Contract〉是 v0.1 的設計草案，保留作為目標；兩者的對應見 `00-overview/spec-delta-2026-11-29.md`。

| 分類 | 事件 |
|---|---|
| 服務 | `session.started`（含 `channel`）、`session.closed` |
| 錄音同意 | `consent.granted`（`method`: screen／verbal）、`consent.declined`、`consent.reasked`、`recording.paused`、`recording.resumed` |
| 對話與判斷 | `transcript.finalized`（`source`: typed／mic／phone）、`pattern.detected`、`purpose.stated`、`relation.claimed`、`family.denied`、`customer.wants_165`、`decision.detected`、`guidance.done`、`guidance.banned_word`、`goal.updated`、`teller.note` |
| 開案 | `case_proposal.created`、`case_proposal.declined`、`case.created` |
| 工具（AI 提議 → 行員核准） | `tool.executed`、`tool.proposed`、`tool.approved`、`tool.rejected`、`tool.waiting_supervisor` |
| 客戶螢幕與查證 | `customer.prompt.created`、`customer.acknowledged`、`call.started`、`call.result` |
| 交易 | `transaction.decided`、`transaction.posted`／`cancelled`／`held`；金流：`transfer`、`withdrawal`、`time_deposit.terminated`、`time_deposit.paid_out`（payload 帶 `account`、`amount`、`direction`） |
| 覆核 | `review.requested`、`review.decided` |
| 服務之後 | `care_check.recorded`、`followup.scheduled`、`followup.completed`、`report.drafted`、`report.submitted`、`case_pattern.submitted`、`notification.queued`、`notification.sent`、`notification.failed` |

## Event Contract

以下是事件型別和示意 Payload；所有事件必須包含 `event_id`、`case_id`、`aggregate_revision`、`occurred_at`、`source`、`schema_version`，並檢查事件去重。

| Event | 發布者 | 訂閱者 | 用途 |
|---|---|---|---|
| `transaction.created` | Mock Bank | 核心 API／行員 | 建立待關懷案件 |
| `transaction.updated` | Mock Bank | 核心 API／Agent | 更新交易快照 |
| `consent.granted` / `consent.revoked` | Core | ASR／Audit | 控制音訊輸入 |
| `transcript.partial` | ASR | 行員 UI | 暫時顯示；不得直接作為持久化確證 |
| `transcript.finalized` | ASR/Core | Agent/行員 UI | 觸發正式分析 |
| `evidence.updated` | Agent→Core | 行員／Admin | 更新事實、待查證與矛盾 |
| `warning.created` | Core Policy | 行員 UI | 顯示新的警示與依據 |
| `warning.updated` | Core Policy | 行員 UI | 去重、消除、替換警示 |
| `question.suggested` | Agent→Core | 行員 UI | 顯示下一問與理由 |
| `question.decided` | Teller | Agent/Audit | 採用／修改／拒絕 |
| `customer.prompt.created` | Teller/Core | Customer | 客戶端安全查證訊息 |
| `customer.response` | Customer | Teller/Core | 客戶端回應 |
| `review.requested` / `review.decided` | Core/Supervisor | 後台／行員 | 人工覆核 |
| `case.closed` | Teller/Core | Admin/Audit | 結案統計與追蹤 |
| `tool.denied` / `policy.blocked` | Policy | Admin/Audit | 安全事件 |

示意：

```json
{
  "event_id": "evt_000314",
  "schema_version": "1.0",
  "type": "warning.created",
  "case_id": "case_001",
  "aggregate_revision": 8,
  "sequence": 31,
  "occurred_at": "2026-11-26T09:00:00Z",
  "source": "nestjs-policy-engine",
  "data": {
    "warning_id": "warn_001",
    "severity": "HIGH",
    "status": "ACTIVE",
    "evidence_ids": ["e_tx_first_beneficiary", "e_turn_08"],
    "dedupe_key": "case_001:SECRECY_REQUEST:turn_08"
  }
}
```
