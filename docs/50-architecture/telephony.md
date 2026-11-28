---
id: arch.telephony
title: 電話與通知端口：Twilio 電話、LINE 通知、模擬家人手機
version: 0.1
status: draft
last_updated: 2026-11-29
source: 新增（2026-11-29 討論：「A 要有辦法可以串接電話」「做一版 WhatsApp 或 LINE 的，現場 demo 用」）
audience: [engineering, product]
tags: [telephony, twilio, line, notification, asr]
related: [50-architecture/asr.md, 50-architecture/cross-channel.md, 50-architecture/agent-design.md]
---

# 電話與通知端口

## 結論

| 需求 | 做法 | 狀態 |
|---|---|---|
| 電話服務（網銀攔下後撥電勸阻） | **Twilio Programmable Voice + Media Streams**：通話接到行員電話，同時把雙方聲音即時串流給我們，走跟臨櫃麥克風一模一樣的 ASR → 規則 → 事件 | ✅ 程式完成、測試通過；上線需要 Twilio 帳號與對外網址 |
| 通知指定聯絡人 | 發送佇列：一定送到「模擬家人手機」頁（`/family`）；設定 LINE 後同時推播 | ✅ 程式完成；LINE 需要官方帳號 token |
| 撥打 165 | **不由系統撥號**：165 沒有公開 API，測試時也不該自動撥政府專線。行員用櫃台電話撥，系統記錄撥打時間與 165 的說明 | ✅ 已改文案 |
| WhatsApp | 有 Business Calling API（2025 年 7 月上線，WebRTC／SIP），但台灣使用率低、整合較重 | 不做，列為備案 |

## Survey

| 方案 | 能做什麼 | 限制 |
|---|---|---|
| Twilio Media Streams | 通話音訊即時送到我們的 WebSocket（8 kHz μ-law、每 20 ms 一包）；`<Start><Stream track="both_tracks">` 可同時拿到雙方聲音；也能雙向（之後接 TTS 讓 AI 說話） | 台灣（+886）號碼的供應與法規**未確認**；可先用美國號碼打國際電話 demo；按分鐘計費 |
| WhatsApp Business Calling API | 使用者／商家發起的語音通話（WebRTC 或 SIP） | 要 Meta 商家帳號與審核；文件多為第三方整理；台灣是否開放商家撥出未確認 |
| LINE Messaging API | 推播文字、語音訊息（音檔網址） | **沒有通話 API**；收訊者要先加官方帳號好友；台灣方案 2026/11 起調整，額度與價格以官網為準 |
| 簡訊（國內簡訊商或 Twilio） | 文字通知 | 按則計費；要申請帳號 |

## 電話端口怎麼運作

```
客戶手機 ──撥打──▶ Twilio 號碼 ──webhook──▶ POST /api/telephony/twilio/voice（驗 Twilio 簽章）
                                         ◀── TwiML：<Start><Stream both_tracks> + <Dial 行員電話>
          ◀──────────── 通話接到行員電話 ────────────▶
                     │
                     └─ Media Stream WebSocket ─▶ /api/telephony/twilio/stream（驗 token）
                          inbound（客戶）─▶ μ-law 解碼、8→16 kHz ─▶ asr.pump(role=customer, source=phone)
                          outbound（行員）─▶ 同上 ─────────────────▶ asr.pump(role=teller,   source=phone)
                                                                         │
                                                       逐字稿、規則、提議、事件（跟臨櫃完全一樣）
```

- 程式：`apps/api/src/raozha_api/telephony.py`；音訊共用 `asr.pump()`（臨櫃麥克風也走這裡）。
- 電話服務在行員端開始服務時選「電話」管道；客戶沒有螢幕，所以**由行員念錄音告知、記錄口頭同意**（`verbal_consent`），同意前不轉送任何音訊。
- 安全：webhook 驗 `X-Twilio-Signature`；串流用我們自己發的 token（放在 TwiML `<Parameter>`，不在網址上）；只有服務中且同意錄音時才轉送。

### 上線步驟（需要你的帳號，我不會自己申請）

1. 申請 Twilio 帳號、買一個語音號碼。
2. 讓 Twilio 連得到本機 api：例如 `cloudflared tunnel --url http://localhost:8000`，得到 `https://xxx.trycloudflare.com`。
3. 在 `.env` 設定（不要 commit）：
   ```
   RAOZHA_PUBLIC_URL=https://xxx.trycloudflare.com
   RAOZHA_TWILIO_AUTH_TOKEN=…
   RAOZHA_TELEPHONY_TOKEN=<自己產生的亂數>
   RAOZHA_TELLER_PHONE=+8869xxxxxxxx   # 行員（組員）的手機
   RAOZHA_PHONE_COUNTER=08
   ```
4. Twilio 號碼的 Voice webhook 設成 `https://xxx.trycloudflare.com/api/telephony/twilio/voice`（POST）。
5. 行員端開 `/teller?counter=08`，選客戶、管道選「電話」，開始服務 → 用手機打 Twilio 號碼 → 行員手機響 → 念告知、按「客戶口頭同意錄音」→ 對話開始出現在逐字稿。

## 通知端口

- 主管核准「通知指定聯絡人」→ session 產生 `notification.queued` → `notify.py` 送出，每個管道各記一筆 `notification.sent`／`notification.failed`（view：`notifications`）。
- **模擬家人手機**：`/family`，每 2 秒更新，demo 時用另一支手機開。
- **LINE**：設定 `RAOZHA_LINE_CHANNEL_TOKEN` 與 `RAOZHA_LINE_TO`（demo 收訊者的 userId，對方要先加官方帳號好友）就會同時推播。模擬資料裡沒有真的家人帳號，所以一律推給設定好的那一位。
- 送不出去只會記錄失敗，不影響臨櫃流程。

## 電話音質對辨識的影響

見 `eval/asr/2026-11-29-telephony`（只用 Breeze-ASR-26，不換模型；音訊分三種：原始、8 kHz 窄頻、G.711 市話）。數字補在下面。

2026-11-29 實測（RTX 5080，beam 5，vad_filter）：

| 指標 | 原始錄音 | 8 kHz 窄頻 | G.711 市話（300–3400 Hz＋μ-law） |
|---|---|---|---|
| 國語 CER（Common Voice 100 句） | 7.5% | 10.0% | 9.4% |
| 台語 CER（Common Voice 100 句，台文漢字為參考） | 62.8% | 81.4% | 85.3% |
| **長輩台語意圖可辨識率（TaigiSpeech 960 句）** | **81.6%** | **81.5%** | **81.3%** |
| 完全抓不到關鍵詞的比例 | 12.6% | 12.9% | 13.1% |
| 定稿延遲 p50 | 1.05 s | 1.04 s | 1.00 s |

**結論**：電話音質對我們真正在意的指標（長輩台語的意思有沒有留下來）幾乎沒有影響；國語錯字率只多 2 個百分點左右。台語 CER 上升較多，但這個 CER 是拿台文漢字當參考，本來就偏高，主要反映用字差異。Twilio 送來的正好是 G.711 μ-law，所以**電話管道可以直接用同一個模型，不需要另外微調**。

限制：這裡只模擬了頻寬與編碼，沒有模擬網路掉包、手機收音、背景噪音與回音；真實通話要再用組員實打電話驗證。

## 還沒做

- AI 在電話裡說話（雙向串流＋TTS）：TTS 評估見 `eval/tts/2026-11-29-mtk-tts`。
- 行員從系統直接撥出（Twilio 外撥 API）；目前是客戶打進來、轉接行員。
- 跨通路的「待撥電話」清單：見 `cross-channel.md`。
