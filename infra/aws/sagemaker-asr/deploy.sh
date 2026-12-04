#!/usr/bin/env bash
# 建 GPU 辨識容器並開 SageMaker endpoint（ml.g5.xlarge（g6 沒有空機器），約 US$1.41／小時）。映像在模型機上建（x86、已有轉好的模型）。
# 用法：deploy.sh v3   （新版本號；endpoint 已存在就換成新版，不中斷服務）
source "$(dirname "$0")/../lib.sh"
V=${1:?版本號，例如 v3}
ship "$ROOT/infra/aws/sagemaker-asr" smasr.tgz
ID=$(instance raozha165-models)
remote "$ID" "set -e; cd /opt/models; rm -rf sm; mkdir sm; aws s3 cp --only-show-errors s3://$BUCKET/deploy/smasr.tgz . --region $AWS_REGION; tar xzf smasr.tgz -C sm
cp -r models/breeze-26 sm/; cd sm
aws ecr get-login-password --region $AWS_REGION | docker login -u AWS --password-stdin ${ECR%/*} >/dev/null 2>&1
docker build -q -t $ECR:$V . >/dev/null && docker push -q $ECR:$V"
N=raozha165-asr-$V
aws sagemaker create-model --model-name "$N" --execution-role-arn "arn:aws:iam::$ACCOUNT:role/raozha165-sagemaker" \
  --primary-container "Image=$ECR:$V" --tags Key=Project,Value=raozha165 >/dev/null
aws sagemaker create-endpoint-config --endpoint-config-name "$N" --tags Key=Project,Value=raozha165 \
  --production-variants "VariantName=main,ModelName=$N,InstanceType=ml.g5.xlarge,InitialInstanceCount=1,ContainerStartupHealthCheckTimeoutInSeconds=600" >/dev/null
if aws sagemaker describe-endpoint --endpoint-name raozha165-asr >/dev/null 2>&1; then
  aws sagemaker update-endpoint --endpoint-name raozha165-asr --endpoint-config-name "$N" >/dev/null
else
  aws sagemaker create-endpoint --endpoint-name raozha165-asr --endpoint-config-name "$N" --tags Key=Project,Value=raozha165 >/dev/null
fi
echo "等 endpoint 就緒（約 10 分鐘）…"
aws sagemaker wait endpoint-in-service --endpoint-name raozha165-asr && echo "raozha165-asr InService（$V）"
