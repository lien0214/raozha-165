#!/usr/bin/env bash
# 把結果整理成一個 zip 帶回來：報告、每個模型挑好的版本（best/）、全部版本、時間與打分紀錄。
# 用法：bash pack.sh            → nano-tts-results-<日期>.zip（含全部版本）
#       BEST_ONLY=1 bash pack.sh → 只放挑好的版本（檔案小很多）
set -euo pipefail
cd "$(dirname "$0")"
command -v zip >/dev/null || { echo "需要 zip（apt install zip）；或改用：tar czf nano-tts-results.tgz out"; exit 1; }
Z=$PWD/nano-tts-results-$(date +%Y%m%d-%H%M).zip
cd out
if [[ -n "${BEST_ONLY:-}" ]]; then
  zip -qr "$Z" report.md failed.txt ./*.log ./*/best ./*/meta.json ./*/scored.json ./*/timings.jsonl 2>/dev/null || true
else
  zip -qr "$Z" . -x "*/_warm.wav"
fi
ls -la "$Z"
