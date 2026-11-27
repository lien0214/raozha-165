---
id: quality.dependencies
title: 跨端功能依賴與驗收順序
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §12）
audience: [product, engineering]
tags: [dependency]
related: [60-quality/definition-of-done.md]
---

# 跨端功能依賴與驗收順序

| 依賴層級 | 功能集合 | 交付驗收條件 |
|---|---|---|
| Foundation | Auth/RBAC、Mock 資料、Case、Event、DB Schema | 可建立案件並在三端取得符合權限的同一事件 |
| Intelligence | ASR Adapter／文字流、Agent Evidence、Warning Policy | 同一對話可產生有證據的警示，幻覺引用被拒絕 |
| Interaction | Teller Decision、Customer Prompt、Review | 行員採用建議後，客戶回覆與主管決策能回流案件 |
| Governance | Knowledge、Rule Version、Audit | 版本可查、變更可追、過期來源不被使用 |
| Evaluation | Fixtures、Baseline、Replay、Metrics | 相同資料能重跑四種策略並輸出可比較報告 |
| Operations | Retry、Observability、CI/CD、Security | 斷線重連／模型失敗／越權存取測試通過 |

> 此表是**技術依賴順序**而非工期規劃；MVP 與 Full Tech Prototype 均不預設完成天數。
