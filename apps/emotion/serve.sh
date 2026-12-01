#!/usr/bin/env bash
# 啟動聲音情緒服務（只綁 127.0.0.1）。用法：CUDA_VISIBLE_DEVICES=1 bash serve.sh
set -euo pipefail
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || bash setup.sh
exec .venv/bin/uvicorn server:app --host 127.0.0.1 --port "${PORT:-8101}"
