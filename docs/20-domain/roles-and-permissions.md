---
id: domain.roles
title: Persona、角色權限與操作邊界
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §2）
audience: [product, engineering, qa]
tags: [rbac, persona]
related: [00-overview/glossary.md, 30-stories/admin.md]
---

# Persona、角色權限與操作邊界

| 角色 | 需求與情境 | 可做 | 不可做 |
|---|---|---|---|
| 行員 Teller | 交易發生時需要可靠、快速的下一步 | 建案、查詢已授權交易、開始對話、看證據、記錄處置 | 擅自改後台規則、刪除稽核紀錄 |
| 客戶 Customer | 被關懷但未必相信風險提醒 | 看個案提示、確認事實、選擇安全查證、尋求人工協助 | 查看內部風險權重、其他客戶資訊 |
| 主管 Supervisor | 覆核高風險或有爭議案件 | 查看指派案件、提出複核決定、退回補件 | 改寫歷史對話、無痕覆蓋原決定 |
| 風控管理員 Risk Admin | 監督模型與策略 | 設定候選規則、檢視指標、發起版本發布 | 直接讀取不必要的原始敏感欄位 |
| 知識管理員 Content Admin | 維護可信防詐內容 | 草擬、引用、送審、下架過期案例 | 單人繞過已定義的發布審核 |
| 稽核員 Auditor | 事後調查系統與人工行動 | 按授權查閱不可變事件與版本 | 修改案件結果、刪除紀錄 |
| 系統管理員 System Admin | 管理帳號、憑證與整合 | 授權、設定、監控、停用有風險功能 | 任意兼任業務核決者（需角色隔離） |

**示意工作環境**：銀行行員的工作台與模擬客戶裝置，共用同一 Case ID；後台端可在管理工作台監督個案。所有「銀行內規」先建立明確標示為 Demo Policy 的規則，未取得授權不得使用真實銀行名稱暗示正式 SOP。
