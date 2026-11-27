---
id: quality.nfr
title: 品質需求與非功能性 BDD（NFR）
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §10）
audience: [engineering, qa]
tags: [nfr, security]
related: [10-policy/compliance-and-privacy.md]
---

# 品質需求與非功能性 BDD（NFR）

**以下數值是工程設計目標／驗收門檻候選值，不是現有系統實測績效或銀行服務承諾；團隊可根據實驗調整。**

| 類別 | 初步目標 | 驗證方式 |
|---|---|---|
| 即時性 | final transcript 到警示顯示之 `p95 ≤ 3 秒`（在定義的測試負載下） | Event timestamps／負載測試 |
| 介面延遲 | Mock API 一般查詢 `p95 ≤ 500ms`（不含外部模型） | API Load Test |
| 重複事件 | 相同 `event_id` 重送不得造成重複 Side Effect | Idempotency Tests |
| 資料一致性 | 交易、案件、警示有 revision 與事件排序策略 | Replay／Race Tests |
| 降級能力 | Agent／ASR 不可用時仍能人工建案、記錄與結案 | Fault Injection |
| 安全 | 跨角色與跨案件存取必須被拒絕 | RBAC／IDOR Tests |
| 說明品質 | 顯示的每個具體風險理由都能回指某項證據或已版本化規則 | Evidence Grounding Evaluation |
| 客戶端 | 手機基本可用、主要控制項可鍵盤操作、文字可放大 | UX／Accessibility Tests |
| 稽核 | 每次人工覆核、警示狀態改變、政策發佈均可追蹤 | Audit Replay |
| 資料治理 | 適用的授權狀態、用途、期限可以查詢與執行 | Privacy Workflow Tests |

```gherkin
Feature: 非功能性與安全性驗收
  Scenario: 文字分析延遲
    Given 固定的測試資料與指定併發負載
    When 系統處理 N 筆 finalized transcript 事件
    Then p95 從 transcript.finalized 到 warning.created 的延遲應符合核准門檻
    And 報告應列出模型 Provider 與測試環境

  Scenario: 強制跨案件存取
    Given User A 沒有 Case B 的存取權
    When User A 直接請求 Case B 的 REST 或 WebSocket
    Then 應拒絕存取並留下安全稽核

  Scenario: Agent 服務中斷
    Given Agent 服務不可用
    When 行員正在處理案件
    Then 人工工作流程仍應可操作
    And 系統不得以舊警示冒充最新分析結果
```
