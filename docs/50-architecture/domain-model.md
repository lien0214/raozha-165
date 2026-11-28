---
id: arch.domain-model
title: 資料模型：users + events
version: 0.3
status: draft
last_updated: 2026-11-29
source: 2026-11-28 產品討論（「資料上只存 user 跟 event」）
audience: [engineering]
tags: [entity, data-model, event-sourcing]
related: [20-domain/case-lifecycle.md, 50-architecture/agent-and-event-contract.md, 40-scenarios/fixtures.md]
---

# 資料模型：users + events

資料庫只有兩張表：
- **`users`**：人。
- **`events`**：發生過的事，只新增、不修改。

帳戶餘額、熟客基準、收款帳戶狀態都從 events 推導（views）。案件狀態也一樣，不另外存表。

實作：[db/migrations/0001_init.sql](../../db/migrations/0001_init.sql)。模擬資料：[db/seed/](../../db/seed/)。

## 為什麼這樣設計

- **稽核就是重播。** 行員每一步、AI 每一次建議都是 event。結案時要整理成關懷提問表，或主管要回看經過，直接依 `seq` 重播就好（`GOV`：不得無痕覆寫）。
- **demo 的狀態本來就是事件流。** v0.1.0 的確認事項、Do Now、逐字稿都是「對話中發生了什麼」，用 event 表示最直接。
- **表少，維護成本低。** 只有一個人開發，不需要先設計十幾張表。

## `users`

| 欄位 | 說明 |
|---|---|
| `id` | `C0001` 客戶、`R0001` 家人、`P0001` 收款人、`S0001` 行員 |
| `kind` | `customer` \| `relative` \| `counterparty` \| `staff` |
| `name`, `gender`, `birth_date` | 年齡用 `birth_date` 算，不存 |
| `language` | 常用語言 `zh` \| `nan`（台語）\| `hak` \| `en`，對應 ASR 的語言代碼 |
| `phone_masked`, `area` | 只到縣市區 |
| `profile` | jsonb，依 kind 而異（見下表） |
| `synthetic` | 一律 `true`；check constraint 不允許 `false` |

| kind | `profile` 內容 |
|---|---|
| `customer` | `accounts[]`（`no`、`type`、`bank_code`、`opened`）、`relatives[]`（`user_id`、`relation`、`designated_contact`）、`lives_alone`、`digital_literacy`、`channels[]`、`branch` |
| `relative` | `relation_to[]`（`user_id`、`relation`）、`accounts[]`（部分人有） |
| `counterparty` | `category`（`personal` \| `business`）、`business_type`、`accounts[]` |
| `staff` | `role`（`teller` \| `supervisor`）、`branch` |

**家人和收款人也是 user**，所以可以直接比對「說的家人」和「收款人戶名」是不是同一個人。這是羅東案的破解方式（`RS-23`）。

## `events`

| 欄位 | 說明 |
|---|---|
| `seq` | 全域順序，重播用 |
| `event_id` | uuid，去重用 |
| `type` | 見下表 |
| `user_id` | 這件事是關於誰 |
| `actor_id` | 誰做的；`null` 代表系統或 AI |
| `channel` | `counter` \| `atm` \| `netbank` \| `mobile` \| `phone` \| `system`。目前只做臨櫃，但每筆都記管道 |
| `session_id` | 同一次臨櫃服務的事件歸成一組 |
| `occurred_at` / `recorded_at` | 發生時間／寫入時間 |
| `payload` | jsonb |

**金流 payload 慣例：**`{"account", "amount"（正數）, "direction": "in" | "out"}`。轉帳另加 `counterparty_id`、`to_account`、`to_name`、`purpose_stated`。

**只新增：**trigger 會擋掉 `UPDATE` 和 `DELETE`。要更正就新增一筆更正事件。

### 目前使用的 event type

| 類別 | type | 備註 |
|---|---|---|
| 帳務 | `account.opened`、`balance.carried_forward`、`deposit`、`withdrawal`、`transfer`、`bill_payment` | `balance.carried_forward` 是模擬資料的期初餘額 |
| 風控 | `account.flagged`、`account.unflagged` | payload `status`：`alert`（警示帳戶）\| `suspicious`（疑似） |
| 關懷紀錄 | `care_check.recorded` | 銀行公會範本欄位（`RS-01`）：`knows_payee`、`purpose`、`other`、`result` |

### 下一階段會加的 type（臨櫃服務）

`session.started`、`consent.granted`、`trigger.fired`、`transcript.partial`（不落地）、`transcript.finalized`、`ai.suggestion`、`goal.updated`、`teller.decision`、`customer.prompt.sent`、`customer.response`、`review.requested`、`session.closed`。欄位沿用 [agent-and-event-contract](agent-and-event-contract.md)。

## Views

| View | 用途 |
|---|---|
| `account_balances` | 每個帳戶目前餘額、最後異動時間 |
| `customer_baselines` | 熟客基準：近 365 天的流出次數、最大金額、p95、轉帳次數、臨櫃次數 |
| `counterparty_status` | 收款帳戶目前狀態（以最新一筆 flag 事件為準） |
| `first_transfers` | 客戶與每個收款人第一次往來的時間和次數，用來判斷「首次往來」 |
| `counter_transactions` | 每次臨櫃（或電話）服務的交易最後狀態：pending／posted／cancelled／held（0002） |
| `followups` | 3 天後電話關懷：排定與完成（0002） |
| `report_drafts` | 警示帳戶通報草稿與送出狀態（0002） |
| `pattern_outcomes` | SOP 回饋：話術特徵 × 案件結果（0002） |
| `proposal_feedback` | SOP 回饋：AI 每種提議被採用／拒絕的次數（0002） |
| `notifications` | 通知指定聯絡人與各管道送達結果（0003） |

交易真的入帳時，session 會寫入跟 seed 相同格式的金流事件（`transfer`、`withdrawal`…），所以餘額、熟客基準、首次往來會跟著變；撤回或暫緩不寫金流事件。

資料量變大時，再把常用的 view 改成 materialized view 或另外建投影表，不影響 events。

## 標準答案不進資料庫

`db/seed/out/scenarios.json`（產生的檔案，不進 git） 記錄每位客戶「今天來臨櫃要辦的事」（`request`），以及標準答案（`hidden`：詐騙類型、是否被教過說詞、矛盾點）。

這份檔案只給模擬器和離線評分讀取，**不進資料庫、不給 API**。所以行員端 Agent 不可能讀到答案（[fixtures](../40-scenarios/fixtures.md)「重要隔離」）。

## 模擬資料（seed=165）

| 組別 | 人數 | 說明 |
|---|---|---|
| 65 歲以上、正常 | 55 | 今天來辦一般業務（領錢、繳費、補摺） |
| 65 歲以上、被詐騙中 | 15 | 假投資 9（裝修、頭期款、姪子急用、國外房地產）、假檢警 3、假親友 2、解除分期 1 |
| 65 歲以上、看起來可疑但正常 | 5 | 真裝修、真幫家人付頭期款、真買車、安養中心保證金、結婚紅包 |
| 64 歲以下 | 25 | 對照組 |

另外有這些人和資料：
- **家人 283 位**：子女依父姓，外孫另一個姓。指定聯絡人約佔長者一半。
- **行員 4 位。**
- **收款人 33 個**：8 家公司，以及 25 個人頭帳戶。人頭帳戶中，6 個是警示帳戶，4 個是疑似帳戶，15 個還沒被列管，要靠對話才找得出來。
- **事件約 6,100 筆**，涵蓋 12 個月：年金或薪資入帳、繳費、領現、轉帳給家人。部分假投資受害者在過去 1～2 個月已經先小額匯過一筆給同一個人頭。

名字依年代分組：長者用 1950～80 世代的名字，子女與行員用 1980 後，孫輩與人頭帳戶戶名用 2000 後。

## 與舊草案（v0.1）的對應

| 舊 entity | 現在在哪裡 |
|---|---|
| `Customer`、`BankAccount`、`Beneficiary` | `users`（account 放 `profile.accounts`） |
| `Transaction` | `events`（`transfer`、`withdrawal`…） |
| `Case`、`ConversationSession` | `session_id` 底下的 events，狀態用重播推導 |
| `TranscriptTurn`、`Evidence`、`Hypothesis`、`Warning`、`AgentAction` | `events` |
| `CustomerPrompt`、`ReviewTask`、`AuditEvent` | `events` |
| `KnowledgeArticle` | 這一階段不做 |
| `EvaluationRun` | 離線評分，不進正式資料庫 |
