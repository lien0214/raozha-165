---
id: stories.traceability
title: 驗收總表（Traceability Matrix）
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §16）
audience: [product, qa]
tags: [traceability]
related: [index.yaml]
---

# 驗收總表（Traceability Matrix）

> 機器可讀版本見 [index.yaml](../index.yaml) 的 `stories` 區塊。
>
> **2026-11-29**：每個 story 目前的實作狀態，以及「主要 API／事件」欄跟現行實作的對應，見 [規格與實作差異](../00-overview/spec-delta-2026-11-29.md)。本表的 API／事件欄仍是 v0.1 設計。

| 模組 | P0 Story | P1 Story | 主要 API／事件 | 最終可見成果 |
|---|---|---|---|---|
| 行員工作台 | T-01～T-09、T-13～T-16 | T-10～T-12 | `cases`, `turns`, `warnings`, `review.requested` | 案件、對話、警示、下一問與結案 |
| 客戶安全介面 | C-01～C-07、C-11 | C-08～C-10、C-12 | `customer.prompt.created`, `customer.response` | 官方查證、明確回覆、交易 Demo 狀態 |
| 後台管理 | A-01～A-07 | A-08～A-12 | `reviews`, `knowledge`, `audit`, `evaluations` | 覆核、知識治理、稽核、指標 |
| Agent／平台 | S-01～S-08、S-12、S-14 | S-09～S-11、S-13 | `transaction.*`, `transcript.*`, `evidence.*`, `warning.*` | 可信、即時、可重播的推理與事件流 |
| 第三階段 AI 語音 agent | V-01～V-11 | V-12～V-13 | `agent.turn`, `skill.*`, `sop.proposal` | AI 打電話確認、交接、定期反思話術 |
| 實驗與治理 | F-001～F-012 | Benchmark 與版本治理 | `evaluation_runs`, `replay` | 證明效果與界定限制 |
