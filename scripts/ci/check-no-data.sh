#!/usr/bin/env bash
# 擋下不該進 git 的東西：資料、評測結果、音檔、模型、密鑰檔、過大的檔案。
# 本機：bash scripts/ci/check-no-data.sh（檢查暫存區＋已追蹤檔案）；CI 會在每個 PR 跑。
set -euo pipefail
MAX_KB=${MAX_KB:-1024}   # 單檔上限 1 MB（lockfile 例外）

files=$( { git ls-files; git diff --cached --name-only --diff-filter=AM; } | sort -u)
fail=0

forbidden='(^|/)(data|models)/|^db/seed/out/|^eval/.*/(results|audio)/|\.(wav|mp3|flac|m4a|ogg|bin|safetensors|pt|ckpt|onnx|parquet|tar)$|(^|/)\.env($|\.)|\.(pem|key|p12)$|(^|/)id_(rsa|ed25519)$'
bad=$(printf '%s\n' "$files" | grep -E "$forbidden" | grep -v -E '(^|/)\.env\.example$' || true)
if [ -n "$bad" ]; then
  echo "❌ 這些檔案不該進 git（資料放 Hugging Face；密鑰放環境變數）："; printf '  %s\n' $bad; fail=1
fi

while IFS= read -r f; do
  [ -f "$f" ] || continue
  case "$f" in *package-lock.json|*uv.lock) continue;; esac
  kb=$(( $(wc -c < "$f") / 1024 ))
  if [ "$kb" -gt "$MAX_KB" ]; then echo "❌ 檔案過大（${kb} KB > ${MAX_KB} KB）：$f"; fail=1; fi
done <<< "$files"

# 模擬資料以外的個資：真實身分證字號格式（英文字母 + 1/2 + 8 碼）
pii=$(printf '%s\n' "$files" | grep -E '\.(py|ts|tsx|sql|json|md|ya?ml)$' | xargs -I{} grep -l -E '\b[A-Z][12][0-9]{8}\b' {} 2>/dev/null || true)
if [ -n "$pii" ]; then echo "❌ 疑似身分證字號："; printf '  %s\n' $pii; fail=1; fi

[ $fail -eq 0 ] && echo "✅ 沒有資料、密鑰檔或過大檔案"
exit $fail
