---
id: arch.asr
title: 語音辨識（ASR）：模型、部署與延遲
version: 0.1
status: draft
last_updated: 2026-11-28
source: 2026-11-28 產品討論；Taiwan-Tongues-ASR-CE README／模型卡／LICENSE 原文；NVIDIA、AWS、MediaTek 公開資料
audience: [engineering, product]
tags: [architecture, asr, speech, latency, aws, license]
related: [90-decisions/ADR-002-asr-taiwan-tongues.md, 50-architecture/system-overview.md, 60-quality/nfr.md, 60-quality/evaluation-plan.md, 90-decisions/open-questions.md]
---

# 語音辨識（ASR）：模型、部署與延遲

> 決策見 [ADR-002](../90-decisions/ADR-002-asr-taiwan-tongues.md)。本文件說明選型理由、授權義務、部署資源與延遲設計。
> ⚠️ **本文件的資源與延遲數字都是推算，尚未實測。** 實測計畫見最後一節。

> ⚠️ **2026-11-28 實測後已改用 Breeze-ASR-26**，見 [ADR-003](../90-decisions/ADR-003-asr-breeze-26.md)。以下保留選型當時的調查，作為背景參考。

## 一、選定模型：Taiwan-Tongues-ASR-CE（已被取代）

| 項目 | 內容 |
|---|---|
| 來源 | 數位發展部數位產業署「114 年數位產業跨域軟體基盤系統建置案」成果，由台灣大哥大執行與維護；2025-10 開源 |
| 程式碼 | [github.com/adi-gov-tw/Taiwan-Tongues-ASR-CE](https://github.com/adi-gov-tw/Taiwan-Tongues-ASR-CE) |
| 模型 | [huggingface.co/adi-gov-tw](https://huggingface.co/adi-gov-tw)（推論版為 CTranslate2／faster-whisper 格式；另有可微調的 pretrained 版） |
| 架構 | Whisper large-v2 微調 |
| 語言 | 國語、台語、客語、英語，可混講（模型卡語言代碼：`zh`、`nan`、`hak`、`en`） |
| 串流 | 專案附 FastAPI 服務（檔案辨識、驗證、WebSocket 串流），含 VAD 與緩衝模組，單一埠 5000 |
| 準確率 | README 與模型卡**未公布 CER**；專案附 `evaluate_asr.py`，可用自有錄音計算 CER |
| 授權 | TRAIL（Taiwan Responsible AI License）v0.1，見第三節 |

## 二、為什麼選它

| | Taiwan-Tongues | Breeze-ASR-26 | Parakeet-CTC-0.6B-zh-TW | Amazon Transcribe |
|---|---|---|---|---|
| 台語 | ✅ | ✅ | ❌（「Taiwanese」指台灣華語） | ❌ |
| 客語 | ✅ | ❌ | ❌ | ❌ |
| 串流 | ✅ 附實作 | 需自行實作 | ✅ | ✅ |
| 授權費 | 無（TRAIL） | 無（Apache 2.0） | demo 免費；上線需 NVIDIA AI Enterprise 授權 | 按用量計費 |
| 部署 | EC2 GPU | EC2 GPU | EC2 GPU／SageMaker（NIM 容器） | AWS 原生 |
| 與我們技術棧 | 附 FastAPI，相同 | — | NIM 容器 | AWS SDK |

選擇理由：

1. **台語是產品主軸的一部分**。長者常用台語，只支援華語的模型會在最關鍵的對話失效。
2. **附現成的串流服務**，而且是 FastAPI，跟後端技術一致，開發量最少。
3. **政府開源、在地語言**，在 pitch 時有說服力。
4. **授權沒有費用**，只呼叫不修改時，我們的程式不需開源。

**備援：** Amazon Transcribe（zh-TW 串流）。GPU 機器不可用或 demo 現場出問題時，至少國語可以繼續運作。

## 三、授權義務（TRAIL v0.1）

已讀過 LICENSE 原文。

| 情況 | 義務 |
|---|---|
| 只呼叫模型推論、不修改權重（我們目前的用法） | 適用「連結例外」：我們的程式可以用任何授權，**不需開源** |
| 微調或修改模型，且**散布**出去（下載、API、遠端存取都算散布） | 修改後的模型必須以 TRAIL-M 釋出，並公開權重或程式 |
| 修改專案程式碼並散布 | 修改的程式碼以 TRAIL-S 釋出 |
| 使用專案資料集 | 可自由使用；衍生資料集散布時要附 TRAIL-D 與來源標示 |

**使用限制中與我們相關的三條（附件 A）：**

| 條文 | 我們怎麼符合 |
|---|---|
| 3(c) 不得用於對個人法律權利有不利影響的**全自動決策** | 所有處置（暫緩、撤回、通報）由行員或主管決定，AI 只建議（`PRN-01`） |
| 3(a) 機器產生的內容須**明確標示為機器產生** | 逐字稿、AI 建議、推送到客戶螢幕的內容都要標示「AI 產生」 |
| 2(f) 不得利用特定族群（含**年齡**）的弱點扭曲其行為而造成傷害 | 我們的目的是保護長者；在產品原則中明文寫出，避免誤解 |

⚠️ 以上為閱讀摘要，不構成法律意見；正式上線前由法務確認。若之後要用自有錄音微調模型，需先決定是否散布，再評估 TRAIL-M 義務。

## 四、部署與資源（推算）

### 模型需求

| 項目 | 官方建議 | 推算 |
|---|---|---|
| GPU 記憶體 | 10 GB 以上（RTX 3080／4070 Ti 等級） | faster-whisper large-v2：fp16 約 4–5 GB、int8 約 3 GB；10 GB 為含串流與多連線的保守值 |
| CPU | 8 核以上 | 串流的切音、VAD 會使用 CPU；4 核可運作，8 核較穩 |
| RAM | 16–32 GB | demo 16 GB 足夠 |
| 速度 | 5 分鐘音檔約 30 秒 | 約為即時的 10 倍速，單一對話即時辨識足夠 |
| 硬碟 | — | 模型約 3 GB，加 CUDA 環境，50 GB |
| 同時對話數 | — | Whisper 非原生串流，每路持續佔用 GPU；一張 24 GB 卡估計 3–5 路；demo 需要 1–2 路 |

### AWS 機型

價格為 us-east-1 隨需參考值，東京、台北區較高，以 AWS 價格頁為準。

| 機型 | GPU | vCPU／RAM | 約每小時 | 用途 |
|---|---|---|---|---|
| g4dn.xlarge | T4 16 GB | 4／16 GB | ~US$0.53 | 最低成本，速度較慢 |
| **g6.xlarge** | **L4 24 GB** | 4／16 GB | **~US$0.80** | **預設選擇** |
| g6.2xlarge | L4 24 GB | 8／32 GB | ~US$0.98 | 多路串流或符合官方 8 核建議 |
| g5.xlarge | A10G 24 GB | 4／16 GB | ~US$1.01 | 效能近 L4、較貴 |

### 部署配置

```text
[客戶麥克風] ─┐
              ├─ 音訊串流 ─▶ [ASR 服務｜GPU 機器｜Taiwan-Tongues FastAPI :5000]
[行員麥克風] ─┘                         │ 逐字稿（暫定／定稿）
                                        ▼
                         [主服務｜CPU 機器｜FastAPI + PostgreSQL]
                                        │ 定稿句子
                                        ▼
                                  [LLM 判斷] ──▶ [行員頁面 Next.js]
```

- ASR 服務單獨放在 GPU 機器；主服務、資料庫放 CPU 機器。不用時**只關 GPU 機器**。
- 區域優先東京（ap-northeast-1）或台北區（需確認 GPU 機型供應），避免美國區多出約 0.2 秒往返。
- 主服務與 ASR 之間要驗證身分，不可讓前端直連 ASR 繞過權限（對應 `OQ-15`）。

### 成本與事前準備

| 項目 | 說明 |
|---|---|
| 開發期 | 只在測試時開機，每週 10 小時約 US$30–40／月（g6.xlarge） |
| demo 當天 | 8 小時約 US$7 |
| 風險 | 忘記關機一個月約 US$580。**必須設定自動關機與帳單警示** |
| Spot | 約便宜 60–70%，開發可用；demo 當天不要用（可能被收回） |
| **GPU 配額** | 新帳號 G 系列配額預設為 0，需在 Service Quotas 申請「Running On-Demand G and VT instances」，審核可能數天。若帳號由主辦方提供，需確認配額（`OQ-16`） |
| 本機開發 | Mac 無 CUDA，只能跑 CPU int8 版；可做批次測試，不適合即時串流 |

## 五、延遲設計：目標 5 秒內

**定義：** 從客戶說完一句話，到 AI 建議出現在行員頁面，**5 秒內**；逐字稿定稿 **3 秒內**。

### 延遲預算（推算）

| 環節 | 時間 | 說明 |
|---|---|---|
| 判斷句子結束（VAD） | 0.5–0.8 秒 | 靜音門檻可調；太短會把一句切成兩句 |
| 網路往返 | 0.05–0.2 秒 | 東京或台北區 |
| ASR 辨識 | 0.5–1.5 秒 | 10 秒語句約 1 秒（L4） |
| **逐字稿定稿** | **1–2.5 秒** | |
| LLM 判斷 | 1–2.5 秒 | 小模型、精簡 prompt、串流輸出 |
| **AI 建議出現** | **2.5–5 秒** | 在邊緣，需要下列設計 |

### 必要設計

1. **暫定文字**：說話中每約 1 秒顯示 partial，說完再換成定稿。行員感受接近零延遲。
2. **兩段式判斷**：
   - **即時層（< 0.1 秒）**：在暫定文字上做關鍵字比對，例如行員說出「詐騙」、客戶提到「監管帳戶」「檢察官」。
   - **LLM 層（1–2.5 秒）**：只處理**定稿**句子，更新確認事項、建議下一個問題。
3. **LLM 輸入精簡**：只送最近幾句加上目前確認事項狀態，不送整段對話。
4. **GPU 不超載**：同時對話數控制在估計上限內。
5. **VAD 必開**：Whisper 在靜音時會產生不存在的文字，VAD 先濾掉靜音段。

## 六、已知風險與待確認

| # | 問題 | 影響 | 處理 |
|---|---|---|---|
| R1 | 未公布 CER；長者口音、台語國語混講、櫃台噪音下準確率未知 | 辨識錯誤會讓後續判斷全錯 | 自有錄音實測（第七節） |
| R2 | **台語的輸出文字形式未知**：台文漢字、台羅拼音，還是翻成華語？ | 決定 LLM 與關鍵字比對能否直接使用 | 實測時確認；若輸出台文，需加轉寫或讓 LLM 理解台文 |
| R3 | 語言要指定還是自動偵測？一句話內混講時如何處理？ | 指定錯語言會大幅降低準確率 | 實測比較：自動偵測 vs 固定 `zh`／`nan` |
| R4 | **Whisper 沒有語者辨識**，分不出行員和客戶 | 確認事項需要知道「誰說的」 | **行員、客戶各用一支麥克風、分開兩路串流**，不做語者辨識 |
| R5 | 靜音幻聽 | 憑空出現文字 | VAD；定稿前過濾極短、低信心片段 |
| R6 | 串流實作的實際延遲未知 | 5 秒目標 | 實測 |
| R7 | 授權版本 v0.1，條款可能更新 | 義務變動 | 鎖定使用的模型與授權版本，記錄在部署設定 |

## 七、實測計畫（暫緩，機器先不測）

等 GPU 配額與錄音就緒後執行：

1. **錄音**：10 段台語、國語混講的臨櫃匯款對話，含長者口音；行員、客戶分開錄音軌。依 [evasion-scripts](../70-research/evasion-scripts.md) 的真實案例改寫劇本。錄音者需簽同意書（聲音屬個人資料）。
2. **標註**：每段附人工逐字稿，作為 CER 的標準答案。
3. **執行**：g6.xlarge + Deep Learning AMI，跑 `evaluate_asr.py`。
4. **記錄**：
   - CER（國語、台語分開算）
   - 台語輸出的文字形式（R2）
   - 說完到定稿的秒數、到 LLM 回應的秒數
   - GPU 記憶體用量
5. **判準**（建議，待確認）：定稿 ≤ 3 秒、AI 建議 ≤ 5 秒；CER 門檻待第一次實測後訂定（`OQ-07`）。

## 參考資料

- [Taiwan-Tongues-ASR-CE（GitHub）](https://github.com/adi-gov-tw/Taiwan-Tongues-ASR-CE)、[模型（Hugging Face）](https://huggingface.co/adi-gov-tw)
- [Breeze-ASR-26](https://friendli.ai/models/MediaTek-Research/Breeze-ASR-26)、[Breeze Taigi（arXiv 2603.19259）](https://arxiv.org/pdf/2603.19259)
- [Parakeet-CTC-0.6B-zh-TW model card](https://build.nvidia.com/nvidia/parakeet-ctc-0_6b-zh-tw/modelcard)、[NIM 授權 FAQ](https://nvidia.com/en-us/data-center/products/ai-enterprise/faq)、[NVIDIA Community Model License](https://www.nvidia.com/en-us/agreements/enterprise-software/nvidia-community-models-license)
- [Amazon Transcribe 支援語言](https://docs.aws.amazon.com/transcribe/latest/dg/supported-languages.html)
