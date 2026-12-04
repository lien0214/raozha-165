#!/usr/bin/env bash
# 連到 AWS 上的雷神副駕：http://localhost:3000/copilot、/copilot/customer（port 讀 config.yaml，要跟部署時一樣；EC2 沒有 inbound，只走 SSM）
# 先停本機的 web／api（佔用 3000／8000）：docker compose -f infra/compose.yml stop web api
set -euo pipefail
cd "$(dirname "$0")/../../.."
set -a; eval "$(grep -E '^(export )?AWS_' .env)"; set +a
export AWS_REGION=us-west-2 AWS_PAGER="" PATH="$HOME/.local/share/raozha:$PATH"
ID=$(aws ec2 describe-instances --filters Name=tag:Name,Values=raozha165-copilot Name=instance-state-name,Values=running \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)
trap 'kill 0' EXIT
for p in "$(python3 scripts/config.py get ports.web 3000)" "$(python3 scripts/config.py get ports.api 8000)"; do
  aws ssm start-session --target "$ID" --document-name AWS-StartPortForwardingSession \
    --parameters "portNumber=$p,localPortNumber=$p" &
done
wait
