---
id: quality.dod
title: Definition of Done（DoD）
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §14）
audience: [product, engineering, qa]
tags: [dod]
related: [00-overview/scope.md]
---

# Definition of Done（DoD）

## 每個 User Story 必須完成

- [ ] Story 有指定 Actor、前置條件與使用價值。
- [ ] 至少一個正常流程 Gherkin Scenario 與必要的異常／越權 Scenario。
- [ ] UI 與 API 契約一致，能由 E2E 或整合測試驗收。
- [ ] 有可重複執行的 Synthetic Fixture，不依賴人工現場隨機輸入。
- [ ] 重要事件有 Event ID、時間、操作角色與 Trace ID。
- [ ] 對客戶展示的文字經過安全 Policy 與措辭檢查。
- [ ] 有失敗狀態、空資料狀態與讀取中狀態。
- [ ] 敏感資料與權限測試通過。
- [ ] 不會將 Mock 數據或生成式推測呈現成已確認的真實金融事實。

## MVP Definition of Done

- [ ] 可手動建立 Synthetic 客戶、歷史交易和待關懷交易。
- [ ] 交易事件能自動生成案件，行員端查看交易脈絡。
- [ ] 可透過語音轉錄或文字模擬逐輪進行訪談。
- [ ] Agent 根據對話與 Mock 交易新增可追溯證據與可疑點。
- [ ] 警示經結構化驗證後發布，對應事件即時更新 UI。
- [ ] Agent 推薦下一問，行員可採用、修改、拒絕。
- [ ] 行員可以向客戶端推送核准的安全查證內容並收到回覆。
- [ ] 行員可以要求主管覆核，後台能查看並做出人工決定。
- [ ] 行員完成案件結案；後台可以查看完整事件與決策鏈。
- [ ] 有至少一個疑似詐騙、一個正常交易、一個模型失效的完整 E2E 劇本。
- [ ] Demo 全程清楚標示銀行資料與交易為 Synthetic／Mock。

## Full Tech Prototype Definition of Done

- [ ] MVP 所有條件均通過。
- [ ] 模擬銀行交易服務可在獨立 API 契約下運作，支援完整事件生命週期。
- [ ] ASR、LLM、RAG、Tool Gateway、Policy 及資料儲存都有可替換 Adapter。
- [ ] Agent 具有持久化證據狀態、對話版本、工具追蹤與長程案例重播。
- [ ] 各角色 RBAC、案件層級授權與 Session 失效測試通過。
- [ ] 事件系統支援去重、重送、亂序保護與重連補件。
- [ ] 知識與規則支援草稿、核准、發布、回滾、過期治理。
- [ ] 客戶提示、指定聯絡人流程與主管覆核具有明確權限及稽核。
- [ ] 正常／詐騙／混淆語句／Prompt Injection／故障測試集可重跑。
- [ ] Baseline 與 Agent 評測結果可由 Dashboard 查看且能溯源。
- [ ] Logs、Metrics、Tracing、Error Monitoring、備份與資料保留政策有測試。
- [ ] 完整 CI／CD 與環境設定文件；本機可重建、雲端有可部署策略。
- [ ] 文件清楚說明哪些功能在正式銀行導入前尚需銀行權限、法遵審核、實務資料及使用者研究。
