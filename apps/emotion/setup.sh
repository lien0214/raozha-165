#!/usr/bin/env bash
# GPU 機器上建立情緒服務的 venv（RTX 5080 要 CUDA 12.8 的 torch）。
set -euo pipefail
cd "$(dirname "$0")"
UV=${UV:-$HOME/.local/bin/uv}
$UV venv -q --python 3.11 .venv
$UV pip install -q --python .venv/bin/python torch torchaudio --index-url https://download.pytorch.org/whl/cu128
$UV pip install -q --python .venv/bin/python funasr modelscope huggingface_hub fastapi "uvicorn[standard]" numpy
echo setup-ok
