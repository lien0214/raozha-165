---
id: arch.rag
title: 相似案例的 RAG 資料庫（Postgres＋pgvector）
version: 0.1
status: draft
last_updated: 2026-12-04
audience: [engineering]
tags: [rag, retrieval, pgvector, cases]
related: [apps/agent/src/raozha_agent/rag.py, apps/agent/src/raozha_agent/retrieval.py, apps/embed/README.md, db/migrations/0005_case_docs.sql]
---

# 相似案例的 RAG 資料庫

行員畫面的「相似案例」、客戶螢幕的案例、AI 電話口頭說的案例，都從這裡檢索。

## 資料

| 種類（kind） | 來源 | 篇數（12/04） | 客戶螢幕 |
|---|---|---|---|
| official | 165 打詐儀錶板、165 全民防騙網、金管會 | 287 | 照原文前幾段 |
| news | 中央社、公視 | 134 | 只給摘要＋出處（著作權） |
| fictional | 依 165 公開手法撰寫的虛構示範案例 | 46 | 全文，可自由使用 |

- 表：`case_docs`（一篇一列）、`case_chunks`（標題＋摘要一段，正文約 300 字一段；1,369 段）。
- 向量：BAAI/bge-m3 dense（1024 維），在本地算（`apps/embed`，ryan5080 GPU 1）；新聞不送任何雲端服務。
- 雲端環境只匯入 `fictional`（`--kinds fictional`）。

## 檢索

1. BM25（中文雙字）排名＋ pgvector 餘弦距離排名（每篇取最像的一段），用 RRF（k=60）融合。
2. 再加原本的話術特徵加權：至少要有一個對話特徵重疊（行員才說得出「哪裡像」）、臨櫃攔阻與長輩案例加分。
3. 向量服務或資料庫連不上 → 自動退回只用 BM25；資料庫沒資料 → 退回 jsonl 語料，服務不中斷。

例：「有人打電話說我的戶頭有問題，叫我把錢移到他們指定的地方保護起來」沒有「監管帳戶」這幾個字，
混合檢索仍找到「假冒公務員」官方案例與「假冒戶政轉接警官」；只用 BM25 會排進字面相近但不相關的案例。

## 操作

```bash
# 向量服務（見 apps/embed/README.md）＋ tunnel：localhost:8102
cd apps/api
uv run python -m raozha_agent.rag ingest --fictional
uv run python -m raozha_agent.rag ingest ../../data/news/articles.jsonl
uv run python -m raozha_agent.rag search "檢察官要我把錢轉到監管帳戶" SAFE_ACCOUNT AUTHORITY_CLAIM
```

api 的設定：`RAOZHA_AGENT_RAG_DB_URL`、`RAOZHA_AGENT_EMBED_URL`、`RAOZHA_AGENT_RAG_KINDS`（錄 demo 影片時設 `fictional`）。
