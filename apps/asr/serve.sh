#!/usr/bin/env bash
# 在 GPU 機器上啟動串流 ASR（只綁 127.0.0.1，從外面用 ssh -L 連）。
# 用法：RAOZHA_ASR_MODEL_PATH=/path/to/breeze-26 CUDA_VISIBLE_DEVICES=1 bash serve.sh
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$PATH"
uv sync -q --frozen --extra gpu --no-dev
# ctranslate2 要找得到 pip 裝的 cuBLAS／cuDNN
NV=$(uv run -q python -c "import nvidia, os; print(os.path.dirname(nvidia.__file__))" 2>/dev/null || true)
if [ -n "$NV" ]; then export LD_LIBRARY_PATH="$NV/cublas/lib:$NV/cudnn/lib:${LD_LIBRARY_PATH:-}"; fi
exec uv run --no-sync uvicorn raozha_asr.main:app --host 127.0.0.1 --port "${PORT:-$(python3 ../../scripts/config.py get ports.asr 8100 2>/dev/null || echo 8100)}"
