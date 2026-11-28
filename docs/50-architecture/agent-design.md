---
id: arch.agent-design
title: Agent 設計：SOP 圖＋決定性 harness＋LLM 負責理解
version: 0.2
status: draft
last_updated: 2026-11-29
source: 新增（2026-11-29 討論：「找一篇 harness／graph／loop engineering 的論文參考再設計」）
audience: [engineering, product]
tags: [agent, sop, harness, llm]
related: [20-domain/sop-blueprint.md, 50-architecture/agent-and-event-contract.md, 50-architecture/domain-model.md, 50-architecture/cross-channel.md]
---

# Agent 設計：SOP 圖＋決定性 harness＋LLM 負責理解

## 一句話

**流程由程式決定，LLM 只負責「聽懂」和「說得好」。** SOP 寫成一張可以版本化的圖；harness（我們的 session 引擎）決定現在在哪一步、下一步能做什麼；LLM 只在每一步做兩件事：從對話抽出結構化的觀察（附原句證據），以及把這一步的提問改寫成適合眼前這位長輩的說法。

## 參考的論文

| 論文 | 我們借用的想法 |
|---|---|
| **AutoSOP**：*Don't Prompt, Graph It: Reliable SOP Compliance via Workflow Graphs*（NeurIPS 2026 workshop，[頁面](https://neurips.cc/virtual/2026/160091)） | SOP 事先「編譯」成工作流程圖，執行時由規則引擎 harness 決定走哪一步、走哪條分支；LLM 只負責理解 SOP 與蒐集每一步需要的輸入。摘要宣稱這樣不會被 prompt injection 帶走流程，RuleArena 準確率 81.3%（最佳 baseline 61.0%）。全文尚未讀到，細節待補。 |
| **SOP-Agent**：*Empower General Purpose AI Agent with Domain-Specific SOPs*（[arXiv 2501.09316](https://arxiv.org/abs/2501.09316)） | SOP 是一張決策圖：節點是動作，邊是 IF／ALWAYS 條件。每一步只給 LLM「這個節點的子節點」能用的工具（filtered valid actions），用工具呼叫本身決定走哪條分支。自建的客服 benchmark（含金融業）99.8%；失敗主要是幻覺出不存在的工具、選錯分支。 |
| **Harness 綜述**：*From Question Answering to Task Completion: A Survey on Agent System and Harness Design*（[arXiv 2606.20683](https://arxiv.org/abs/2606.20683)） | Agent = 模型 + harness。harness 六個元件：觀察介面、context 管理、控制迴圈、動作介面、狀態與產物儲存、驗證與治理。原則：安全與正確性要在 runtime 強制，不能只靠 prompt；context 是被管理的物件，不是越長越好的逐字稿。 |

## 為什麼這樣設計（對我們的意義）

1. **臨櫃是合規流程**：銀行公會的關懷提問範本、主管覆核、通報，都是「一定要做、要留紀錄」的步驟。讓 LLM 自己決定流程，很難向評審與銀行證明它不會漏步驟。
2. **我們已經有 harness**：`session.py` 是事件溯源的狀態機（`apply()` 純 reducer、`replay()` 可重播），規則引擎 `rules.py` 決定要產生哪些事件。要做的是把寫死在程式裡的流程搬成**資料（SOP 圖）**，並把 regex 換成 LLM 的結構化抽取。
3. **SOP 要能自己迭代**：流程是資料、每次服務是 events，就能拿過去的 events 重播新版 SOP，量化比較後才上線（見〈SOP 迭代迴圈〉）。

## 架構（對照 harness 六元件）

```
            ┌──────────── SOP 圖（sop/counter-care.v3.yaml，版本化）────────────┐
            │ 節點：問用途 → 問收款人 → 官方查證(165) → 客戶決定 → 結案            │
            │ 每個節點：目標、完成條件、可用動作、建議問法、禁用語                │
            └──────────────────────────────┬──────────────────────────────────────┘
                                           │ 載入（依 session 記錄的版本）
逐字稿定稿 ─▶ ① 觀察介面 ─▶ ② context 管理 ─▶ LLM（抽取＋改寫） ─▶ ⑥ 驗證 ─▶ ③ 控制迴圈（決定性）─▶ events
(ASR / 打字)   只給新的一句    狀態摘要＋本節點    JSON：觀察、證據、     schema、原句    走圖、決定下一步、   ⑤ 狀態儲存
                             定義＋最近 6 句      建議問法             存在、禁用語     ④ 只開放本節點動作   （events 表）
```

| 元件 | 我們的實作 | 現況 |
|---|---|---|
| ① 觀察介面 | `transcript.finalized`（含 `source`: typed／mic／phone）、行員註記、交易訊號 | ✅ 已有 |
| ② context 管理 | 不丟整段逐字稿：給「狀態摘要（確認事項、已偵測特徵、交易）＋目前 SOP 節點定義＋最近 6 句」 | 🔜 |
| ③ 控制迴圈 | session 引擎依 SOP 圖決定目前節點與下一步；**LLM 不能改流程** | ✅ 流程寫死在程式 → 🔜 改讀 SOP 圖 |
| ④ 動作介面 | 每個節點只開放它列出的動作（看案例、對照表、撥 165、通知家人）；AI 只能**提議**，行員核准才執行 | ✅ 提議→核准已有；🔜 依節點過濾 |
| ⑤ 狀態儲存 | users + events（只新增）；`replay()` 還原 | ✅ 已有 |
| ⑥ 驗證與治理 | JSON schema；**證據原句必須真的出現在逐字稿**；禁用語檢查；LLM 失敗或逾時 → 退回規則引擎；成本／延遲預算 | 🔜（規則引擎已是備援） |

## LLM 的兩個工作

### 1. 抽取（每句定稿呼叫一次）

輸入：狀態摘要、目前節點、最近對話、新的一句。輸出（JSON，schema 驗證）：

```json
{
  "observations": [
    {"code": "SECRECY", "quote": "不能跟我外孫講", "confidence": 0.9}
  ],
  "slots": {"purpose": {"value": "給外孫買房", "quote": "要給外孫買房子"}},
  "decision_signal": null,
  "node_done": false
}
```

- `code` 只能是 SOP 定義過的特徵（`rules.PATTERNS`），不能自己發明。
- `quote` 必須是逐字稿裡**真的有**的子字串，不然整筆丟掉。這是防幻覺的主要防線，也讓行員看得到依據。
- 抽取結果轉成**跟現在完全一樣的 events**（`pattern.detected`、`purpose.stated`、`decision.detected`…），前端、資料庫、測試都不用改。

### 2. 改寫提問（節點切換或行員要求時呼叫）

把節點的標準問法改寫成符合眼前情境的一句話（例如客戶說是外孫要買房，就問「外孫買房是在哪裡呢？」）。限制：不能用禁用語（「詐騙」「被騙」）、不能超過 30 字、不能要求客戶提供密碼或驗證碼。改寫失敗就顯示節點的標準問法。

## SOP 圖的格式（草案）

```yaml
id: counter-care
version: 3
nodes:
  purpose:
    goal: 確認這筆錢的用途
    done_when: slot.purpose 有值且有原句
    ask: ["請問這筆錢要做什麼用的？"]
    watch: [SECRECY, OFFICIAL_IMPERSONATION, SAFE_ACCOUNT, INVESTMENT]  # 這一步特別留意的特徵
    actions: [show_customer_case]
    next:
      - if: risk_count >= 2      → propose_case
      - always:                  → payee
  payee:
    goal: 確認收款人跟客戶的關係
    ...
banned: [詐騙, 被騙了, 騙子]
```

- 現在 `rules.py` 的 `GOALS`、`ASKS`、`TELLER_DID`、`TOOL_PRIORITY` 就是這張圖的雛形，第一步是把它們搬成 YAML，行為不變（用現有測試保證）。
- 每個 session 在 `session.started` 記下 `sop_version`，重播時用同一版。

## SOP 迭代迴圈

```
每次結案 ──▶ case_pattern.submitted、AI 提議被採用／拒絕、交易結果（已上線：/api/insights）
                 │
                 ▼
          找出問題（例：某個提議常被拒絕、某特徵常出現在「安全結案」＝誤報）
                 │
                 ▼
          改 SOP（人寫，或 LLM 提出修改建議）→ 新版本 v(n+1)
                 │
                 ▼
          離線重播：拿過去的 events 用 v(n+1) 跑一次（影子模式），跟 v(n) 比較
          指標：該開案有開（召回）、不該開沒開（誤報）、平均提議次數、被拒率
                 │
                 ▼
          主管核准 → 上線（新 session 才用新版；舊 session 維持原版本）
```

重播能做到，是因為 session 引擎是純 reducer、LLM 抽取結果也記成 events。評測時 LLM 的輸出要快取，同一句話不用重打 API。

## 實作狀態（2026-11-29，branch `agent`）

| # | 項目 | 狀態 | 在哪裡 |
|---|---|---|---|
| 1 | SOP 搬成資料 | 🟡 標籤、標準問法、提示、可用動作已搬到 `counter-care.v1.yaml`；「走哪一步」的條件仍在 `session.instr()` | `apps/common/src/raozha_common/sops/` |
| 2 | LLM 抽取器 | ✅ JSON schema 受限解碼、白名單、原句必須出現在這句、角色檢查、執行期規則（否認句不標、PRE_WARNED 要提到銀行） | `apps/agent/src/raozha_agent/llm.py` |
| 3 | 影子模式／評測 | ✅ `shadow` 模式＋`eval/agent`（label-first 劇本、dev／test／人工 gold、四輪迭代紀錄） | `eval/agent/ITERATIONS.md` |
| 4 | 改寫提問 | ✅ 開案後每句客戶的話理解完，改寫下一句問法（驗證禁用語、不要密碼、問句） | `apps/agent/src/raozha_agent/phrasing.py` |
| 4 | 節點動作過濾 | ⏳ | |
| 5 | SOP 版本與重播評測 | 🟡 `session.started` 記下 `sop` 與 `agent_mode`；重播不需要再打 LLM（結果都是 events） | |
| — | 相似案例檢索（RAG） | ✅ 165 案例＋新聞 421 篇，BM25＋特徵重疊 | `apps/agent/src/raozha_agent/retrieval.py` |

### 跟原設計不同的地方

- **hybrid 是「規則先提示、LLM 拍板」**，不是單純聯集：規則的結果立刻顯示成提示（行員不用等），但**開案提議等 LLM 確認**（約晚 1 秒）；LLM 不認同的規則結果會撤回（`pattern.retracted`，例如「我知道警察不會叫人匯錢」）。聯集會把規則的誤報一起帶進來，評測時正常對話誤提議高達 67–72%。
- **COVER_STORY（用途改變）跟 PAYEE_MISMATCH 一樣只由 harness 判斷**：LLM 在這兩項的誤報很多，而且它們本來就要對照資料。
- **先想再判**：每個特徵先寫原句、再寫一句理由（誰對客戶做了什麼），最後才給代碼。正常對話誤提議 22% → 5.6%。
- harness 的業務規則也會出錯：收款人是公司帳戶（學校、車行、工程行）時，不判收款人不符。

### 目前的數字（Qwen3-8B AWQ，開發用；詳見 ITERATIONS.md）

| | 規則 | hybrid |
|---|---|---|
| test 特徵 F1 | 69.3% | 92.1% |
| test 詐騙開案召回／正常對話誤提議 | 96.3%／38.9% | 100%／5.6% |
| gold（人寫）特徵 F1 | 33.3% | 84.6% |
| gold 詐騙開案召回／正常對話誤提議 | 60%／50% | 100%／25% |
| LLM 延遲 p50／p95 | — | 0.96／1.54 秒 |

開發時：`ssh -N -L 8200:127.0.0.1:8200 ryan5080`，`RAOZHA_AGENT_MODE=hybrid RAOZHA_AGENT_PROVIDER=openai make up`。
換成 Claude：`RAOZHA_AGENT_PROVIDER=anthropic RAOZHA_AGENT_MODEL=<model> RAOZHA_AGENT_API_KEY=…`（或 `bedrock`），程式不用改。

## 不做的事

- LLM 不直接執行任何動作（撥號、通知、交易），一律「提議 → 行員核准」，需要時再加主管覆核。
- LLM 不看隱藏的標準答案（`db/seed/out/scenarios.json`）。
- 不把整段逐字稿無限制塞進 prompt。
