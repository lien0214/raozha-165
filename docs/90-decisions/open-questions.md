---
id: decisions.open-questions
title: 待決策問題（Open Questions）
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §15）
audience: [product, engineering, legal]
tags: [decision, open-question]
related: [10-policy/regulatory-checklist.md, 00-overview/scope.md]
---

# 待決策問題（Open Questions）

> 這些問題必須明確決策，但**不阻塞架構**。決策後請把狀態改成 `decided`，在「決策」欄寫結論與日期，必要時另開 ADR 檔（`90-decisions/ADR-xxx-*.md`）。
>
> 狀態：`open` 未決 ・ `proposed` 已有建議待確認 ・ `decided` 已決定

## 產品與流程

| ID | 問題 | 原文建議 | 狀態 | 決策 |
|---|---|---|---|---|
| `OQ-01` | 最初的案件由「交易模型推送」還是「行員主動建立」啟動？ | 兩種都支援 | decided | 2026-11-26：AI 聆聽後提議開案，行員同意才開案（ADR-001 D7） |
| `OQ-02` | 客戶端是「行內受控平板」還是「遠端受邀網頁」？兩者信任模型不同。 | — | decided | 2026-11-26：第一版為臨櫃客戶螢幕，以顯示為主＋少量確認（ADR-001 D2、D3） |
| `OQ-03` | 客戶拒絕錄音但同意文字紀錄時，流程如何告知與保存？ | — | open | |
| `OQ-04` | 主管覆核的 Demo 決策範圍與模擬交易狀態轉換有哪些？ | — | open | |
| `OQ-05` | 提問建議要顯示一題還是三題候選？ | 主推一題，可展開替代題與理由 | proposed | |
| `OQ-06` | 哪些事件可以在得到行員核准後對客戶端展示？避免內部不確定推測外流。 | — | proposed | 2026-11-26：AI 建議、行員確認後推送；只限已核准內容（ADR-001 D8）。可推送內容清單隨 SOP 定義 |

## AI 與資料

| ID | 問題 | 原文建議 | 狀態 | 決策 |
|---|---|---|---|---|
| `OQ-07` | ASR 要採哪個 Provider？國臺語混合的驗證集與誤差門檻如何定義？ | — | partial | 2026-11-28：實測後改採 Breeze-ASR-26 單一模型（[ADR-003](ADR-003-asr-breeze-26.md)，取代 ADR-002）。臨櫃對話驗證集與 CER 門檻仍待收集錄音後訂定 |
| `OQ-08` | Case Memory 以事件事實表為準，還是用摘要加速？ | 事實表是唯一可稽核依據，摘要是衍生快取 | proposed | |
| `OQ-09` | RAG 哪些來源進入正式可信庫？來源失效如何撤稿與再索引？ | — | open | |
| `OQ-10` | 風險程度作成等級還是數值？ | 初版使用等級（見 `GOV-12`） | proposed | |
| `OQ-11` | 風險警示由規則觸發、模型觸發，還是雙重核驗？ | 規則與模型分開顯示 | proposed | |
| `OQ-12` | 如何在合成對話中避免 Agent 預先看到隱藏的模擬真相？ | 需測試資料隔離（見 `GOV-06`） | proposed | |
| `OQ-13` | 除詐騙類型外，是否另標註「目前最值得確認的未知資訊」？ | 建議必備 | proposed | |

## 系統與部署

| ID | 問題 | 原文建議 | 狀態 | 決策 |
|---|---|---|---|---|
| `OQ-14` | 三端採一個 Next.js App 不同路由，或多 App？ | 起初共用 App，權限仍由後端強制檢查 | proposed | |
| `OQ-15` | 即時音訊走 NestJS 中轉或 Python 直連？ | 依延遲、授權與部署環境決定；不可因直連繞過身分檢查 | decided | 2026-11-28：沒有 NestJS；音訊一律經核心 api（FastAPI）中轉，先檢查錄音同意再送 ASR（[ADR-003](ADR-003-asr-breeze-26.md) D4） |
| `OQ-16` | 哪些服務可以部署在 AWS？ | 待主辦方提供帳號、Credits、IAM、Service Quotas 文件後決定 | open | |
| `OQ-17` | 是否需要 Redis／Queue？ | 事件量小時先用 PostgreSQL Transaction + Outbox；Full Prototype 再加可靠佇列 | proposed | |
| `OQ-18` | 如何處理 Event Outbox、失敗重試與雙寫一致性？ | 優先採用可重放事件與冪等消費者 | proposed | |

## 合規與驗證

| ID | 問題 | 原文建議 | 狀態 | 決策 |
|---|---|---|---|---|
| `OQ-19` | 哪些客戶端告知、錄音與通知行為需要法務、資安與銀行流程審核？ | 不得僅憑 Demo 假設合法；逐項見 [regulatory-checklist](../10-policy/regulatory-checklist.md) | open | |
| `OQ-20` | 如何證明「下一問」有效：證據取得率、輪數與誤介入是否都有盲測？ | 見 [evaluation-plan](../60-quality/evaluation-plan.md) | open | |
| `OQ-21` | 如何避免 Pitch 把合成 Demo 的「阻詐成功」說成真實銀行成效？ | 統一 Demo 標示與用語（見 [communication-guidelines](../10-policy/communication-guidelines.md)） | proposed | |

## 臨櫃情境衍生（ADR-001，2026-11-26 新增）

| ID | 問題 | 建議 | 狀態 | 決策 |
|---|---|---|---|---|
| `OQ-22` | 錄音同意在什麼時點詢問？每位臨櫃客戶都問，還是只有匯款類交易才問？ | — | open | |
| `OQ-23` | 客戶不同意錄音時，AI 還能用什麼資料？只用交易資料產生 Flag，還是由行員手動輸入對話重點？ | — | open | |
| `OQ-24` | 有聆聽但沒開案（行員不同意或 AI 沒提議）的 Session，錄音與逐字稿如何保留或刪除？ | 盡量短期保留並記錄刪除事件 | open | |
| `OQ-25` | Demo SOP 要依據什麼發展？（公開關懷提問資料、行員訪談、詐騙類型分支） | 見 [sop-blueprint](../20-domain/sop-blueprint.md) | open | |
| `OQ-26` | 公開中國詐騙對話資料集是「詐騙者 ↔ 受害者」對話，如何轉成「行員 ↔ 客戶」的合成臨櫃對話？由誰審核生成品質？ | 見 [data-sources](../40-scenarios/data-sources.md) | open | |
| `OQ-27` | 網銀／App 情境何時納入？ | 第一版不做（ADR-001 D1） | proposed | |
