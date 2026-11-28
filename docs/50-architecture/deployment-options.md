---
id: arch.deployment-options
title: 部署方案與 infra 資源需求（AWS 資源未定時的各種備案）
version: 0.1
status: draft
last_updated: 2026-11-29
source: 新增（2026-11-29 討論：「每個方案所需要的 infra 資源先標好」）；資源數字為本機與 ryan5080 實測
audience: [engineering, product]
tags: [deployment, aws, infra, gpu, asr]
related: [50-architecture/system-overview.md, 50-architecture/asr.md, 50-architecture/telephony.md, 90-decisions/ADR-003-asr-breeze-26.md, 90-decisions/open-questions.md]
---

# 部署方案與 infra 資源需求

> 主辦方會給哪些 AWS 資源還不知道（`OQ-16`）。本頁先把**每個元件吃多少資源**量好，再列出四種情況各要開什麼。拿到帳號後只要對表勾選。

## 一、元件與實測資源

| 元件 | 實測（閒置／一個櫃台使用中） | 建議配置 | 備註 |
|---|---|---|---|
| **web**（Next.js standalone） | 記憶體約 55 MB | 0.25 vCPU、512 MB | 無狀態，可以多開 |
| **api**（FastAPI） | 記憶體約 80 MB | 0.5 vCPU、1 GB | ⚠️ **有狀態**：每個櫃台的即時狀態在記憶體（hub），**只能開 1 個**（或依櫃台代號分流）；重啟會從 events 重播回來 |
| **db**（PostgreSQL 16） | 記憶體約 210 MB；模擬資料約 6 千筆 events | 最小型即可（2 vCPU、1–2 GB、20 GB 儲存） | 只新增不修改，資料量成長慢 |
| **asr**（Breeze-ASR-26，GPU fp16） | 顯示卡記憶體約 **4.3 GB**；定稿 p50 約 1.0 秒、暫定字幕約 0.3 秒（RTX 5080） | 1 張 ≥ 8 GB 的 GPU、4 vCPU、16 GB RAM；模型檔約 3 GB | 同一模型用鎖排隊；1 張 GPU 估計可撐 2–3 個同時講話的櫃台（**待壓測**，ryan5080 上最多測 8 條） |
| **asr**（CPU int8） | 見〈二、CPU 實測〉 | 16 vCPU、32 GB | 沒有 GPU 時的備案 |
| **LLM**（下一步） | 每句定稿呼叫一次；估計輸入 2–3 千 tokens、輸出約 300 tokens | 不需要自己的機器 | Bedrock 或 Anthropic API；需要對外網路（或 Bedrock VPC endpoint） |

### 跨元件的硬性需求

1. **HTTPS 是必要的**：瀏覽器只有在 `localhost` 或 HTTPS 底下才允許開麥克風。上雲一定要有**網域＋TLS 憑證**（Route 53 + ACM，或主辦方提供的網域）。
2. **WebSocket**：前面的負載平衡器要支援 WebSocket，idle timeout 調長（例如 300 秒），不然服務中會斷線（前端會自動重連，但體驗差）。
3. **ASR 不對外**：只讓 api 連得到（同一個 VPC、security group 只開 api → asr:8100）。
4. **電話端口**（選用）：Twilio 要連得到 `https://…/api/telephony/twilio/*`，所以 api 要有公開的 HTTPS／WSS 網址。
5. **密鑰**：LLM key、Twilio token、LINE token 放 Secrets Manager 或 SSM Parameter Store，不放在映像或程式碼裡。

## 二、CPU 實測（沒有 GPU 時）

見 `eval/asr/2026-11-29-cpu`。CPU 是 i7-14700K（桌機單核比雲端 Xeon 快），**實際上雲端會更慢**。

2026-11-29 實測（Breeze-ASR-26，樣本：長輩台語 30 句＋國語 20 句，平均 5.4 秒；設定跟 serving 相同）：

| 設定 | 定稿 p50 | 定稿 p95 | RTF | 暫定字幕（2 秒音訊）p50 | 長輩台語意圖（30 句） |
|---|---|---|---|---|---|
| GPU fp16（RTX 5080，參考） | 0.87 s | 1.47 s | 0.18 | 0.26 s | 86.7% |
| CPU int8，4 執行緒 | 3.18 s | 3.49 s | 0.59 | 3.06 s | 86.7% |
| CPU int8，8 執行緒 | 2.12 s | 2.39 s | 0.39 | 2.02 s | 86.7% |
| CPU int8，16 執行緒 | 3.25 s | 3.58 s | 0.61 | 3.11 s | 86.7% |

**解讀**：
- int8 量化**沒有降低準確率**（30 句結果相同）。
- **執行緒不是越多越快**：ryan5080 的 i7-14700K 只有 8 顆效能核心，開到 16 會用到效率核心，反而變慢。雲端要依實體核心數設定 `RAOZHA_ASR_CPU_THREADS`，並實測。
- 定稿延遲：加上 700 ms 的停頓偵測，8 執行緒時「說完到定稿」約 3 秒，剛好壓在目標邊緣；雲端 Xeon 會更慢，所以至少要 16 vCPU。
- **暫定字幕撐不住**：CPU 上轉 2 秒音訊就要 2–3 秒，跟不上每秒一次的更新。CPU 部署時要把暫定字幕關掉或拉長間隔（例如每 3 秒），只保留定稿。
- 另外發現：暫定字幕在 GPU 上的 p95 也有 3 秒，代表少數片段會產生重複的幻覺輸出；serving 應該限制暫定字幕的輸出長度（待修）。

## 三、四種情況

### 方案 A：AWS 有 GPU（最理想）

| 資源 | 規格 | 數量 |
|---|---|---|
| ECS Fargate（web） | 0.25 vCPU／0.5 GB | 1 |
| ECS Fargate（api） | 0.5 vCPU／1 GB | 1（有狀態，不能自動擴展） |
| RDS PostgreSQL 16 | db.t4g.micro 或 small，20 GB | 1 |
| **EC2 GPU（asr）** | **g6.xlarge**（L4 24 GB、4 vCPU、16 GB）或 g5.xlarge（A10G 24 GB） | 1 |
| ALB + ACM 憑證 + 網域 | WebSocket、idle timeout 300 s | 1 |
| Bedrock | Claude 模型存取權 | — |
| Secrets Manager、CloudWatch Logs | | — |

**要先申請的配額**：「Running On-Demand G and VT instances」vCPU ≥ 4（新帳號常常是 0，**拿到帳號第一件事就申請**）；Bedrock 的模型存取權。
**風險**：L4 比 RTX 5080 慢，延遲要重新量。

### 方案 B：AWS 沒有 GPU，ASR 留在 ryan5080

| 資源 | 規格 |
|---|---|
| web、api、db、ALB、Bedrock | 同方案 A |
| ASR | ryan5080 GPU 1（現況） |
| 連線 | ryan5080 主動往外連（反向 SSH 到一台小 EC2、或 Tailscale／cloudflared），api 經由它連到 asr |

**優點**：台語辨識不變、馬上能用。
**風險**：ryan5080 是共用的實驗室機器，demo 時要確定沒人在用、網路不斷；**客戶聲音會離開 AWS 到實驗室**，評審若問資料流向要說清楚；實驗室網路政策可能不允許。

### 方案 C：AWS 沒有 GPU，ASR 用 CPU 跑

| 資源 | 規格 |
|---|---|
| web、api、db、ALB、Bedrock | 同方案 A |
| **EC2 CPU（asr）** | c7i.4xlarge（16 vCPU、32 GB）；`RAOZHA_ASR_DEVICE=cpu`、`RAOZHA_ASR_COMPUTE_TYPE=int8`、`RAOZHA_ASR_CPU_THREADS=16` |

**優點**：全部在 AWS、台語辨識照常（同一個模型）。
**風險**：延遲變長，見〈二〉；同時只適合 1 個櫃台。

### 方案 D：AWS 沒有 GPU，改用 Amazon Transcribe

| 資源 | 規格 |
|---|---|
| web、api、db、ALB、Bedrock | 同方案 A |
| Amazon Transcribe Streaming | zh-TW；api 的 IAM role 要有 `transcribe:StartStreamTranscriptionWebSocket` |
| 程式 | **要新寫一個 Transcribe 轉接器**（目前沒有），把 `asr.pump()` 接到 Transcribe 串流 |

**優點**：完全代管、不用顧機器。
**風險**：**只有國語，長輩講台語就聽不懂**，失去我們最大的差異化；違反「只用聯發科模型」的方向，只能當最後手段。

### 方案 E：不上雲（現況，demo 保底）

筆電跑 web、api、db（Docker Compose），ASR 用 ryan5080（SSH tunnel）。HTTPS 問題：同一台筆電用 `localhost` 開兩個瀏覽器沒問題；要用手機就得另外處理 HTTPS（例如 cloudflared）。

## 四、建議順序

1. 拿到 AWS 帳號 → **立刻申請 G 機型配額、開 Bedrock 模型存取**。
2. 配額下來 → 方案 A。
3. 配額沒下來 → 方案 C（CPU 延遲可以接受的話）或方案 B（要台語又要即時）。
4. 方案 D 只在前三個都不行時才用。
5. 不管哪個方案，**方案 E 都準備好當 demo 保底**。

## 五、還沒量的

- L4（g6）上的延遲與能撐幾個櫃台。
- GPU 上的壓力測試（多個櫃台同時講話）。
- LLM 每句的實際 token 數與延遲（接入 LLM 後量）。
