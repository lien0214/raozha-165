#!/usr/bin/env bash
# 在「有 AWS 權限的機器」（不是 nano4）上跑：Bedrock 上的模型台華互譯比較。
# 全帳號 Bedrock 每秒 ≤ 1 次（主辦規定）→ 一個模型跑完才跑下一個，run_mt.py 內建 1.1 秒間隔。
# 用法：bash servers/nano4/bedrock_compare.sh [每個方向幾題，預設 25]
set -uo pipefail
cd "$(dirname "$0")"
N=${1:-25}
MODELS=(
  global.anthropic.claude-fable-5-2
  global.anthropic.claude-opus-5-5
  global.anthropic.claude-sonnet-5-5
  global.anthropic.claude-haiku-5-5
  global.openai.gpt-6.2-sol
  global.moonshotai.kimi-k3.1
  global.zai.glm-5.3
  qwen.qwen3-235b-a22b-2507-v1:0
  qwen.qwen3-32b-v1:0
  openai.gpt-oss-120b-1:0
)
for m in "${MODELS[@]}"; do
  uv run --no-project --with sacrebleu --with boto3 python taigi/run_mt.py \
    --data data/taigi-mt.jsonl --backend bedrock --model "$m" --limit "$N" --out results/taigi-bedrock \
    2>&1 | grep -v "^ERR" | tail -3
done
python3 taigi/report.py results/taigi-bedrock
