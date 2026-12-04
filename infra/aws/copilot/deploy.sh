#!/usr/bin/env bash
# 把目前 commit 的雷神副駕更新到 AWS（同一台 EC2；資料庫保留）。只帶 /copilot，不帶其他頁面、data/、.env。
set -euo pipefail
cd "$(dirname "$0")/../../.."
set -a; eval "$(grep -E '^(export )?AWS_' .env)"; set +a
export AWS_REGION=us-west-2 AWS_PAGER=""
ID=$(aws ec2 describe-instances --filters Name=tag:Name,Values=raozha165-copilot Name=instance-state-name,Values=running \
  --query 'Reservations[0].Instances[0].InstanceId' --output text)
B=raozha165-recordings-$(aws sts get-caller-identity --query Account --output text)
V=$(git rev-parse --short HEAD)
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
git archive HEAD apps/api apps/agent apps/common apps/web db scripts/config.py config-example.yaml | tar x -C "$W"
git show HEAD:infra/aws/copilot/compose.yml > "$W/compose.yml"
cp config.yaml "$W/config.yaml" 2>/dev/null || cp config-example.yaml "$W/config.yaml"
rm -rf "$W"/apps/web/app/{admin,desk165,family,teller,customer} "$W"/apps/*/tests "$W"/db/tests "$W"/db/seed
printf 'import { redirect } from "next/navigation";\n\nexport default function Home() {\n  redirect("/copilot");\n}\n' > "$W/apps/web/app/page.tsx"
COPYFILE_DISABLE=1 tar czf "$W.tgz" --no-xattrs -C "$W" .
aws s3 cp --only-show-errors "$W.tgz" "s3://$B/deploy/app-$V.tgz"; rm -f "$W.tgz"
CMD="set -e; cd /opt/raozha; aws s3 cp --only-show-errors s3://$B/deploy/app-$V.tgz new.tgz --region us-west-2; rm -rf apps scripts db/migrations; tar xzf new.tgz; echo $V > VERSION; python3 scripts/config.py env | grep ^RAOZHA_PORT > ports.env; docker compose --env-file .env --env-file ports.env up -d --build --remove-orphans > deploy.log 2>&1 || { tail -20 deploy.log; exit 1; }; docker compose ps --format '{{.Service}} {{.Status}}'; docker image prune -f >/dev/null"
C=$(aws ssm send-command --instance-ids "$ID" --document-name AWS-RunShellScript \
  --parameters "$(python3 -c 'import json,sys;print(json.dumps({"commands":[sys.argv[1]],"executionTimeout":["900"]}))' "$CMD")" --query Command.CommandId --output text)
while :; do
  sleep 5
  T=$(aws ssm get-command-invocation --command-id "$C" --instance-id "$ID" --query Status --output text 2>/dev/null || echo Pending)
  case $T in Pending|InProgress|Delayed) ;; *) break ;; esac
done
aws ssm get-command-invocation --command-id "$C" --instance-id "$ID" --query '[Status,StandardOutputContent,StandardErrorContent]' --output text
[ "$T" = Success ] && echo "deployed $V"
