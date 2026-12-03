# apps/embed：RAG 向量服務

把文字轉成 BAAI/bge-m3 的 dense 向量（1024 維），給相似案例的 RAG 檢索用（`apps/agent/src/raozha_agent/rag.py`）。
新聞有著作權，向量一律在本地算；不送 Bedrock 或其他雲端服務。

## 開發環境（ryan5080 GPU 1）

```bash
rsync -a --delete apps/embed/ ryan5080:~/remote/rao-zha-165/serving/embed/
ssh ryan5080 'cd ~/remote/rao-zha-165/serving/embed && (CUDA_VISIBLE_DEVICES=1 PYTHON=<有 torch 的 venv>/bin/python setsid nohup ./serve.sh > ../embed.log 2>&1 < /dev/null &)'
ssh -N -L 8102:127.0.0.1:8102 ryan5080     # 本機 tunnel；api 容器透過 host.docker.internal:8102 連
curl localhost:8102/health
```

顯示卡記憶體約 1.2 GB（fp16）。連不上時 api 自動退回 BM25 關鍵字檢索，不影響服務。
