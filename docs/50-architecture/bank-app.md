---
id: arch.bank-app
title: 手機銀行 app（模擬）與電話通路：轉帳暫停 → 行員打電話關懷
version: 0.2
status: draft
last_updated: 2026-12-01
source: 2026-11-29 討論：「mock 一個網路銀行的手機 app，把走通話的路線做在那裡；行員介面不變」「暫停條件用有據可查的規則，不用樹模型」
audience: [product, engineering]
tags: [mobile, cross-channel, telephony, hold-rules]
related: [50-architecture/cross-channel.md, 50-architecture/telephony.md, 50-architecture/guided-care.md]
---

# 手機銀行 app（模擬）與電話通路

## Demo 主線

```
第 0 天  臨櫃：客戶要領現交給「專員」→ 引導提問 → 客戶撤回 → 結案
          └─ risk.flagged（watch，72 小時）
第 1 天  手機銀行 app：同一位客戶轉 30 萬給新收款人
          └─ 暫停規則命中 → channel.transfer.held、phone_task.created
          └─ app 顯示「需要跟您確認一下，行員會打電話給您；確認之前錢不會轉出去」
派單     閒置櫃台跳出「待撥電話」通知（像叫車接單：同時通知所有閒置櫃台，先接先得；略過只對自己隱藏）
行員     接單 → 開電話服務（channel = phone）→ 客戶的 App 響鈴 → 接聽後系統內通話
         原本的畫面：交易訊號帶出「手機銀行暫停：…」與第 0 天的摘要；口頭同意 → 先問清楚 → 有疑點才處置
         （念案例 → 問家人 → 邀 165 專員加入三方通話；見 guided-care.md）
結果     撤回／暫緩／照辦 → transaction.*（ref = 轉帳編號）→ app 自動更新成「已取消（錢還在帳戶裡）」等
```

## 元件

| 部分 | 位置 | 說明 |
|---|---|---|
| 手機銀行 app | `apps/bank-app`（Expo React Native） | 虛構的「示範銀行」。登入（選模擬客戶）、首頁、轉帳、確認、結果（每 3 秒更新） |
| 暫停規則 | `apps/api/src/raozha_api/hold_rules.py` | 5 條決定性規則，每條附依據與出處；`GET /api/hold-rules` |
| 手機銀行 API | `apps/api/src/raozha_api/mobile.py` | `/api/mobile/...`、`/api/phone-tasks`、`/api/customers/{id}/risk` |
| 狀態 | `db/migrations/0004_cross_channel.sql` | `customer_risk`、`payee_watch`、`mobile_transfers`、`phone_tasks` views |
| 派單 | `apps/api/src/raozha_api/dispatch.py` | 記憶體裡的派單（每 2 秒整理一次）；之後換成正式的排隊服務只要換這個 module。客戶正在跟某個櫃台通話時，他的其他待撥電話先不派（同一位客戶同時只能有一通） |
| 系統內通話 | `apps/api/src/raozha_api/calls.py`；`/api/counters/{code}/call`（行員）、`/api/mobile/{cid}/ws`（App） | 雙向轉送 16 kHz PCM16；客戶同意錄音後才連 ASR，連不上或斷線每 3 秒重試；通話列顯示逐字稿狀態 |
| 165 模擬席位 | `apps/web/app/desk165`；`/api/desk165/ws` | 三方通話：行員核准「邀 165 加入」→ 席位收到邀請（含案件摘要、疑點）→ 接聽 → 三方各自聽到另外兩方的混音（每 20 ms 一包）；專員的話進逐字稿；專員記下說明結果，行員畫面同步。**示範用，不是真的 165** |
| 主管端 | `apps/web/app/admin` 「待撥電話」分頁 | 唯讀：看通知中／已接單（主管不指派） |
| 行員端 | 派單通知卡、通話列（`lib/call.ts`） | 其他畫面不變（口頭同意、phone 通路） |

## 暫停規則（v1）

不用模型：沒有公開的交易層級資料（165 儀錶板沒有開放下載；data.gov.tw 只有 PDF 概況），用模擬資料訓練只會學回我們自己寫的規則。每一條都要能在報告時說出依據。

| 代碼 | 條件 | 依據 |
|---|---|---|
| `COUNTER_HOLD` | 72 小時內臨櫃主管覆核後暫緩 → 任何轉帳 | 跨通路接力設計；72 小時對齊結案後 3 天電話關懷 |
| `COUNTER_WATCH` | 72 小時內臨櫃撤回／暫緩 → 轉給同一收款人，或新收款人 3 萬元以上 | 同上 |
| `PAYEE_LISTED` | 收款帳戶已列警示或疑似人頭 | 金管會「約定轉入帳號灰名單通報平台」（113 年 4 月上線首月關懷 6,170 筆，1,196 筆未續辦） |
| `PAYEE_MANY` | 個人帳戶 7 天內有其他客戶轉入或要求轉入（公司行號不算） | 灰名單平台以「被約定次數」為風險資訊 |
| `ON_CALL_TRANSFER` | 轉帳當下手機正在通話（App 用 iOS CallKit 只回報是／否） | 業者資料：操作時正在通話在詐騙樣本中約為正常的 30 倍（BioCatch，業者數據）；國內已有銀行 App 通話中轉帳提醒 |
| `ELDER_NEW_LARGE` | 60 歲以上、首次往來、金額 ≥ 3 萬且高於過去一年最高與 P95 的 3 倍 | 內政統計通報（115 年 1–6 月）：60 歲以上被害人以投資詐欺最多；刑事局 114 上半年假檢警每案平均財損近 200 萬 |

公開資料能支持的只有年齡、性別、手法比例；網銀／ATM／臨櫃各自占比、金額分布、時段都沒有公布，所以門檻沿用臨櫃觸發條件，不另外編造。

### App 操作訊號（C-12）

App 轉帳時一起送 `signals`（只有彙總值）：`on_call`（是否通話中，`modules/call-state` 原生模組）、`pasted_account`（收款帳號是不是一次貼上）、`confirm_ms`（在確認頁停多久）、`app_switches`（途中切到別的 App 幾次）、`amount_edits`。

- 只有 `on_call` 會單獨暫停（`ON_CALL_TRANSFER`）；其他只當佐證。
- 電話服務時，行員的交易訊號會列出「手機銀行操作：…」；疑點特徵：通話中 → `ON_CALL`，貼上帳號又猶豫或切 App → `APP_COACHED`。
- 不送原始觸控軌跡、按鍵時間序列、通話對象或內容。示範銀行自己的 App 內通話不走 CallKit，不會被算成「通話中」。

給客戶看的只有「需要跟您確認一下」，不顯示規則內容（避免被詐團教客戶怎麼繞過，也避免指控語氣）。

## App 內語音通話（M3）

行員接單 → App 跳出來電畫面（示範銀行 App 內來電，不是一般電話）→ 接聽 → 雙向語音走 WebSocket：

- 客戶聲音：App 麥克風（`@speechmatics/expo-two-way-audio`：16 kHz PCM16、iOS 回音消除）→ api → 行員瀏覽器播放＋`asr.pump`
- 行員聲音：瀏覽器麥克風 → api → App 播放＋`asr.pump`
- 同意錄音之前只轉送、不送 ASR；結案或任一方掛斷就結束通話
- 165 三方通話：兩方時直接轉送；165 席位加入後改成伺服器混音（`calls.Mixer`），App 不用改（收到的還是一路 PCM）
- 行員建議戴耳機（瀏覽器播放的聲音不一定會被回音消除）
- 還沒做：降到 8 kHz 模擬電話音質（`telephony.md` 的實測）

原生音訊模組 Expo Go 不支援，要用本機編譯（`npx expo run:ios --device --configuration Release`）。

## 在手機上跑

```bash
make up-lan                         # api 開放給區網（只放模擬資料；不要在公共 Wi-Fi 上開）
cd apps/bank-app && npm install
EXPO_PUBLIC_API_URL=http://<電腦的區網 IP>:8000 npx expo start   # iPhone 用 Expo Go 掃 QR code
npx expo start --web                # 沒有手機時，用瀏覽器預覽（localhost:8081）
```

## 待確認（法遵）

- 暫停網銀轉帳、跨通路共用風險標記的依據與告知義務：見 `cross-channel.md`，未確認前不宣稱符合任何法規。
