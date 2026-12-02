#!/usr/bin/env bash
# VoxCPM（OpenBMB，pip 套件 voxcpm）。模型由 VOXCPM_ID 決定（預設 openbmb/VoxCPM1.5；
# 有 VoxCPM2 的話到 huggingface.co/openbmb 找正確名稱，例如 VOXCPM_ID=openbmb/VoxCPM2 bash run.sh voxcpm）
set -euo pipefail
ENV=$1; mkdir -p "$ENV"
uv venv -q -p 3.11 "$ENV/.venv"
VIRTUAL_ENV="$ENV/.venv" uv pip install voxcpm soundfile
