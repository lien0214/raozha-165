#!/usr/bin/env bash
# 黑客松 AWS 帳號檢查（唯讀：只查、不建立、不修改任何東西）。
# 用法：在 AWS CloudShell（us-west-2）貼上執行，或 `bash infra/aws/check-account.sh`。
# 輸出不含任何憑證；帳號 ID 會出現，貼給隊友沒關係。
set -u
R=${AWS_REGION:-us-west-2}
h() { printf '\n===== %s =====\n' "$1"; }
try() { "$@" 2>&1 | head -40; }

h "身分與 region"
try aws sts get-caller-identity --query '{Account:Account,Arn:Arn}' --output table
echo "region: $R"

h "Bedrock：這個 region 的模型（Anthropic、Amazon）"
try aws bedrock list-foundation-models --region "$R" --by-provider anthropic --query 'modelSummaries[].modelId' --output text
try aws bedrock list-foundation-models --region "$R" --by-provider amazon --by-output-modality TEXT --query 'modelSummaries[].modelId' --output text
h "Bedrock：推論設定檔（跨 region 用的 us. 開頭 ID）"
try aws bedrock list-inference-profiles --region "$R" --query 'inferenceProfileSummaries[].inferenceProfileId' --output text

h "EC2：配額（一般機型、GPU 機型 vCPU）"
try aws service-quotas get-service-quota --region "$R" --service-code ec2 --quota-code L-1216C47A --query 'Quota.[QuotaName,Value]' --output text
try aws service-quotas get-service-quota --region "$R" --service-code ec2 --quota-code L-DB2E81BA --query 'Quota.[QuotaName,Value]' --output text
h "EC2：能不能開這些機型（dry-run，不會真的開）"
AMI=$(aws ssm get-parameter --region "$R" --name /aws/service/canonical/ubuntu/server/24.04/stable/current/amd64/hvm/ebs-gp3/ami-id --query Parameter.Value --output text 2>/dev/null)
echo "ubuntu 24.04 ami: ${AMI:-（查不到）}"
for t in t3.large t3.xlarge m7i.xlarge c7i.4xlarge g5.xlarge g6.xlarge; do
  out=$(aws ec2 run-instances --region "$R" --dry-run --image-id "$AMI" --instance-type "$t" --count 1 2>&1)
  case "$out" in
    *DryRunOperation*) echo "$t: 允許" ;;
    *) echo "$t: 不行 → $(echo "$out" | head -1 | cut -c1-160)" ;;
  esac
done

h "SageMaker：GPU 相關配額（endpoint、notebook）"
try aws service-quotas list-service-quotas --region "$R" --service-code sagemaker \
  --query "Quotas[?contains(QuotaName,'ml.g5.xlarge') || contains(QuotaName,'ml.g6.xlarge') || contains(QuotaName,'ml.g4dn.xlarge')].[QuotaName,Value]" --output text

h "權限模擬（可能本身也被拒絕，沒關係）"
ARN=$(aws sts get-caller-identity --query Arn --output text 2>/dev/null)
ROLE=$(echo "$ARN" | sed -n 's#.*:assumed-role/\([^/]*\)/.*#\1#p')
ACCT=$(aws sts get-caller-identity --query Account --output text 2>/dev/null)
if [ -n "$ROLE" ]; then
  try aws iam simulate-principal-policy --policy-source-arn "arn:aws:iam::$ACCT:role/$ROLE" \
    --action-names iam:CreateRole iam:PassRole ec2:RunInstances ec2:CreateSecurityGroup ssm:StartSession \
      sagemaker:CreateEndpoint bedrock:InvokeModel s3:CreateBucket lambda:CreateFunction apigateway:POST \
    --query 'EvaluationResults[].[EvalActionName,EvalDecision]' --output text
fi

h "殘留資源（不是我們建的要通報主辦方）"
try aws ec2 describe-instances --region "$R" --query 'Reservations[].Instances[].[InstanceId,State.Name,InstanceType]' --output text
try aws s3 ls
try aws sagemaker list-endpoints --region "$R" --query 'Endpoints[].EndpointName' --output text
try aws resourcegroupstaggingapi get-resources --region "$R" --query 'ResourceTagMappingList[].ResourceARN' --output text
echo; echo "完成（沒有建立或修改任何東西）"
