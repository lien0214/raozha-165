# nano4 任務清單

完成一項就把 `[ ]` 改成 `[x]`，並在後面寫一句結果（或「失敗：原因」）。結果打包帶回來（`collect.sh`）。

## P0：台語↔華語，模型會不會做

- [ ] `setup.sh` 跑完（記下 GPU 型號與記憶體：`results-gpu.txt`）
- [ ] `run_all.sh gpt-oss-20b`：先用最小的模型確認整條流程能跑
- [ ] 其餘模型：qwen3-32b、gemma-3-27b、gpt-oss-120b、ministral-3-14b、nemotron-3-nano-30b、glm-4.7-flash
- [ ] H200 才做：qwen3-next-80b、llama4-scout
- [ ] 對照組：breeze2-8b、taide-8b（Bedrock 沒有，只是看台灣在地模型會不會比較好）
- [ ] 看 `results/taigi-report.md`，前三名各抽 20 句「華→台漢字」與「SOP 句」給會台語的組員看，記下聽起來對不對

## P1：agent 對話理解

- [ ] `run_all.sh` 已經順便跑了 `results/agent/<模型>/`；確認每個模型都有結果、沒有失敗（`results/failed.txt`）

## P2（選做）：語音合成

- [ ] BreezyVoice 在 H100 上的速度：照 `eval/tts/2026-12-02-vram/vram.py` 的說明（要先 clone github.com/mtkresearch/BreezyVoice 並建環境），記下每句合成秒數。RTX 5080 是一句約 15 秒（RTF≈3），看 H100 能不能壓到 1 秒以內
- [ ] 如果快：把 SOP 的 20 句固定話術先合成成 wav（`data/taigi-mt.jsonl` 裡 `set == "sop"` 的句子），一起打包帶回來

## P1：華語 TTS 比較（預錄句庫用，分支 `experiment/nano-tts`）

說明：[tts/README.md](tts/README.md)

- [ ] `bash tts/run.sh indextts2`：先跑一個，確認整條流程（安裝、合成、打分、zip）
- [ ] `bash tts/run.sh all`；有空的話照 README 加 Qwen3-TTS、Fish Speech 等其他模型
- [ ] 把 `tts/nano-tts-results-*.zip` 傳回來

## 不要做的事

- 不要把資料或模型輸出上傳到任何公開的地方；HF dataset 維持私有。
- 不要在 nano4 上放 AWS 金鑰（Bedrock 的比較在自己電腦跑）。
