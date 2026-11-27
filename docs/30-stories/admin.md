---
id: stories.admin
title: 後台端 User Stories（Admin / Supervisor / Risk Operations）
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §6）
audience: [product, engineering, qa]
tags: [stories, admin]
related: [index.yaml, 20-domain/roles-and-permissions.md]
---

# 後台端 User Stories（Admin / Supervisor / Risk Operations）

> 敘事格式：**身為［角色］，我希望［行為］，以便［價值］。** 每個 Story 均附可測試的 BDD 情境。`P0 = MVP`；`P1 = Full Tech Prototype`。撰寫規範見 [README](README.md)。

## A-01｜查看案件佇列與負責人［P0］

**User Story**：身為主管，我希望查看需覆核的案件及其處理進度，以便分派人力並處理逾期事項。

```gherkin
Feature: 主管案件佇列
  Scenario: 案件要求覆核
    Given 行員已建立 review.requested
    When 主管登入案件佇列
    Then 應顯示案件狀態、申請原因、時間及來源證據
    And 未授權主管不得看到不屬於其權限範圍的個案
```

## A-02｜覆核與退回補件［P0］

**User Story**：身為主管，我希望能核准、退回或維持待查證狀態，以便保留獨立的人工作業。

```gherkin
Feature: 主管覆核
  Scenario: 退回補件
    Given 案件處於 VERIFYING 且正在等待主管覆核
    When 主管選擇「需補充資料」並提出原因
    Then 系統應建立 review.decided
    And 行員工作台應看見具體待補資料
    And 不得將此動作解讀為已證實詐騙
```

## A-03｜維護詐騙知識庫［P0］

**User Story**：身為內容管理員，我希望匯入可信來源及必要標籤，以便 Agent 查找有出處的案例。

```gherkin
Feature: 知識庫新增與檢索
  Scenario: 新增官方案例
    Given 管理員具有知識草稿編輯權限
    When 管理員新增官方來源、發布日期、類型與案例摘要
    Then 系統應建立 DRAFT 知識項目
    And 上架前應通過格式、來源與必要的審核步驟

  Scenario: 無法確認來源
    Given 新增內容沒有來源連結或可信出處
    When 管理員送交發布
    Then 系統應拒絕直接進入 ACTIVE 知識庫
```

## A-04｜管理 Demo 風險規則［P0］

**User Story**：身為風控管理員，我希望設定並版本化 Demo Risk Rules，避免風險提醒完全由 LLM 自由發揮。

```gherkin
Feature: 風險規則管理
  Scenario: 更新候選規則
    Given 現有 ACTIVE 規則版本為 R1
    When 管理員新增「首次收款人」相關規則條件
    Then 系統應產生新的 DRAFT 版本 R2
    And 已有案件仍應保留其使用的規則版本
    And R2 不得在未發布前默默影響線上分析
```

## A-05｜查閱稽核時間軸［P0］

**User Story**：身為稽核員，我希望根據案件重建系統與人員的每一次重要操作，以便確認處理過程。

```gherkin
Feature: 案件稽核
  Scenario: 查詢完整決策時間軸
    Given 案件包含 transaction.created、warning.created、question.accepted、case.closed
    When 有權限的稽核員開啟稽核頁
    Then 應按時間排序顯示事件、操作者、版本、來源與結果
    And 不得提供直接覆寫歷史事件的管理功能
```

## A-06｜檢視基本品質指標［P0］

**User Story**：身為產品或風控管理員，我希望看到離線測試結果與 Demo 事件統計，了解系統是否正常運作。

```gherkin
Feature: 品質儀表板
  Scenario: 查看 Demo 指標
    Given 系統存在模擬案件和離線測試執行紀錄
    When 管理員打開品質儀表板
    Then 應分別顯示 Mock/Demo 指標與 Benchmark 指標
    And 不得將模擬勸阻件數標示成銀行真實攔阻成效
```

## A-07｜角色與權限管理［P0］

**User Story**：身為系統管理員，我希望控制行員、主管、內容及稽核角色，使不同使用者只能看見必要功能。

```gherkin
Feature: 角色權限控制
  Scenario: 行員修改後台規則
    Given 使用者僅有 Teller 權限
    When 使用者呼叫更新風險規則 API
    Then 應回傳 403
    And 系統應記錄未授權操作

  Scenario: 管理員停用帳號
    Given 使用者帳號已被停用
    When 使用者使用原本有效的 Session Token
    Then 系統應依失效政策拒絕後續請求
```

## A-08｜Prompt／Agent／模型版本管理［P1］

**User Story**：身為風控管理員，我希望每份 AI 分析可以追蹤 Prompt 與模型版本，方便問題復現與回滾。

```gherkin
Feature: AI 配置版本化
  Scenario: 回滾 Prompt
    Given ACTIVE Prompt 為 P2 且 P1 是已驗證版本
    When 管理員經核准回滾到 P1
    Then 新案件應使用 P1
    And 既有事件仍保留 P2 的版本識別
```

## A-09｜知識內容審核與撤稿［P1］

**User Story**：身為內容審核者，我希望對知識庫採審核發布與撤稿機制，避免過期或錯誤案例影響建議。

```gherkin
Feature: 知識庫發布治理
  Scenario: 過期官方連結被撤稿
    Given 知識條目 K001 已發布
    When 具有權限的管理員標記來源失效
    Then K001 應轉為 INACTIVE
    And 後續 RAG 不應將其列為有效依據
    And 過去引用紀錄仍應可稽核
```

## A-10｜Agent 評測與版本比較［P1］

**User Story**：身為 AI 工程師或風控管理員，我希望用固定 Benchmark 對照不同策略，知道功能是否有實際增益。

```gherkin
Feature: Agent 版本評測
  Scenario: 同一測試集比較兩種策略
    Given Benchmark 已固定案例與評分規則
    When 管理員執行 Baseline 與 Agent V2 比較
    Then 系統應輸出各策略的證據取得率、提問輪數與錯誤介入率
    And 應標明測試資料為人工、公開或合成
    And 不得用測試集反覆調整後仍宣稱為獨立驗證
```

## A-11｜系統健康與故障通知［P1］

**User Story**：身為系統管理員，我希望看見 ASR、LLM、事件佇列、DB 等健康狀態，以便在失效時快速降級。

```gherkin
Feature: 系統監控
  Scenario: AI Service 健康檢查失敗
    Given Python Agent 連續多次健康檢查失敗
    When 監控規則達到預設門檻
    Then 後台應產生技術告警
    And 行員端應顯示 AI 功能暫不可用但人工流程可繼續
```

## A-12｜資料保留與清除政策［P1］

**User Story**：身為有權限的管理員，我希望依核准政策管理語音、逐字稿與個資的生命週期。

```gherkin
Feature: 資料保留與刪除
  Scenario: 模擬案件到達保留期限
    Given 模擬案件已超過設定的資料保留期限
    When 排程清理任務執行
    Then 系統應依核准政策清除或去識別敏感內容
    And 保留必要的清理稽核事件與不可逆識別資訊
    And 不得假稱已刪除尚存在備份中的資料
```
