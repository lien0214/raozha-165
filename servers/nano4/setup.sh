#!/usr/bin/env bash
# nano4 一次性設定：uv、vLLM 環境、repo 的 Python 環境、私有評測資料集。
# 需要環境變數 HF_TOKEN（可以讀 lien0214/raozha-agent-eval 的 token；gemma、llama 也要先在 HF 網頁同意授權）。
set -euo pipefail
cd "$(dirname "$0")"
ROOT=$(cd ../.. && pwd)
command -v uv >/dev/null || { curl -LsSf https://astral.sh/uv/install.sh | sh; export PATH="$HOME/.local/bin:$PATH"; }
nvidia-smi --query-gpu=name,memory.total --format=csv | tee results-gpu.txt
# 1. vLLM＋評測工具（獨立環境，不動 repo）
[ -d .venv ] || uv venv -p 3.12 .venv
uv pip install -p .venv/bin/python vllm openai sacrebleu pyyaml huggingface_hub
# 2. repo 的 api 環境（agent 理解評測 run_eval.py 用）
(cd "$ROOT/apps/api" && uv sync)
# 3. 評測資料
.venv/bin/python - <<'PY'
import os
from huggingface_hub import snapshot_download
snapshot_download("lien0214/raozha-agent-eval", repo_type="dataset", local_dir=os.path.join("..", "..", "data", "agent-eval"))
PY
.venv/bin/python taigi/build_set.py --out data/taigi-mt.jsonl   # 從 g0v 下載教育部台語辭典例句
echo "setup ok"
