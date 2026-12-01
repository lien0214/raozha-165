---
id: stories.readme
title: User Story 撰寫規範
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §4 前言、§14.1）
audience: [product, engineering, qa]
tags: [stories, convention]
related: [index.yaml, 60-quality/definition-of-done.md, 30-stories/traceability.md]
---

# User Story 撰寫規範

## 檔案分工

| 檔案 | ID 前綴 | 對象 | P0 | P1 |
|---|---|---|---|---|
| [teller.md](teller.md) | `T-` | 行員工作台 | T-01～T-09、T-13～T-16 | T-10～T-12 |
| [customer.md](customer.md) | `C-` | 客戶安全介面 | C-01～C-07、C-11 | C-08～C-10、C-12 |
| [admin.md](admin.md) | `A-` | 後台／主管／風控 | A-01～A-07 | A-08～A-12 |
| [voice-agent.md](voice-agent.md) | `V-` | 第三階段 AI 語音 agent | V-01～V-11 | V-12～V-13 |
| [platform.md](platform.md) | `S-` | Agent 與後端（跨端契約） | S-01～S-08、S-12、S-14 | S-09～S-11、S-13 |

每個 Story 的機器可讀 metadata（priority、actor、相關事件、相關原則）登錄在 [`../index.yaml`](../index.yaml) 的 `stories` 區塊。**新增或修改 Story 時，Markdown 與 index.yaml 要一起更新。**

## 格式

````markdown
## T-xx｜標題［P0］

**User Story**：身為［角色］，我希望［行為］，以便［價值］。

```gherkin
Feature: ...
  Scenario: 正常流程
    Given ...
    When ...
    Then ...

  Scenario: 異常／越權流程
    ...
```
````

- `P0` = MVP 必備；`P1` = Full Tech Prototype。
- ID 一經發布不重用；廢棄的 Story 標 `［Deprecated］`，不要刪除。
- Gherkin 目前留在 Markdown 內；實作階段再抽成 `features/**/*.feature`，並以 Story ID 作為 tag（例如 `@T-01`）。

## 撰寫檢查

- [ ] 指定 Actor、前置條件與使用價值
- [ ] 至少一個正常流程 Scenario，加上必要的異常／越權 Scenario
- [ ] 不違反 [產品原則](../10-policy/product-principles.md)；對客戶展示的文字符合 [用語規範](../10-policy/communication-guidelines.md)
- [ ] 不把 Mock 數據或生成式推測寫成已確認的真實金融事實
- [ ] 完整 DoD 見 [definition-of-done.md](../60-quality/definition-of-done.md)
