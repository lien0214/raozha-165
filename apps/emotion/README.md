# apps/emotion：聲音情緒服務（ASR 旁路）

ASR 每出一句定稿，就把那一句的音訊送來這裡，回傳情緒（emotion2vec+ large，9 類）。api 把它跟客戶說的話合併成行員的「語氣」提示（T-14）。

```bash
# GPU 機器（ryan5080，GPU 1）
CUDA_VISIBLE_DEVICES=1 bash serve.sh                       # 127.0.0.1:8101
# ASR 服務加上：
RAOZHA_ASR_EMOTION_URL=http://127.0.0.1:8101 bash ../asr/serve.sh
```

- 授權：模型權重 FunASR Model License v1.1（標示來源、保留模型名稱）。
- 不放上 AWS：黑客松環境禁止生物特徵資料（是否適用已寫信詢問主辦方）。
- 不做身分辨識、不判斷詐騙、不給客戶看；只當行員的應對提示。
- 依賴用 setup.sh 安裝（torch 要對應 GPU 的 CUDA 版本），沒有 lockfile。
