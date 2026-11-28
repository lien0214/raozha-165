---
id: domain.sop-blueprint
title: 臨櫃關懷 SOP Blueprint
version: 0.1
status: blueprint
last_updated: 2026-11-26
source: ADR-001 D9（2026-11-26）
audience: [product, engineering, legal]
tags: [domain, sop, blueprint]
related: [90-decisions/ADR-001-counter-first.md, 20-domain/counter-session.md, 30-stories/teller.md]
---

# 臨櫃關懷 SOP Blueprint

> ⚠️ **這只是結構藍圖，不是 SOP 內容。** 步驟名稱與內容都是佔位，須另外發展；正式使用前必須標示為 **Demo SOP**，不得暗示是任何真實銀行的正式流程。

## 目的

AI 的 Instruction pipeline 依照 SOP 運作：知道行員目前在哪一步、這一步要完成什麼、下一步是什麼。本文件先定義 **SOP 長什麼樣子**，讓 Story、資料結構與 UI 可以先對齊，內容之後再填。

## 每個步驟的欄位

| 欄位 | 說明 | 範例（佔位） |
|---|---|---|
| `step_id` | 穩定識別碼 | `SOP-STEP-02` |
| `name` | 步驟名稱 | 了解匯款用途 |
| `entry_condition` | 什麼情況進入這一步 | 已開案 |
| `goal` | 這一步要確認的資訊 | 用途、收款人關係 |
| `teller_instruction` | 顯示在行員頁的指示 | TBD |
| `suggested_questions` | AI 可推薦的提問方向（AI 可依對話調整措辭） | TBD |
| `customer_content` | 可推送給客戶螢幕的**已核准**內容（模板 ID） | TBD |
| `exit_condition` | 完成這一步的條件 | 已取得用途陳述並由行員確認 |
| `branches` | 依結果分流到哪一步 | 有疑點 → STEP-03；無疑點 → 結案 |
| `requires_supervisor` | 是否需要主管覆核 | false |
| `version` | SOP 版本（案件記錄使用的版本） | `demo-sop-0.1` |

## 骨架（佔位）

```text
[開案] → STEP-01 ？ → STEP-02 ？ → STEP-03 ？ → … → [結案]
                         └── 分流 ──┘
```

步驟數量、名稱與分流規則：**TBD**。

## AI 在 SOP 裡能做與不能做的事

| 可以 | 不可以 |
|---|---|
| 依對話判斷目前步驟的完成程度 | 自行跳過步驟或宣布步驟完成 |
| 建議下一步與提問 | 改寫 SOP 本身 |
| 建議推送給客戶的已核准內容 | 自行推送內容給客戶螢幕 |
| 標示需要主管覆核 | 自行代替主管做決定 |

## 發展 SOP 前需要回答的問題

- 參考依據：公開的防詐關懷提問資料？訪談實際行員？（見 `OQ-25`）
  - 已取得：銀行公會「臨櫃作業關懷客戶提問參考範本」，可作為基準問題集，見 [care-question-baseline](../70-research/care-question-baseline.md)。
- SOP 由誰撰寫、誰核准、版本怎麼管理？（可比照 `GOV-15` 風險規則版本化）
- 是否要依詐騙類型分支（假投資、假檢警、假客服…），還是共用一條主線？
