---
id: quality.evaluation
title: 評測計畫：證明不是「ChatGPT + Dashboard」
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §11）
audience: [product, engineering, pitch]
tags: [evaluation, benchmark]
related: [10-policy/data-and-ai-governance.md, 40-scenarios/fixtures.md]
---

# 評測計畫：證明不是「ChatGPT + Dashboard」

## Baselines

| Baseline | 策略 | 用途 |
|---|---|---|
| B0 固定提問 | 所有案例相同的標準問題序列 | 檢查動態性有無價值 |
| B1 單次 LLM | 每輪輸入完整對話直接生成下一問 | 比較單純 Prompting |
| B2 LLM + RAG | 加入可信案例與查證原則 | 檢查資料檢索的增益 |
| B3 饒炸165 Stateful Agent | 維護證據狀態、決定下一問、查詢工具、產生可稽核動作 | 驗證系統性改善 |

## 評測資料集設計

1. **真實公開中文詐騙對話**：僅使用授權允許的來源；繁簡轉換需記錄 transformation，不假裝是臺灣真實資料。
2. **臺灣官方案例**：從 165 或其他官方來源抽取詐騙套路、查證建議與發布日期，作為檢索庫與情境參考。
3. **正常對話與合法大額交易**：驗證非詐騙情境能否不被過度干擾。
4. **合成訪談與交易**：用於端到端流程與 Agent Simulation；不作為銀行真實績效證據。
5. **人工標註小型盲測集**：案例是否有充分風險、關鍵事實在哪一輪可得、哪些提問是合理／有害；至少由不同於策略開發者的人複核分歧。

**避免自我驗證**：若同一模型生成案例、模擬客戶回答、再替 Agent 評分，會有評測偏誤。需固定測試案例、保存種子與版本，並以人工評分和不同模型／規則交叉比對。

## 指標定義

| 指標 | 定義／注意事項 |
|---|---|
| `Evidence Discovery Rate@K` | 在最多 K 輪提問內，取得預先標記之重要且可查證事實的案例比例 |
| `Unsupported Claim Rate` | Agent 輸出中缺乏來源支援的具體主張比例 |
| `Question Relevance` | 建議問題是否針對尚未釐清的重要資訊（人工評分） |
| `Redundant Question Rate` | 無理由重問已確認資訊的比率 |
| `False Intervention Rate` | 正常案件被不必要升級或錯誤阻擋的比率 |
| `Risk Classification` | Precision／Recall／F1；報告資料集分布與標記品質 |
| `ASR Accuracy` | CER／WER 或關鍵風險語句保留率，國語與臺語分開報告 |
| `Time to Actionable Evidence` | 從案件開始到取得首個可獨立查證的重要資訊之時間／輪數 |
| `Tool Safety` | 未授權工具請求是否全被攔截；越權不可以成功 |
| `Audit Completeness` | 可追溯的決策事件數占所有規定決策事件的比率 |
| `User Experience` | 行員是否看得懂風險原因／客戶是否理解安全措施（研究或可用性測試） |

**禁止混淆指標**：Demo「模擬阻詐成功」≠ 實際攔阻金額；模型「判斷假投資」≠ 真實調查認定；「使用者看過查證頁」≠「已完成身分查證」。
