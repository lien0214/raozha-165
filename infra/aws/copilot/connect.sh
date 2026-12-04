#!/usr/bin/env bash
# 連到 AWS 上的雷神副駕：http://localhost:3000/copilot、/copilot/customer（port 讀 config.yaml，要跟部署時一樣；EC2 沒有 inbound，只走 SSM）
# 先停本機的 web／api（佔用 3000／8000）：docker compose -f infra/compose.yml stop web api
# 斷線（SSM 閒置 20 分鐘會中斷）會自動重連；每 4 分鐘送一次請求保持連線。Ctrl-C 結束。
source "$(dirname "$0")/../lib.sh"
export PATH="$HOME/.local/share/raozha:$PATH"
cd "$ROOT"
ID=$(instance raozha165-copilot)
WEB=$(python3 scripts/config.py get ports.web 3000) API=$(python3 scripts/config.py get ports.api 8000)
forward() {
  while :; do
    aws ssm start-session --target "$ID" --document-name AWS-StartPortForwardingSession \
      --parameters "portNumber=$1,localPortNumber=$1" > /dev/null 2>&1 || true
    echo "$(date +%T) port $1 斷線，重連"
    sleep 2
  done
}
pids=()
forward "$WEB" & pids+=($!)
forward "$API" & pids+=($!)
trap 'kill "${pids[@]}" 2>/dev/null; pkill -P $$ 2>/dev/null' EXIT INT TERM
echo "連線中：http://localhost:$WEB/copilot"
while :; do
  sleep 240
  curl -s -m 10 -o /dev/null "http://localhost:$WEB/copilot" || true
  curl -s -m 10 -o /dev/null "http://localhost:$API/api/customers" || true
done
