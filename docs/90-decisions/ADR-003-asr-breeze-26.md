---
id: decisions.adr-003
title: ADR-003 語音辨識改用 Breeze-ASR-26（取代 ADR-002）
version: 1.0
status: approved
last_updated: 2026-11-29
source: 2026-11-28 實測（eval/asr/2026-11-28-zh-nan-models）與產品討論（「直接用單模型就好」「請不要自行換模型」）
audience: [all]
tags: [decision, adr, asr, speech]
related: [50-architecture/asr.md, 50-architecture/telephony.md, 90-decisions/ADR-002-asr-taiwan-tongues.md]
---

# ADR-003 語音辨識改用 Breeze-ASR-26

- **日期**：2026-11-28 決定，2026-11-29 記錄
- **狀態**：已決定；**取代 [ADR-002](ADR-002-asr-taiwan-tongues.md)**
- **回應**：`OQ-07`（ASR Provider）、`OQ-15`（即時音訊路徑）

## 背景

ADR-002 選 Taiwan-Tongues-ASR-CE 時還沒有實測。2026-11-28 在 RTX 5080 上用同一份樣本比較：

| 模型 | 國語 CER | 台語 CER（Common Voice） | 長輩真人台語意圖可辨識率（TaigiSpeech 960 句） |
|---|---|---|---|
| Taiwan-Tongues-ASR-CE | 17.7% | 69.7% | 35.2% |
| Breeze-ASR-25 | 6.7% | 102.8% | 37.3% |
| **Breeze-ASR-26** | **7.5%** | **62.8%** | **81.6%** |
| HeliosLM v6m | 4.1% | 19.4%（訓練資料含 Common Voice，偏高估） | 54.0% |

另外，Taiwan-Tongues 官方串流服務固定每 3.2 秒切一段、沒有暫定字幕、單一模型會卡住 event loop，10 條並發時機器當機。

## 決策

| # | 決策 | 內容 |
|---|---|---|
| D1 | **單一模型** | Breeze-ASR-26（Whisper large-v2 微調，Apache-2.0）同時處理國語與台語，語言一律給 `zh`；台語輸出是國語用字，正好給後面的判斷用 |
| D2 | **只用聯發科模型** | 不自行換成其他模型（2026-11-29 產品指示）；要比較新模型須先討論 |
| D3 | **自建串流服務** | `apps/asr`：能量 VAD 依停頓切句（700 ms）、講話中每秒出暫定字幕、定稿 beam 5 + vad_filter；推論在 thread pool，同一模型用鎖排隊 |
| D4 | **音訊路徑** | 瀏覽器／電話 → api（檢查錄音同意）→ ASR 服務；不讓前端直連 ASR（回答 `OQ-15`） |
| D5 | **部署** | 開發期在 ryan5080 GPU 1，經 SSH tunnel 連線；正式環境 ASR 獨立部署在 GPU 機器 |
| D6 | **延遲** | 實測說完到定稿約 2.4–2.6 秒、暫定字幕推論約 0.3 秒，符合 ≤ 3 秒目標 |
| D7 | **語者分離** | 沿用 ADR-002 D7：行員、客戶各一條音訊（臨櫃兩支麥克風；電話用 Twilio 的雙方音軌） |

## 影響

- ADR-002 的 D1、D2（Amazon Transcribe 備援）不再適用；D5、D6、D7 的精神保留在本 ADR。
- 電話音質（8 kHz）的影響另見 [telephony.md](../50-architecture/telephony.md)。
- 長輩台語的指標是代理指標（固定關鍵字規則判意圖），只適合比較模型，不代表臨櫃對話的準確度；臨櫃語料仍待收集（需同意書）。
