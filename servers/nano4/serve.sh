#!/usr/bin/env bash
# 起一個 vLLM（OpenAI 相容，port 8000），等到可以用為止。用法：bash serve.sh <name> <hf_id> [vllm args...]
set -euo pipefail
cd "$(dirname "$0")"
NAME=$1; HF=$2; shift 2
mkdir -p logs
.venv/bin/vllm serve "$HF" --served-model-name "$NAME" --port 8000 --gpu-memory-utilization 0.9 "$@" > "logs/vllm-$NAME.log" 2>&1 &
echo $! > logs/vllm.pid
for i in $(seq 1 180); do
  curl -sf localhost:8000/v1/models >/dev/null && { echo "vLLM ready: $NAME"; exit 0; }
  kill -0 "$(cat logs/vllm.pid)" 2>/dev/null || { echo "vLLM died: see logs/vllm-$NAME.log"; tail -20 "logs/vllm-$NAME.log"; exit 1; }
  sleep 10
done
echo "vLLM timeout"; exit 1
