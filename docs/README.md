---
id: docs.readme
title: 饒炸165 文件導覽
version: 0.1
status: draft
last_updated: 2026-11-26
source: 新增
audience: [all]
tags: [index]
related: [index.yaml]
---

# 饒炸165 文件導覽

**饒炸165** 是面向銀行第一線的即時防詐調查 Agent：結合可疑交易、客戶對話、可信詐騙知識與查證工具，協助行員在匯款前釐清交易背景、提出適切問題、留下可稽核證據。

> 所有銀行資料、交易與風險訊號都是 **Synthetic／Mock**。本專案目前沒有任何銀行內部資料或正式授權。

## 目錄結構

```text
docs/
├── README.md                 ← 本頁
├── index.yaml                ← 機器可讀總索引：文件清單、Story 登錄表、政策 ID、Fixture
├── 00-overview/              為什麼做、做到哪裡
│   ├── product-vision.md     產品定位、問題陳述、核心假設 H1–H3
│   ├── scope.md              MVP vs Full Tech Prototype、三端責任
│   └── glossary.md           名詞對照
├── 10-policy/                ★ 不可違反的規則（正本）
│   ├── product-principles.md       PRN-xx 原則、INV-xx 系統不變條件
│   ├── compliance-and-privacy.md   CMP-xx 安全與法遵設計要求
│   ├── data-and-ai-governance.md   GOV-xx 資料／模型／評測治理
│   ├── communication-guidelines.md CLM-xx 不應宣稱、MSG-xx 客戶端措辭
│   └── regulatory-checklist.md     REG-xx 法規待查清單（未查證）
├── 20-domain/                業務模型
│   ├── roles-and-permissions.md    Persona 與角色邊界
│   ├── counter-session.md          ★ 臨櫃情境、輸入輸出、開案前流程
│   ├── sop-blueprint.md            SOP 結構藍圖（內容待發展）
│   └── case-lifecycle.md           主流程、案件／警示狀態機
├── 30-stories/               BDD User Stories（含 Gherkin）
│   ├── README.md             撰寫規範
│   ├── teller.md  customer.md  admin.md  platform.md
│   └── traceability.md       驗收總表
├── 40-scenarios/             Demo 劇本與測試資料
│   ├── demo-script.md
│   ├── fixtures.md
│   └── data-sources.md       資料來源登錄表
├── 50-architecture/          實作參考草案（非本階段決策範圍）
├── 60-quality/               NFR、評測計畫、DoD、依賴順序
├── 70-research/              外部研究與官方資料（RS-xx，標示核對等級）
│   ├── care-question-baseline.md  銀行公會關懷提問範本（SOP 基準）
│   ├── bank-practices.md          臺灣臨櫃阻詐現況與缺口
│   ├── supervisory-findings.md    金管會檢查重點／缺失、審計部報告
│   ├── evasion-scripts.md         詐團教長者應付行員的說詞與破解案例
│   └── elder-and-fraud-evidence.md 長者心理、付款習慣、詐騙交付管道
├── 90-decisions/
│   ├── ADR-001-counter-first.md  第一版以臨櫃為目標
│   ├── ADR-002-asr-taiwan-tongues.md 語音辨識採用 Taiwan-Tongues-ASR-CE（已被 ADR-003 取代）
│   ├── ADR-003-asr-breeze-26.md     語音辨識改用 Breeze-ASR-26
│   └── open-questions.md     OQ-xx 待決策問題
└── _archive/                 v0.1 原始單一規格書（唯讀保存）
```

## 依角色的閱讀路徑

| 你是… | 建議閱讀順序 |
|---|---|
| 第一次接觸 | product-vision → ADR-001 → counter-session → product-principles → case-lifecycle |
| 產品／PM | scope → 30-stories/* → open-questions → definition-of-done |
| 法遵／資安 | product-principles → compliance-and-privacy → data-and-ai-governance → regulatory-checklist |
| 工程 | product-principles → case-lifecycle → platform.md → 50-architecture/* → nfr |
| QA | 30-stories/* → fixtures → nfr → definition-of-done |
| Pitch／Demo | product-vision → communication-guidelines → demo-script → evaluation-plan |

## ID 慣例

| 前綴 | 意義 | 正本位置 |
|---|---|---|
| `T-` `C-` `A-` `S-` | User Story（行員／客戶／後台／平台） | `30-stories/` |
| `F-` | 測試 Fixture | `40-scenarios/fixtures.md` |
| `PRN-` `INV-` | 產品原則／系統不變條件 | `10-policy/product-principles.md` |
| `CMP-` | 法遵設計要求 | `10-policy/compliance-and-privacy.md` |
| `GOV-` | 資料與 AI 治理 | `10-policy/data-and-ai-governance.md` |
| `CLM-` `MSG-` | 對外宣稱／客戶端措辭 | `10-policy/communication-guidelines.md` |
| `REG-` | 法規待查項目 | `10-policy/regulatory-checklist.md` |
| `OQ-` | 待決策問題 | `90-decisions/open-questions.md` |

## 維護規則

1. 每個 `.md` 開頭都有 YAML front matter（schema 見 `index.yaml` 的 `front_matter_schema`）。
2. 新增、搬移、改名文件時，同步更新 `index.yaml`。
3. 政策內容只寫在 `10-policy/`，其他文件用 ID 引用，不重抄。
4. `_archive/` 只保存歷史版本，不要再修改。
