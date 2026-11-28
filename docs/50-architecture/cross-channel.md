---
id: arch.cross-channel
title: 跨通路接力：臨櫃發現的風險，交給網銀／ATM／電話接手
version: 0.1
status: draft
last_updated: 2026-11-29
source: 新增（2026-11-29 討論：「跨通路設計也可以 design 一下」）
audience: [product, engineering, legal]
tags: [cross-channel, risk, telephony, design]
related: [50-architecture/agent-design.md, 50-architecture/telephony.md, 50-architecture/domain-model.md, 10-policy/compliance-and-privacy.md]
---

# 跨通路接力

## 問題

臨櫃勸阻成功，不代表錢就安全了。詐騙集團會讓長輩**換一條路**再試一次：

- 隔天改用網銀、手機銀行或 ATM 轉帳（這些通路沒有行員可以問）。
- 換一家分行，或過幾天再來同一家（換了一位不知情的行員）。
- 同一個人頭帳戶，同一天在好幾家分行收錢。

單一櫃台只看得到眼前這一件。跨通路接力要做的是：**櫃台看到的風險，其他通路也知道；其他通路攔下來的交易，有人可以打電話接手關心。**

## 設計原則

1. **還是只有 users + events**：風險標記、通報、待撥電話都是 events，狀態用 views 推導，跟現有設計一致（見 `domain-model.md`）。
2. **標記會過期、人可以解除**：不是黑名單。預設 72 小時（跟「3 天後電話關懷」對齊），電話關懷確認安全、主管核准後就解除。
3. **只傳理由代碼，不傳對話**：其他通路只拿到「風險等級＋理由代碼＋收款帳戶」，看不到逐字稿。
4. **其他通路也只是「暫停＋找人」**：不自動拒絕客戶，交易先暫緩，由行員打電話確認（電話端口見 `telephony.md`）。

## 事件

| event | 誰產生 | payload（重點） |
|---|---|---|
| `risk.flagged` | 臨櫃結案（撤回、暫緩、主管暫緩）時由 session 產生 | `level`（watch／hold）、`reasons`（話術特徵代碼）、`payee_id`、`expires_at`、`source_session` |
| `risk.cleared` | 電話關懷結果「客戶安全」＋主管核准 | `by`、`reason` |
| `channel.transfer.requested` | 網銀／手機／ATM（demo 用模擬端點） | `channel`、`amount`、`payee_id`、`account` |
| `channel.transfer.held` | 風險檢查後暫停 | `reason`、`flag_seq` |
| `phone_task.created` | 交易被暫停時 | `customer_id`、`context`（上次臨櫃摘要）、`due_at` |
| `phone_task.started` | 行員從待撥清單開始電話服務 | `session_id`（channel = phone） |

## Views

- **`customer_risk`**：每位客戶目前有效的風險標記（最新一筆 `risk.flagged`、還沒過期、沒有被 `risk.cleared`）。
- **`payee_watch`**：收款帳戶在過去 7 天出現在幾個不同的 session、幾個不同的櫃台，以及其中有幾次被偵測到話術特徵。出現 ≥ 2 次就在**任何通路**提醒，並自動草擬警示帳戶通報。
- **`phone_tasks`**：待撥的電話（`phone_task.created`，還沒有對應的 `phone_task.started`）。

## 流程

```
Day 0  臨櫃：客戶說要給外孫買房 → 開案 → 客戶撤回
        └─ 結案 → risk.flagged（watch，SECRECY+SAFE_ACCOUNT，收款帳戶 P0012，72h）
                 followup.scheduled（3 天後電話關懷）

Day 1  網銀：同一位客戶轉 30 萬給 P0012
        └─ 風險檢查：customer_risk 有效 + 同一收款帳戶 → channel.transfer.held
                 phone_task.created（附上 Day 0 的摘要）
        └─ 主管端「待撥電話」出現一筆

        行員從待撥清單按「撥打」→ 開一個電話服務（channel = phone）
        └─ 透過電話端口（Twilio）通話，AI 一樣聽、一樣提示；畫面上直接帶出 Day 0 的特徵
        └─ 客戶仍堅持 → 主管覆核 → 通知指定聯絡人（LINE／模擬家人手機）

同時   另一家分行有人要匯給 P0012 → payee_watch 次數 ≥ 2 → 該櫃台的行員一開始服務就看到提醒
```

## 風險檢查規則（第一版，決定性）

| 條件 | 結果 |
|---|---|
| 有效標記（hold）＋任何對外轉帳 | 暫停＋待撥電話 |
| 有效標記（watch）＋轉給同一收款帳戶，或首次往來且 ≥ 3 萬 | 暫停＋待撥電話 |
| 收款帳戶在 `payee_watch` ≥ 2 次 | 暫停＋待撥電話＋通報草稿 |
| 其他 | 放行（照常記錄） |

規則刻意簡單，跟臨櫃的觸發條件（`repo.assess`）放在同一個地方維護；之後可以把這張表也搬進 SOP 圖（見 `agent-design.md`）。

## API（草案）

| 方法 | 路徑 | 用途 |
|---|---|---|
| GET | `/api/customers/{id}/risk` | 其他通路查詢有效標記（只回等級、理由代碼、到期時間） |
| POST | `/api/channels/{channel}/transfers` | **demo 用的模擬端點**：網銀／手機／ATM 送出轉帳 → 回 `allowed` 或 `held` |
| GET | `/api/phone-tasks` | 主管端「待撥電話」 |
| POST | `/api/phone-tasks/{id}/start` | 開一個電話服務，帶入上次臨櫃的摘要 |
| POST | `/api/customers/{id}/risk/clear` | 主管解除標記（需要理由） |

## Demo 劇本

1. 櫃台 01：客戶 C0075 要匯 80 萬給首次往來帳戶 → 開案 → 撤回 → 結案。
2. 首頁的「模擬網銀」頁：同一位客戶轉 30 萬給同一個帳戶 → 畫面顯示「這筆交易需要銀行確認，我們會打電話給您」。
3. 主管端「待撥電話」出現一筆 → 行員按撥打 → 電話服務（有 Twilio 就真的打給組員手機；沒有就用打字模擬）。
4. 客戶仍堅持 → 主管覆核 → 組員的 LINE（或模擬家人手機頁）收到通知。

## 待確認（法遵）

- 跨通路共用風險標記、暫停網銀交易的依據與告知義務：見 `10-policy/regulatory-checklist.md`，需要對照《存款帳戶及其疑似不法或顯屬異常交易管理辦法》等規範，**未確認前不宣稱符合任何法規**。
- 標記的保存期限與客戶申訴管道。
- 跨行（他行帳戶）的資訊共享不在本設計範圍。

## 實作順序

1. 結案產生 `risk.flagged`；`customer_risk`、`payee_watch` views；`GET /risk`。
2. 模擬網銀端點與頁面；暫停 → `phone_task.created`。
3. 主管端「待撥電話」分頁 → 開電話服務（沿用 `channel = phone`、口頭同意、電話端口）。
4. `payee_watch` 接到開始服務時的交易訊號（`repo.assess`）。
