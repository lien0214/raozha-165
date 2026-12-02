#!/usr/bin/env bash
# 依 models.tsv 一個一個模型跑：台華互譯（全部題目）＋ agent 對話理解（dataset v2 test）。
# 用法：bash run_all.sh            全部
#       bash run_all.sh qwen3-32b  只跑指定的（可以給多個）
set -uo pipefail
cd "$(dirname "$0")"
ROOT=$(cd ../.. && pwd)
GPU_GB=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1 | awk '{print int($1/1024)}')
mkdir -p results logs
stop() { [ -f logs/vllm.pid ] && kill "$(cat logs/vllm.pid)" 2>/dev/null; sleep 15; }
grep -v '^#' models.tsv | while IFS=$'\t' read -r NAME HF BEDROCK MIN ARGS EXTRA; do
  [ -z "$NAME" ] && continue
  if [ $# -gt 0 ] && [[ ! " $* " =~ " $NAME " ]]; then continue; fi
  if [ "$GPU_GB" -lt "$MIN" ]; then echo "skip $NAME（要 ${MIN} GB，這張卡 ${GPU_GB} GB）"; continue; fi
  HF=${HF%\?}
  echo "=== $NAME ($HF)"
  # shellcheck disable=SC2086
  bash serve.sh "$NAME" "$HF" $ARGS || { echo "$NAME serve failed" | tee -a results/failed.txt; stop; continue; }
  .venv/bin/python taigi/run_mt.py --data data/taigi-mt.jsonl --backend openai --model "$NAME" --extra-body "$EXTRA" --out results/taigi \
    2>&1 | tee "logs/taigi-$NAME.log" | grep -v '^ERR'
  (cd "$ROOT/apps/api" && uv run --with pyyaml python ../../eval/agent/run_eval.py \
    --data ../../data/agent-eval/dataset.v2.jsonl --split test --modes llm,hybrid \
    --base-url http://localhost:8000/v1 --model "$NAME" \
    --cache "$ROOT/servers/nano4/results/agent/llm-cache-$NAME.jsonl" --out "$ROOT/servers/nano4/results/agent/$NAME") \
    > "logs/agent-$NAME.log" 2>&1 || echo "$NAME agent eval failed（看 logs/agent-$NAME.log）" | tee -a results/failed.txt
  stop
done
.venv/bin/python taigi/report.py results/taigi | tee results/taigi-report.md
