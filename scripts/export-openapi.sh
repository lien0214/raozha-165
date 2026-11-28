#!/usr/bin/env bash
# 從 FastAPI app 匯出 OpenAPI 到 packages/contracts/openapi/（Postman sync、前端型別都讀這裡）
# --check：只比對，不一致就失敗（CI 用）
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
out="$root/packages/contracts/openapi"
check=${1:-}
status=0
for svc in api asr; do
  mod="raozha_${svc}.main"
  tmp=$(mktemp)
  (cd "$root/apps/$svc" && uv run -q python -c "import json; from $mod import app; print(json.dumps(app.openapi(), ensure_ascii=False, indent=2))") > "$tmp"
  if [ "$check" = "--check" ]; then
    if ! diff -q "$tmp" "$out/$svc.openapi.json" >/dev/null 2>&1; then
      echo "❌ packages/contracts/openapi/$svc.openapi.json 跟程式碼不一致，請跑 make contracts"; status=1
    fi
  else
    mv "$tmp" "$out/$svc.openapi.json"; echo "wrote packages/contracts/openapi/$svc.openapi.json"
  fi
done
exit $status
