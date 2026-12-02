# nano4：華語 TTS 比較（預錄句庫用）

## 為什麼

AI 語音 agent 改成**預錄句庫**（設計見 `docs/50-architecture/voice-bank.md`，在 `feat/bank-app` 分支）：約 500 句事先合成、每句挑最好的一版。
Breeze（BreezyVoice、Breeze2-VITS）品質不夠，CosyVoice 不採用，所以要找更好的華語 TTS。這裡用同一組 12 句、同一個台灣腔參考聲音，比較各模型：

- **念得準不準**：Breeze-ASR-26 反向辨識，算 CER，每句自動挑最好的一版。
- **多快、多大**：每句合成秒數、RTF、VRAM 峰值。
- **好不好聽**：要人聽，打包回來給我們聽。

## 怎麼跑

```bash
git clone -b experiment/nano-tts https://github.com/lien0214/raozha-165.git raozha && cd raozha/servers/nano4/tts
export CUDA_VISIBLE_DEVICES=0          # 用哪張卡（跟管理者確認）
bash run.sh indextts2                  # 先跑一個：安裝（約 10 分鐘、5.5 GB 模型）＋ 12 句 × 5 版 ＋ 打分 ＋ 打包 zip
bash run.sh all                        # engines/ 底下全部
bash run.sh indextts2 3                # 每句只要 3 版
```

跑完會自動產生 **`nano-tts-results-<日期>.zip`**（在這個資料夾），把它傳回來就好。
只想重新打包：`bash pack.sh`（全部版本）或 `BEST_ONLY=1 bash pack.sh`（只放每句挑好的那版，檔案小很多）。

### 參考聲音

預設用 BreezyVoice 附的台灣腔女聲範例（Apache-2.0，自動下載）。要換成組員的錄音（需要本人同意）：

```bash
REF_WAV=/path/to/ref.wav REF_TEXT="錄音裡說的話（逐字稿）" bash run.sh all
```

10 秒左右、口語、語氣溫和的錄音效果最好。

## 已知結果（ryan5080，RTX 5080，12/02）

IndexTTS-2、12 句 × 5 版：每句約 2 秒（RTF 約 0.5）、VRAM 峰值 7.3 GB、載入 11 秒；挑過的 CER 0.005（12 句 10 句完全正確）。
用組員口語錄音當參考，比用朗讀稿當參考更自然。H100／H200 應該更快，主要想看其他模型能不能比它更好聽。

**踩過的坑**：torch／torchaudio ≥ 2.9 存檔需要 `torchcodec`（`uv pip install torchcodec`）；`setup.sh` 預設的 torch 2.8 不需要。

## 目前有的模型

| 名稱 | 模型 | 備註 |
|---|---|---|
| `indextts2` | IndexTeam/IndexTTS-2 | 華語公認最強的一批；可控制情緒。ryan5080（RTX 5080）也在測 |
| `voxcpm` | openbmb/VoxCPM1.5（`VOXCPM_ID` 可換） | 有 VoxCPM2 的話到 huggingface.co/openbmb 找正確名稱：`VOXCPM_ID=openbmb/<名稱> bash run.sh voxcpm` |

## 加別的模型（Qwen3-TTS、Fish Speech、F5-TTS…）

在 `engines/<名稱>/` 放兩個檔案，照 `engines/indextts2/` 抄：

1. `setup.sh <env_dir> <src_dir>`：在 `<env_dir>/.venv` 建環境（裝模型套件＋`soundfile`），需要的話 clone 到 `<src_dir>`；
   如果模型要在某個資料夾裡跑，把那個路徑寫進 `<env_dir>/workdir`。
2. `synth.py`：寫 `load()`（回傳模型）和 `synth(model, text, ref_wav, ref_text, out_path)`（寫出一個 wav），最後呼叫 `run("<名稱>", load, synth)`。
   計時、VRAM、每句 N 版、檔名都由 `common.py` 處理。

然後 `bash run.sh <名稱>`。失敗的模型會記在 `out/failed.txt`，不會中斷其他模型。

## 會產生什麼

| 檔案 | 內容 |
|---|---|
| `out/report.md` | 各模型的速度、VRAM、CER 總表＋每句挑出來那版的辨識結果 |
| `out/<模型>/best/L01.wav …` | 每句自動挑出來的最好版本（**先聽這些**） |
| `out/<模型>/L01-v1.wav …` | 全部版本 |
| `out/<模型>/scored.json` | 每個檔案的辨識文字與 CER |
| `out/<模型>/meta.json`、`timings.jsonl` | GPU、載入時間、VRAM 峰值、每句秒數 |

## 不要做的事

- 音檔與結果不要上傳到公開的地方、不要 commit（`.gitignore` 已排除 `out/`）。
- 參考聲音用組員錄音的話，只在這次比較用，不要外流。
