---
id: arch.aws-setup
title: 黑客松 AWS 開發環境設定（step by step）
version: 0.1
status: draft
last_updated: 2026-12-02
source: 2026-12-02 主辦方來信（AWS 開發環境 Access Code 與 Kiro Credits）＋ AWS 簡報〈開發環境使用規範與限制〉
audience: [engineering]
tags: [aws, deployment, bedrock, hackathon]
related: [50-architecture/deployment-options.md, 50-architecture/system-overview.md, 50-architecture/asr.md]
---

# 黑客松 AWS 開發環境設定

> Access code、兌換碼在主辦方的信裡，**不要貼進 repo、聊天群組以外的地方、或任何檔案**。
> 環境開放：臺灣時間 **12/1（二）21:00 → 12/4（五）21:00**，時間到帳號連同裡面的東西全部刪掉。
> 程式碼的正本永遠在本機 repo；AWS 上只放「跑起來的東西」。

## 先看規則（違反會被取消資格）

| 規則 | 我們的做法 |
|---|---|
| 服務、資料庫、儲存空間不能對外公開；Security Group 不能全開；RDS／EMR 不能公開；S3 不能公開 | EC2 **完全不開 inbound**，用 SSM Session Manager 連進去；S3 開 Block Public Access |
| Bedrock 每秒 ≤ 1 個請求；只開需要的模型 | 只開 1 個模型；api 端加全域限速（見步驟 4） |
| 只能用模擬資料（不能有個資、客戶／交易資料、健康資料） | 我們的客戶、帳戶、交易都是 seed 產生的模擬資料；`data/news`（新聞，有著作權）**不上傳** |
| 不得挖礦、壓測、大量爬網頁；不用的資源要關 | 只開 1 台 EC2；結束前全部刪除 |
| 機密不能進 git | 臨時憑證、key 只放在自己電腦的環境變數或 `~/.ssh`，不寫進檔案 |

## 架構（先求能 demo）

```
筆電瀏覽器 ──SSM 轉 port（localhost:3000／8000）──▶ EC2（docker compose：web＋api＋db）──▶ Bedrock（1 個模型）
   │                                                    ▲
   └─ ssh -L 8100 ryan5080（ASR，聯發科模型）── ssh -R 8100（走 SSM）──┘   （ASR 先維持在 ryan5080）
```

- **為什麼用 SSM 轉 port**：不用開任何 inbound、不用網域與 HTTPS。瀏覽器看到的是 `localhost`，麥克風照樣能用。
- **為什麼 db 先不用 RDS**：只有 72 小時、資料是模擬的，compose 裡的 Postgres 就夠了，也少一個要設定成「不公開」的東西。要展示 RDS 再加（步驟 10）。
- **ASR**：AWS 新帳號的 GPU 配額通常是 0，72 小時內不一定申請得到。先讓 EC2 透過筆電連到 ryan5080 的 ASR（方案 B 的變形，資料流向要能說明）；GPU 配額如果下來再改方案 A。見 `deployment-options.md`。

---

## 步驟 0：每個人先裝好工具（自己的電腦）

```bash
brew install awscli                       # AWS CLI v2
brew install --cask session-manager-plugin
aws --version && session-manager-plugin --version
```

## 步驟 1：登入（只有報名 email 的擁有者能做）

1. 打開主辦方信裡的「開發環境連結」→ Sign in 選 **Email one-time password (OTP)** → 用報名 email 收驗證碼登入。
2. 輸入 access code → 勾選同意條款 → **Join event**。
3. 進到活動頁後：
   - **Open AWS console**：瀏覽器進主控台。
   - **Get AWS CLI credentials**：拿到臨時的 `AWS_ACCESS_KEY_ID`／`AWS_SECRET_ACCESS_KEY`／`AWS_SESSION_TOKEN`（**幾小時就會過期**，過期再回來拿）。
4. Region：活動只開 **us-east-1、us-west-2**，主控台預設 us-west-2。**全部資源都建在 us-west-2**（`$REGION=us-west-2`），不要分散。
5. 活動頁左側的 **Environment Setup／AWS Services／AWS CLI and SDK Access** 先讀過：主辦方列的服務是 **Amazon Bedrock、Amazon SageMaker**，EC2、IAM 等能不能用要以這幾頁和步驟 2 的檢查為準。

> 臨時憑證只用 `export` 放在終端機裡，不要寫進 `.env`、不要 commit、不要貼到聊天群組。

## 步驟 2：確認帳號能做什麼（5 分鐘）

```bash
export AWS_REGION=$REGION
aws sts get-caller-identity                                     # 確認登入的身分
aws ec2 describe-vpcs --filters Name=isDefault,Values=true      # 有沒有 default VPC
aws iam list-roles --max-items 1                                # 能不能看／建 IAM role
aws bedrock list-foundation-models --by-provider anthropic \
  --query 'modelSummaries[].modelId'                            # 這個 region 有哪些模型
aws service-quotas get-service-quota --service-code ec2 \
  --quota-code L-DB2E81BA                                       # G／VT 機型的 vCPU 配額（GPU）
```

另外列出帳號裡已經存在的資源（條款要求：發現不是我們建的殘留資源要通報主辦方）：

```bash
aws resourcegroupstaggingapi get-resources --region us-west-2 --query 'ResourceTagMappingList[].ResourceARN'
aws ec2 describe-instances --region us-west-2 --query 'Reservations[].Instances[].InstanceId'
aws s3 ls
```

把結果貼給大家（**不要貼憑證**）。任何一項被拒絕（AccessDenied），代表活動帳號不給這個權限，後面的步驟要跟著調整。

## 實測結果（2026-12-02，us-west-2，`infra/aws/check-account.sh`）

- 身分：Workshop 的 `WSParticipantRole`；IAM role、EC2、Security Group、SSM、SageMaker endpoint、Bedrock、S3、Lambda、API Gateway 的權限模擬都是 allowed。
- **Bedrock**：us-west-2 有 Anthropic（Haiku／Sonnet／Opus 4.x–5.5、Fable 5.x）、Amazon Nova、Meta Llama、OpenAI、Mistral 等；多數 Claude 要用 `us.`／`global.` 開頭的推論設定檔 ID。
- **EC2**：一般機型配額 256 vCPU；**GPU（G／VT）配額 0**（dry-run 只檢查權限，真的開 g5／g6 會因為配額失敗）。
- **SageMaker GPU**：endpoint 可用 `ml.g5.xlarge` ×2、`ml.g6.xlarge` ×1、`ml.g4dn.xlarge` ×2；notebook／Studio 也有 g5／g6 各 1。→ **ASR／情緒模型要上 AWS GPU，走 SageMaker endpoint**，不是 EC2。
- 殘留資源：只有預設的 DHCP options（帳號預設，不需要通報）。

## 已建立的資源

| 資源 | 設定 | 用途 |
|---|---|---|
| S3 `raozha165-recordings-653322392279`（us-west-2） | Block Public Access 全開、SSE-S3 加密、7 天自動刪除、tag `Project=raozha165` | 逐字稿封存（S-14）；音檔預設不上傳 |

結束前（步驟 11）要清空並刪除這個 bucket。

## 步驟 3：Bedrock 模型存取（只開 1 個）

1. 主控台 → Amazon Bedrock → **Model access** → 只申請我們決定要用的那 1 個模型（**模型由團隊決定，不要全部打勾**）。
2. 測試一次（注意：有些模型要用 inference profile ID，例如 `us.` 開頭的，以主控台顯示的為準）：

```bash
aws bedrock-runtime converse --model-id <MODEL_ID> \
  --messages '[{"role":"user","content":[{"text":"用一句話說你好"}]}]' \
  --query 'output.message.content[0].text'
```

3. 不用了就回到 Model access 撤銷。

## 步驟 4：程式端（已完成，2026-12-02）

- `RateLimited`（`apps/agent/providers.py`）：理解與改寫共用，送出間隔 ≥ 1.1 秒；排隊超過 8 秒就放棄、退回規則。
- 實測（Bedrock us-west-2，Claude Haiku 4.5 只當連線測試、不是模型決定）：3 個同時的請求實際間隔 1.1／1.1 秒；
  否定句（「我知道警察不會叫人匯錢」）沒有誤判；每次 2.3–2.9 秒。
- 本機用 Bedrock：`set -a; . ./.env; set +a; RAOZHA_AGENT_MODE=hybrid RAOZHA_AGENT_PROVIDER=bedrock RAOZHA_AGENT_MODEL=<模型 ID> make up`

### 原本的規劃

- **Bedrock provider**：`apps/agent` 目前只有 OpenAI 相容的 provider，要加一個用 Bedrock Converse API 的 provider（用 EC2 的 IAM role 認證，不用 API key）。
- **全域限速 ≤ 1 RPS**：每句定稿會呼叫一次「理解」，另外還有「改寫提問」。加一個全 api 共用的限速器（每秒最多 1 個請求、排隊），排太久就跳過改寫、理解退回規則（hybrid 本來就會退回）。
- 先在本機用 Bedrock 跑過（臨時憑證放環境變數），確認限速與退回都正常，再上 EC2。

## 步驟 5：網路與權限

1. **Security Group**：在 default VPC 建 `raozha-app`，**inbound 規則一條都不加**，outbound 保持預設（要連 Bedrock、下載套件）。
2. **IAM role（給 EC2）** `raozha-ec2`：
   - 受管政策 `AmazonSSMManagedInstanceCore`（讓 SSM 連得進去）
   - 內嵌政策：只允許 `bedrock:InvokeModel`、`bedrock:InvokeModelWithResponseStream`，resource 限定步驟 3 那個模型（或 inference profile）的 ARN
   - （選用）步驟 7 那個 S3 bucket 的 `s3:GetObject`
3. 所有資源加 tag：`Project=raozha165`，方便最後清乾淨。

## 步驟 6：開 1 台 EC2

| 設定 | 值 |
|---|---|
| AMI | Ubuntu 24.04 LTS（內建 SSM agent；`apt` 就裝得到 docker compose） |
| 機型 | `t3.xlarge`（4 vCPU、16 GB）；web＋api＋db 實測不到 1 GB，留空間 build 映像 |
| 硬碟 | 40 GB gp3 |
| 網路 | default VPC 的公有子網（要能連外）；Security Group 用 `raozha-app`（沒有 inbound） |
| IAM instance profile | `raozha-ec2` |
| Key pair | 建一組 ed25519，私鑰只放自己的 `~/.ssh/`（步驟 9 的 ssh -R 要用） |

User data（開機時自動跑）：

```bash
#!/bin/bash
apt-get update -y
apt-get install -y docker.io docker-compose-v2 git
usermod -aG docker ubuntu
```

開好後確認 SSM 連得上：

```bash
aws ssm start-session --target <INSTANCE_ID>
```

## 步驟 7：把程式碼放上去（repo 沒有遠端，用私有 S3）

```bash
# 本機：打包目前的程式碼（不含 data/、models/、.env）
git archive --format=tar.gz -o /tmp/raozha.tgz HEAD
aws s3 mb s3://raozha165-<隨機字串> --region $REGION
aws s3api put-public-access-block --bucket raozha165-<隨機字串> \
  --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3 cp /tmp/raozha.tgz s3://raozha165-<隨機字串>/
```

```bash
# EC2（SSM session 裡）
sudo su - ubuntu
aws s3 cp s3://raozha165-<隨機字串>/raozha.tgz . && mkdir raozha && tar xzf raozha.tgz -C raozha && cd raozha
export RAOZHA_AGENT_MODE=hybrid RAOZHA_AGENT_PROVIDER=bedrock RAOZHA_AGENT_MODEL=<MODEL_ID>
docker compose -f infra/compose.yml up -d --build && make seed
```

> 注意：`git archive HEAD` 只會打包**已 commit** 的內容；上傳前先 commit。

## 步驟 8：從筆電使用（不開任何 port）

```bash
aws ssm start-session --target <INSTANCE_ID> --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["3000"],"localPortNumber":["3000"]}'
aws ssm start-session --target <INSTANCE_ID> --document-name AWS-StartPortForwardingSession \
  --parameters '{"portNumber":["8000"],"localPortNumber":["8000"]}'
```

瀏覽器開 `http://localhost:3000/teller`，跟在本機時一樣。

**手機 App**：App 連的是筆電的區網 IP。筆電上把 8000 轉到 0.0.0.0（跟 `make up-lan` 一樣，只在自己的熱點上開），App 就會經過筆電、SSM 連到 EC2 的 api。

## 步驟 9：ASR（先接回 ryan5080）

筆電已經有 `ssh -L 8100 ryan5080` 的話，再開一條「從 EC2 反向接回筆電」的 SSH（走 SSM，不用開 22 port）：

```bash
# ~/.ssh/config
Host raozha-ec2
  HostName <INSTANCE_ID>
  User ubuntu
  IdentityFile ~/.ssh/<步驟 6 的私鑰>
  ProxyCommand sh -c "aws ssm start-session --target %h --document-name AWS-StartSSHSession --parameters 'portNumber=%p'"

ssh -N -R 8100:localhost:8100 raozha-ec2
```

EC2 上的 api 連 `ws://host.docker.internal:8100` 就會經過筆電到 ryan5080。**缺點**：筆電要一直開著、客戶的聲音會經過筆電到實驗室，評審問資料流向時要說清楚。

## 步驟 10（選用）：要展示更多 AWS 服務時

- **RDS PostgreSQL**：`db.t4g.micro`、**Publicly accessible = No**、Security Group 只允許 `raozha-app` 連 5432；api 的 `RAOZHA_DATABASE_URL` 改指過去；密碼放 SSM Parameter Store（SecureString）。
- **GPU ASR**：步驟 2 的 G 機型配額 ≥ 4 才可能；`g6.xlarge`，Security Group 只允許 `raozha-app` 連 8100。
- **CloudWatch Logs**：docker 的 log driver 改 `awslogs`。

## 步驟 11：結束前（12/4 21:00 以前）

1. 需要的東西帶回本機：`docker compose exec db pg_dump -U raozha raozha > backup.sql`（模擬資料，只放本機，不進 git）。
2. 刪除：EC2、S3 bucket（先清空）、Security Group、IAM role、（有開的話）RDS。
3. Bedrock Model access 撤銷。
4. 確認 tag `Project=raozha165` 的資源都不見了。

## 待決定

- [ ] 誰持有登入（報名 email 的擁有者）、臨時憑證怎麼在隊內傳（不要貼在公開群組）
- [ ] Bedrock 用哪個模型（延遲 vs 準確）
- [ ] ASR：留在 ryan5080（步驟 9）或申請 GPU（步驟 10）
- [ ] demo 當天用 AWS 還是筆電本機（建議兩套都準備好，本機當保底）
