#!/usr/bin/env bash
# IndexTTS-2（bilibili，github.com/index-tts/index-tts）。用法：setup.sh <env_dir> <src_dir>
set -euo pipefail
ENV=$1; SRC=$2; mkdir -p "$ENV" "$SRC"
[[ -d $SRC/index-tts ]] || git clone --depth 1 https://github.com/index-tts/index-tts.git "$SRC/index-tts"
cd "$SRC/index-tts"
UV_PROJECT_ENVIRONMENT="$ENV/.venv" uv sync --python 3.11        # torch 2.8 cu128（H100／H200 可用）
VIRTUAL_ENV="$ENV/.venv" uv pip install "huggingface_hub[cli]" soundfile
"$ENV/.venv/bin/hf" download IndexTeam/IndexTTS-2 --local-dir=checkpoints   # 約 5.5 GB
echo "$SRC/index-tts" > "$ENV/workdir"                               # 要在這裡跑（設定檔用相對路徑）
