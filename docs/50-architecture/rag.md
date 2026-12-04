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

## 對話 RAG（每句話找過去最像的一刻）

客戶每說一句（「對」「好」這種太短的回話不查），用「行員前一句＋客戶這句」去找示範對話庫裡最像的那一刻，
行員畫面（雷神副駕 `/copilot` 的「類似對話」卡片，`teller_view.similar_turns`）顯示：那時客戶怎麼說、行員接著怎麼問、最後結果。
**只是參考**：問題與決定仍由 SOP 引擎和行員負責。

- 語料：`data/agent-eval/dataset.v2.jsonl`（462 段，依 165 案例改寫）＋ `dialogues.jsonl`（90 段，劇本）→ 2,263 筆「一來一往」。
  是 LLM 寫的**模擬對話**，不是真實錄音：畫面上稱「類似對話」，只給行員看。
- 表：`conv_turns`（`db/migrations/0006_conv_turns.sql`）；同一個案例的不同說法（plain／asr／taigi）是同一個 `family`，顯示時只取一筆。
- 檢索（`apps/agent/src/raozha_agent/conv_rag.py`）：三個排名做加權 RRF（k=60）
  - dense：bge-m3 cosine（w=1）——換說法、口語、ASR 錯字
  - BM25：中文雙字（w=1）——關鍵字（監管帳戶、LINE、保證金）
  - 話術特徵：SOP 引擎已偵測到的特徵 vs 那一刻的標註（w=0.5）
  - 用 RRF 而不是分數加權：BM25 沒有上限、會隨句長變，跟 cosine 不在同一尺度；RRF 只看名次。
  - cosine 門檻 0.7：同領域句子的 cosine 多在 0.75 以上，門檻只擋離題的話。

### 評測（`eval/rag/conv_eval.py`，不花錢）

dev 對話當資料庫、test 對話每句客戶的話當查詢（983 句），排除同一個案例。話術特徵用標註模擬引擎（偏樂觀）。

| 做法 | 詐騙句：同類@1 | 詐騙句：判對詐騙／正常 | 詐騙句：特徵重疊@1 | 正常句：判對 |
|---|---|---|---|---|
| BM25 | 37.5% | 94.0% | 44.5% | 93.0% |
| dense | 39.2% | 93.5% | 45.0% | 91.9% |
| RRF 等權 | 36.8% | 96.0% | 48.2% | 92.1% |
| **加權 RRF（d1 b1 c.5，採用）** | 37.8% | 95.5% | 48.8% | 92.8% |

- 融合的好處在「判對詐騙／正常」與「特徵重疊」（+2～4 點）；三種做法差距不大（n=400，誤差約 ±2.5 點）。
- 單一句話要判斷「哪一類詐騙」本來就難（「這是之前說好要給人家的錢」在好幾類都會出現）：同類@1 只有約 4 成，所以卡片顯示「那時行員接著怎麼問」，不拿來判斷手法。

```bash
cd apps/agent
uv run --with 'psycopg[binary]' python -m raozha_agent.conv_rag ingest ../../data/agent-eval/dataset.v2.jsonl ../../data/agent-eval/dialogues.jsonl
uv run --with 'psycopg[binary]' python -m raozha_agent.conv_rag search "叫我把錢移到他們指定的地方保護" --teller "這筆錢要做什麼用？"
uv run --with 'psycopg[binary]' --with numpy python ../../eval/rag/conv_eval.py
```
