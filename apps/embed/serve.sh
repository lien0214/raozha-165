#!/usr/bin/env bash
# 啟動向量服務（只綁 127.0.0.1:8102）。PYTHON 指向已裝 torch、transformers、fastapi、uvicorn 的環境。
set -euo pipefail
cd "$(dirname "$0")"
exec "${PYTHON:-python3}" -m uvicorn server:app --host 127.0.0.1 --port "${PORT:-$(python3 ../../scripts/config.py get ports.embed 8102 2>/dev/null || echo 8102)}"
