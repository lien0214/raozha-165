# infra/aws 的共用設定（被其他腳本 source）。憑證從 repo 根目錄的 .env 讀（不進 git）。
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")/../.." && pwd)
set -a; eval "$(grep -E '^(export )?AWS_' "$ROOT/.env")"; set +a
export AWS_REGION=us-west-2 AWS_PAGER="" AWS_MAX_ATTEMPTS=10 AWS_RETRY_MODE=adaptive
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET=raozha165-recordings-$ACCOUNT   # 私有 bucket（Block Public Access）：部署包暫存在 deploy/
ECR=$ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com/raozha165-asr

instance() { # instance <Name tag> → 執行中的 instance id
  aws ec2 describe-instances --filters "Name=tag:Name,Values=$1" Name=instance-state-name,Values=running \
    --query 'Reservations[0].Instances[0].InstanceId' --output text
}

remote() { # remote <instance id> <shell 指令>：用 SSM 在機器上執行並印出結果（機器沒有開任何 inbound）
  local c t
  c=$(aws ssm send-command --instance-ids "$1" --document-name AWS-RunShellScript \
    --parameters "$(python3 -c 'import json,sys;print(json.dumps({"commands":[sys.argv[1]],"executionTimeout":["1800"]}))' "$2")" \
    --query Command.CommandId --output text)
  while :; do
    sleep 5
    t=$(aws ssm get-command-invocation --command-id "$c" --instance-id "$1" --query Status --output text 2>/dev/null || echo Pending)
    case $t in Pending | InProgress | Delayed) ;; *) break ;; esac
  done
  aws ssm get-command-invocation --command-id "$c" --instance-id "$1" --query '[StandardOutputContent,StandardErrorContent]' --output text
  [ "$t" = Success ]
}

ship() { # ship <本機資料夾> <S3 名稱>：打包上傳到私有 bucket
  COPYFILE_DISABLE=1 tar czf - --no-xattrs -C "$1" . | aws s3 cp --only-show-errors - "s3://$BUCKET/deploy/$2"
}
