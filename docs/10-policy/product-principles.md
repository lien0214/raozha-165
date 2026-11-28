---
id: policy.principles
title: 產品原則與系統不變條件
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §0.3、§3.2、§3.3、§9.1、§10.1）
audience: [all]
tags: [policy, principle, invariant]
related: [10-policy/compliance-and-privacy.md, 10-policy/data-and-ai-governance.md, 20-domain/case-lifecycle.md]
---

# 產品原則與系統不變條件

> 本文件是**不可違反**的產品原則的唯一正本（canonical source）。其他文件引用時請用 ID（如 `PRN-01`），不要重抄內容。
> 任何 Story、設計或 Pitch 與本文件衝突時，以本文件為準；若要修改原則，需在 [open-questions](../90-decisions/open-questions.md) 記錄決策。

## 核心原則（原 §0.3）

| ID | 原則 | 說明 | 主要相關 Story |
|---|---|---|---|
| `PRN-01` | **人類最終決策** | Agent 只提出警示、問題與流程建議；不得自行執行轉帳、凍結真實帳戶、通知警政或對客戶作法律定性。 | T-07, T-08, S-04 |
| `PRN-02` | **風險不等於詐騙確證** | 每條警示均顯示「已觀察事實／推測／待查證項目」，不得把推測寫成確定事實。 | T-02, T-05, C-01, A-02 |
| `PRN-03` | **可追溯** | 每次警示、建議、查詢、人工接受／拒絕、案件結束均留下事件與版本資訊。 | T-07, T-09, A-05, S-10 |
| `PRN-04` | **最小權限與最少資料** | 僅取得案件需要的資料；錄音／轉錄需遵循現場告知、同意、內部規範與適用法令。不得因為是 Demo 就使用真實客戶個資。 | T-03, T-12, C-06, A-07 |
| `PRN-05` | **優雅降級** | ASR、模型、知識庫任一失效，不應阻止行員執行既有人工流程。 | S-07, A-11 |
| `PRN-06` | **公開資料與合成資料分離** | 本次沒有華南內部資料或專屬 API；銀行系統、歷史交易與雷神風險訊號只能用明確標示的 Mock／Synthetic Adapter 展示。 | T-01, S-01, S-02 |
| `PRN-07` | **不設計「扮成銀行」的外部登入頁** | 客戶端應是明示的 Demo／受銀行核准介面，不蒐集真實網銀密碼、OTP 或完整敏感證件資訊。 | C-03, C-07, C-10 |

## 系統不變條件（Invariants）

這些條件是上述原則落到系統行為上的具體約束，原本散落在狀態機與架構章節。

| ID | 不變條件 | 來源 |
|---|---|---|
| `INV-01` | 已關閉案件不能無痕重開；需使用 `case.reopened` 並留下操作者與原因。 | 原 §3.2 |
| `INV-02` | 未經同意不得錄音；文字手動輸入可以在符合告知與業務規則下繼續。 | 原 §3.2 |
| `INV-03` | 不以 LLM 輸出字面上的 `<warning/>` 當成可信事件。模型輸出結構化 `warning_proposal`，由 Core 驗證後才發布 `warning.created`；串流暫態標記不是授權／稽核依據。 | 原 §3.3 |
| `INV-04` | `PROPOSED` 狀態的警示不可直接對客戶顯示。 | 原 §3.3 |
| `INV-05` | 核心 API（`apps/api`，FastAPI 的 session 引擎）是金融業務狀態與授權的唯一決策入口；AI Service 只提出建議、取得授權的只讀工具資料，不直接變更帳戶或執行實際金融動作。 | 原 §9.1 |
| `INV-06` | 稽核事件為追加式（append-only），不提供無痕修改或刪除。 | 原 §9.3、A-05 |
| `INV-07` | 不得僅因高齡、口音、臺語、言語遲疑等特徵就標示為詐騙；必須有可說明的交易／對話線索。 | 原 §10.1 |
| `INV-08` | 客戶陳述不會自動升級為「已獨立查證事實」；陳述與外部確認必須分開標示。 | S-03 |
| `INV-09` | 「建議」與「實際執行」分開記錄；Agent 不得自動標記「主管已同意」或自主對外通知。 | T-08, C-09, 原 §10.1 |

## 延伸閱讀

- 法遵與隱私要求 → [compliance-and-privacy.md](compliance-and-privacy.md)
- 資料與 AI 治理 → [data-and-ai-governance.md](data-and-ai-governance.md)
- 對外用語規範 → [communication-guidelines.md](communication-guidelines.md)
- 尚待法務確認的法規項目 → [regulatory-checklist.md](regulatory-checklist.md)
