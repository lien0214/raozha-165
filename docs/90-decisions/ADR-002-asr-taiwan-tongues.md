---
id: decisions.adr-002
title: ADR-002 語音辨識採用 Taiwan-Tongues-ASR-CE
version: 1.0
status: deprecated
last_updated: 2026-11-29
source: 2026-11-28 產品討論
audience: [all]
tags: [decision, adr, asr, speech]
related: [50-architecture/asr.md, 90-decisions/open-questions.md]
---

# ADR-002 語音辨識採用 Taiwan-Tongues-ASR-CE

- **日期**：2026-11-28
- **狀態**：**已被 [ADR-003](ADR-003-asr-breeze-26.md) 取代**（2026-11-28 實測後改用 Breeze-ASR-26）
- **回應**：`OQ-07`（ASR Provider）

## 背景

長者常以台語或台語國語混講。候選模型中，Parakeet-CTC-0.6B-zh-TW 與 Amazon Transcribe 只支援台灣華語；Breeze-ASR-26 支援台語但需自行實作串流。

## 決策

| # | 決策 | 內容 |
|---|---|---|
| D1 | **主要模型** | Taiwan-Tongues-ASR-CE（Whisper large-v2 微調，國語／台語／客語／英語），使用專案附的 FastAPI 串流服務 |
| D2 | **備援** | Amazon Transcribe（zh-TW 串流），僅國語 |
| D3 | **介面** | 主服務透過 ASR Adapter 呼叫，模型可替換 |
| D4 | **部署** | ASR 獨立部署在 AWS GPU 機器（預設 g6.xlarge），與主服務分離 |
| D5 | **用法** | 只呼叫推論、不修改權重；若日後微調並散布，另行評估 TRAIL-M 義務 |
| D6 | **延遲目標** | 客戶說完一句到逐字稿定稿 ≤ 3 秒、到 AI 建議出現 ≤ 5 秒 |
| D7 | **語者分離** | 行員、客戶各一支麥克風、分開串流，不依賴模型做語者辨識 |
| D8 | **實測** | 暫緩；GPU 配額與錄音就緒後執行（見 [asr.md](../50-architecture/asr.md) 第七節） |

## 影響

- AI 產生的逐字稿、建議、客戶螢幕內容需標示為機器產生（TRAIL 附件 A 3(a)）。
- 需及早申請 AWS GPU 配額（`OQ-16`）。
- `OQ-07` 的 Provider 部分已決定；驗證集與 CER 門檻仍待實測後訂定。
