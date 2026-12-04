#!/usr/bin/env bash
# 把本機 RAG 資料庫裡「可以上雲」的部分複製到 AWS：虛構案例＋示範對話（排除依新聞改寫的對話；真實新聞不上雲）。
# 需要本機 make up 的資料庫已匯入（python -m raozha_agent.rag / conv_rag ingest）。
source "$(dirname "$0")/../lib.sh"
D() { docker exec raozha-db-1 psql -U raozha -d raozha -c "$1"; }
W=$(mktemp -d); trap 'rm -rf "$W"' EXIT
NEWS=$(python3 - "$ROOT/data/agent-eval/dataset.v2.jsonl" <<'PY'
import json, sys
ids = [json.loads(l)["id"] for l in open(sys.argv[1]) if (json.loads(l).get("source") or "").startswith(("中央社", "公視"))]
print(",".join("'%s'" % i.replace("'", "''") for i in ids) or "''")
PY
)
C="id,dialogue_id,family,source,split,scam_group,turn_no,teller_q,customer,codes,next_q,next_did,outcome,embedding,model"
{
  echo "begin; truncate case_chunks, case_docs, conv_turns;"
  echo "copy case_docs from stdin;"; D "copy (select * from case_docs where kind='fictional') to stdout"; echo '\.'
  echo "copy case_chunks from stdin;"; D "copy (select c.* from case_chunks c join case_docs d on d.id=c.doc_id where d.kind='fictional') to stdout"; echo '\.'
  echo "copy conv_turns ($C) from stdin;"; D "copy (select $C from conv_turns where dialogue_id not in ($NEWS)) to stdout"; echo '\.'
  echo "commit;"
} | gzip > "$W/rag.sql.gz"
aws s3 cp --only-show-errors "$W/rag.sql.gz" "s3://$BUCKET/deploy/rag.sql.gz"
remote "$(instance raozha165-copilot)" "cd /opt/raozha; aws s3 cp --only-show-errors s3://$BUCKET/deploy/rag.sql.gz - --region $AWS_REGION | gunzip | docker compose exec -T db psql -U raozha -d raozha -v ON_ERROR_STOP=1 -q
docker compose exec -T db psql -U raozha -d raozha -Atc 'select (select count(*) from case_docs) docs, (select count(*) from conv_turns) turns'
docker compose restart api >/dev/null"
