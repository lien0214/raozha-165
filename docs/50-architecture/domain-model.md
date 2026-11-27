---
id: arch.domain-model
title: 核心 Domain Entities（參考草案）
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §9.3）
audience: [engineering]
tags: [entity, data-model]
related: [20-domain/case-lifecycle.md]
---

# 核心 Domain Entities（參考草案）

| Entity | 核心欄位（示意） | 關係與不變條件 |
|---|---|---|
| `Customer` | `id`, `display_name`, `preferred_language`, `demo_flag` | 僅 Mock 身分；不放真實銀行認證資料 |
| `BankAccount` | `id`, `customer_id`, `masked_account`, `type` | 屬於單一 Mock 客戶 |
| `Beneficiary` | `id`, `alias`, `bank_code`, `masked_account`, `first_seen_at` | 首次往來依交易事件推導 |
| `Transaction` | `id`, `from_account_id`, `beneficiary_id`, `amount`, `currency`, `purpose`, `status`, `created_at` | 狀態變化必須合法且具版本 |
| `Case` | `id`, `customer_id`, `transaction_id`, `status`, `assignee_id`, `revision` | 一個交易可依規則形成關聯案件；不得無痕覆寫 |
| `ConversationSession` | `id`, `case_id`, `consent_state`, `started_at`, `ended_at` | 無授權不得錄音；允許手動文字來源 |
| `TranscriptTurn` | `id`, `session_id`, `speaker`, `text`, `is_final`, `revision`, `confidence`, `timestamp` | 不確定語者標為 UNKNOWN；修正保留版本 |
| `Evidence` | `id`, `case_id`, `kind`, `source_ref`, `excerpt`, `confidence`, `verification_status` | 每條證據可回溯來源；區分陳述與外部確認 |
| `Hypothesis` | `id`, `case_id`, `type`, `supporting_evidence`, `contradictions`, `status` | 可以是 UNKNOWN；不可只存單一類別 |
| `Warning` | `id`, `case_id`, `severity`, `reason_codes`, `evidence_ids`, `status`, `revision` | 必須經 Policy Validation，具去重鍵 |
| `AgentAction` | `id`, `case_id`, `type`, `payload`, `agent_version`, `status` | 建議與實際執行分開記錄 |
| `CustomerPrompt` | `id`, `case_id`, `template_id`, `approved_by`, `status`, `expires_at` | 未經核准不顯示敏感客戶端內容 |
| `ReviewTask` | `id`, `case_id`, `requested_by`, `reviewer_id`, `decision`, `status` | 真正決定只能由適當角色提出 |
| `KnowledgeArticle` | `id`, `source_url`, `published_at`, `reviewed_at`, `status`, `version` | 只檢索 ACTIVE、可信、版本可追的內容 |
| `AuditEvent` | `event_id`, `actor`, `case_id`, `action`, `payload_hash`, `created_at` | 追加式紀錄，不提供無痕修改 |
| `EvaluationRun` | `id`, `dataset_version`, `agent_version`, `baseline`, `metrics` | Mock 結果與真實績效嚴格隔離 |
