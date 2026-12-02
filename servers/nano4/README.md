# nano4（借來的 H100／H200 伺服器）：要它做的事

這台不能直接 ssh，所以把「要做什麼、怎麼跑、結果怎麼帶回來」都寫在這個分支（`server-nano4`）。
在 nano4 上的人（或在那邊開的 Claude Code）照這份做就好。任務清單與進度見 [TASKS.md](TASKS.md)。

## 為什麼要測這些

1. **台語↔華語，模型到底會不會做。** AI 語音 agent 要聽得懂台語、也要講台語；語音合成的台語版吃的是台羅拼音。所以要知道哪個模型能把華語翻成正確的台語漢字／台羅，也能把台語翻回華語。
2. **正式上線只能用 Bedrock 上有的模型**（AWS 工作坊帳號）。所以這裡只測「Bedrock 上也有」的開源模型（Qwen3、Gemma 3、gpt-oss、Ministral、Nemotron、GLM、Llama 4）：nano4 上沒有限速、可以跑完整題目；選出來的模型上線時直接呼叫 Bedrock，不用自己架。
   - Bedrock 每秒 ≤ 1 次（主辦規定），題目多就跑不完，所以大量評測放 nano4。
   - Claude、GPT、Kimi 等閉源模型只能在 Bedrock 上測：在有 AWS 權限的電腦跑 `bash servers/nano4/bedrock_compare.sh`（每個方向 25 題），不在 nano4 跑。
   - 台灣在地模型（Breeze2、TAIDE）Bedrock 沒有，列為對照組；如果台語明顯比較好，再評估 Bedrock Custom Model Import（帳號看得到匯入模型清單，但能不能建匯入工作還要實測）。
   - 自己架模型的話，帳號只有 SageMaker `ml.g5.xlarge`（A10G 24 GB）×2、`ml.g6.xlarge`（L4 24 GB）×1 的配額：LLM 最多放得下約 14B（或 4-bit 的 27–32B）；語音辨識、語氣、語音合成（約 3 GB）都放得下。

## 怎麼把程式帶過去

```bash
git clone -b server-nano4 https://github.com/lien0214/raozha-165.git raozha && cd raozha
# repo 是私有的話：用有權限的 GitHub token（https://<token>@github.com/...）或在 nano4 設 SSH key
```

沒有網路可以連 GitHub 的話，改用 bundle：在自己電腦 `git bundle create raozha-nano4.bundle server-nano4`，傳過去後 `git clone -b server-nano4 raozha-nano4.bundle raozha`。

## 在 nano4 上怎麼跑

```bash
export HF_TOKEN=...              # 要能讀私有 dataset lien0214/raozha-agent-eval；Gemma、Llama 要先在 HF 網頁同意授權
export CUDA_VISIBLE_DEVICES=0    # 用哪張卡（跟管理者確認）
bash servers/nano4/setup.sh      # 一次：uv、vLLM、評測資料（約 10–20 分鐘）
bash servers/nano4/run_all.sh    # 全部模型（每個模型下載＋載入＋評測約 15–40 分鐘）
bash servers/nano4/run_all.sh qwen3-32b gpt-oss-120b   # 或只跑幾個
bash servers/nano4/collect.sh    # 打包結果 → nano4-results-<日期>.tgz，帶回來給我
```

- 想先試一個：`bash servers/nano4/run_all.sh gpt-oss-20b`（最小、最快）。
- 卡太小會自動跳過需要更大記憶體的模型（`models.tsv` 的 `min_gpu_gb`；H200 才跑得了 Qwen3-Next 80B、Llama 4 Scout）。
- `models.tsv` 裡 HF 名稱有 `?` 的是我不確定的名字：下載失敗就到 huggingface.co 搜尋正確名稱、改掉再跑。
- 跑到一半斷掉：重跑同一個模型就好（結果會覆蓋）。

## 會產生什麼

| 檔案 | 內容 |
|---|---|
| `results/taigi-report.md` | 每個模型：華→台漢字、華→台羅、台→華的 chrF，延遲 |
| `results/taigi/<模型>.jsonl` | 每一題的原文、標準答案、模型輸出（給人看、給台語母語者抽聽） |
| `results/agent/<模型>/` | agent 對話理解（特徵 F1、誤判率），跟 `eval/agent/ITERATIONS.md` 同一套 |
| `logs/` | vLLM 與評測的 log |

## 題目從哪來

- **台華互譯**：教育部《臺灣台語常用詞辭典》例句（g0v/moedict-data-twblg；CC BY-ND 3.0 TW，只拿來評測、不改內容，引用要標示）。隨機抽 300 句「台語跟華語寫法差很多」的句子（太像的測不出來），加上我們 SOP 的 20 句固定話術（只有華語，沒有標準答案，給人聽）。`setup.sh` 會自動下載，不用另外傳。
- **agent 理解**：私有 HF dataset `lien0214/raozha-agent-eval`（模擬對話，已拿掉新聞標題與網址）。

## 指標怎麼看

- chrF：字元層級的重疊（0–100），越高越接近教育部的寫法。台語漢字寫法不統一，**分數只能比較模型之間的高低，不代表翻錯**；前幾名要請會台語的組員抽 20 句聽／看。
- 台羅另外算「去掉聲調」的分數：語音合成對聲調很敏感，兩個分數差很多代表聲調常錯。
