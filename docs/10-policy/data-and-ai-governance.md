---
id: policy.data-ai-governance
title: 資料與 AI 治理
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §9.5、§11.2、§13、S-02、S-03、S-05、S-08、S-09、A-04、A-08、A-09）
audience: [engineering, risk, qa]
tags: [policy, data-governance, ai-governance, evaluation]
related: [10-policy/product-principles.md, 60-quality/evaluation-plan.md, 40-scenarios/fixtures.md]
---

# 資料與 AI 治理

> 本文件把原規格中散落於 Story、架構與評測章節的資料／AI 治理規則集中整理。條文本身的出處標在每列最後。

## 資料分類與來源

| ID | 規則 | 出處 |
|---|---|---|
| `GOV-01` | 所有銀行資料（客戶、帳戶、交易、風險訊號）一律為 Synthetic／Mock，且 UI 需明示。 | `PRN-06`, T-01 |
| `GOV-02` | 未知數值使用 `null` 與 `missing_reason`，不得捏造平均金額或既往習慣。 | S-02, T-02 |
| `GOV-03` | 不得使用隨機生成的風險分數冒充經校準模型結果。 | S-02 |
| `GOV-04` | 公開中文詐騙對話僅使用授權允許的來源；繁簡轉換需記錄 transformation，不假裝是臺灣真實資料。 | 原 §11.2 |
| `GOV-05` | 知識庫只檢索 `ACTIVE`、來源可信、版本可追的內容；來源失效需撤稿（`INACTIVE`），過去引用仍可稽核。 | A-03, A-09 |

## 測試資料隔離

| ID | 規則 | 出處 |
|---|---|---|
| `GOV-06` | `hidden_simulator_truth` 只能讓測試模擬器與離線評分讀取，**不得送進正式行員 Agent Prompt 或 Transaction Feature API**（避免答案洩漏給模型）。 | 原 §13 |
| `GOV-07` | 避免自我驗證：同一模型不得同時生成案例、模擬客戶回答並替 Agent 評分。需固定測試案例、保存種子與版本，並以人工評分和不同模型／規則交叉比對。 | 原 §11.2 |
| `GOV-08` | 不得用測試集反覆調整後仍宣稱為獨立驗證。 | A-10 |

## 標籤與回饋

| ID | 規則 | 出處 |
|---|---|---|
| `GOV-09` | 行員人工判斷標記為 `label_source = human_report`；不得自動升級為 `confirmed_fraud` 或寫入金標測試集。 | S-09 |
| `GOV-10` | 證據需區分「客戶陳述」與「外部驗證」；矛盾陳述兩筆皆保留，不刪除不利於目前假設的內容。 | S-03 |

## 模型輸出與風險呈現

| ID | 規則 | 出處 |
|---|---|---|
| `GOV-11` | 模型輸出只能是結構化 proposal，須通過 Schema、Evidence Link、RBAC、Policy 驗證才發布；引用不存在的證據 → `validation.failed`。 | S-05, `INV-03` |
| `GOV-12` | MVP 風險採 `UNKNOWN / LOW / MEDIUM / HIGH` 等級與可解釋 reason codes。若顯示數值，須註明是 Demo 規則分數還是經獨立資料校準的機率；**未校準不得寫「87% 詐騙機率」**。 | 原 §9.5 |
| `GOV-13` | 對話、外部文件一律視為非可信資料（Prompt Injection 防護），不得改變 Policy、工具權限或直接送出客戶通知。 | S-08, `CMP-05` |
| `GOV-14` | Agent 工具僅限 read-only scopes；`transfer_funds`、`freeze_account` 等動作由 Tool Gateway 拒絕並產生 `tool.denied`。 | S-04 |

## 版本治理

| ID | 規則 | 出處 |
|---|---|---|
| `GOV-15` | 風險規則、Prompt、模型、知識條目皆版本化；`DRAFT` 版本不得在發布前影響線上分析。 | A-04, A-08 |
| `GOV-16` | 既有案件保留其使用的規則／Prompt 版本識別；回滾只影響新案件。 | A-04, A-08 |
| `GOV-17` | 知識內容發布需審核，不得由單人繞過已定義的發布審核。 | 原 §2, A-09 |
