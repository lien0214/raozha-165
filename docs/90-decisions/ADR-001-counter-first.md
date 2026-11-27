---
id: decisions.adr-001
title: ADR-001 第一版以臨櫃情境為目標
version: 1.0
status: approved
last_updated: 2026-11-26
source: 2026-11-26 產品討論
audience: [all]
tags: [decision, adr, scope, counter]
related: [20-domain/case-lifecycle.md, 20-domain/counter-session.md, 20-domain/sop-blueprint.md, 90-decisions/open-questions.md]
---

# ADR-001 第一版以臨櫃情境為目標

- **日期**：2026-11-26
- **狀態**：已決定
- **取代**：原規格「客戶端為受控連結或平板」的開放設計（`OQ-02`），以及「交易事件自動建案」的流程（`OQ-01` 原建議）

## 背景

原規格同時保留臨櫃、遠端連結等客戶端形式，也沒有定義行員要依循的流程（SOP）。這造成 Story 範圍不清：客戶要操作多少、案件由誰啟動、AI 輸出的主軸是什麼，都沒有答案。

## 決策

| # | 決策 | 內容 |
|---|---|---|
| D1 | **情境** | 第一版只做**臨櫃匯款**。網銀／App 情境移到未來規劃。 |
| D2 | **實體配置** | 櫃台有兩個畫面：**客戶面前的螢幕**，以及**行員的 Instruction 頁面**。 |
| D3 | **客戶的 input scope** | 客戶只做兩件事：① 辦理交易 ② 跟行員對話。客戶螢幕**以顯示為主**，只保留少量確認操作（例如同意錄音、確認已閱讀）。 |
| D4 | **AI 的 input** | 客戶資料、過去交易行為、本次交易操作、對話內容。 |
| D5 | **AI 的 output** | ① Flag（需要關懷的原因）② Analysis（已知／待確認／矛盾）③ **Instruction pipeline**：依 SOP 告訴行員目前在哪一步、下一步做什麼、可以怎麼問，並建議要推送給客戶螢幕的內容。 |
| D6 | **介入時點** | 客戶在螢幕上**同意錄音**後，AI 才開始聆聽與分析。 |
| D7 | **開案** | AI 判斷需要關懷時，在行員頁面**跳出開案提議並說明原因**；**行員同意後才開案**。AI 不自行開案。 |
| D8 | **客戶螢幕推送** | AI 建議要顯示的內容，**行員確認後**才出現在客戶螢幕。 |
| D9 | **SOP** | SOP 內容尚待發展；目前只定義 blueprint（結構與欄位），見 [sop-blueprint.md](../20-domain/sop-blueprint.md)。 |
| D10 | **資料** | 全部使用模擬資料。公開中國詐騙對話資料集只作為素材（話術、詐騙類型），見 [data-sources.md](../40-scenarios/data-sources.md)。 |

## 影響

- 案件流程改為「臨櫃 Session → 同意錄音 → 聆聽 → 開案提議 → 行員同意 → 開案」，見 [counter-session.md](../20-domain/counter-session.md)、[case-lifecycle.md](../20-domain/case-lifecycle.md)。
- 改寫的 Story：T-01、T-03、C-04、C-05、C-06、C-10。新增 T-13（SOP 導引）。
- AI 輸出主軸從「推薦下一問」改成「SOP 導引」，下一問變成 SOP 步驟裡的一個元素（T-06 保留）。
- 與現有原則相容：D7、D8 符合 `PRN-01`（人類最終決策）；D6 符合 `INV-02`（未經同意不得錄音）。

## 由此衍生的待決問題

`OQ-22`～`OQ-27`，見 [open-questions.md](open-questions.md)。
