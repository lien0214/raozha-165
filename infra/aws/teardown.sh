#!/usr/bin/env bash
# 關掉並刪除這個專案在 AWS 上建的所有東西（tag Project=raozha165）。會先列出來，輸入 yes 才刪。
source "$(dirname "$0")/lib.sh"
echo "將刪除：SageMaker endpoint／config／model raozha165-asr*、EC2 raozha165-copilot／raozha165-models（含資料庫）、"
echo "        Security Group、IAM role raozha165-copilot／raozha165-sagemaker、ECR raozha165-asr、S3 $BUCKET"
read -r -p "確定？輸入 yes：" ok; [ "$ok" = yes ] || exit 1
aws sagemaker delete-endpoint --endpoint-name raozha165-asr 2>/dev/null || true
for c in $(aws sagemaker list-endpoint-configs --name-contains raozha165-asr --query 'EndpointConfigs[].EndpointConfigName' --output text); do aws sagemaker delete-endpoint-config --endpoint-config-name "$c"; done
for m in $(aws sagemaker list-models --name-contains raozha165-asr --query 'Models[].ModelName' --output text); do aws sagemaker delete-model --model-name "$m"; done
IDS=$(aws ec2 describe-instances --filters Name=tag:Project,Values=raozha165 Name=instance-state-name,Values=pending,running,stopped --query 'Reservations[].Instances[].InstanceId' --output text)
[ -n "$IDS" ] && aws ec2 terminate-instances --instance-ids $IDS >/dev/null && aws ec2 wait instance-terminated --instance-ids $IDS
for g in raozha165-models raozha165-copilot; do aws ec2 delete-security-group --group-name "$g" 2>/dev/null || true; done
for r in raozha165-copilot raozha165-sagemaker; do
  for p in $(aws iam list-role-policies --role-name $r --query PolicyNames --output text 2>/dev/null); do aws iam delete-role-policy --role-name $r --policy-name "$p"; done
  for a in $(aws iam list-attached-role-policies --role-name $r --query 'AttachedPolicies[].PolicyArn' --output text 2>/dev/null); do aws iam detach-role-policy --role-name $r --policy-arn "$a"; done
  aws iam remove-role-from-instance-profile --instance-profile-name $r --role-name $r 2>/dev/null || true
  aws iam delete-instance-profile --instance-profile-name $r 2>/dev/null || true
  aws iam delete-role --role-name $r 2>/dev/null || true
done
aws ecr delete-repository --repository-name raozha165-asr --force >/dev/null 2>&1 || true
aws s3 rm "s3://$BUCKET" --recursive --only-show-errors && aws s3api delete-bucket --bucket "$BUCKET"
echo done
