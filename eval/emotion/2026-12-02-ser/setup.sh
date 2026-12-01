#!/usr/bin/env bash
# ryan5080：建立實驗用的 venv（RTX 5080 要 CUDA 12.8 的 torch）。只用 GPU 1。
set -euo pipefail
cd "$(dirname "$0")"
UV=${UV:-$HOME/.local/bin/uv}
$UV venv -q --python 3.11 .venv
$UV pip install -q --python .venv/bin/python torch torchaudio --index-url https://download.pytorch.org/whl/cu128
$UV pip install -q --python .venv/bin/python funasr modelscope huggingface_hub soundfile librosa
echo setup-ok
