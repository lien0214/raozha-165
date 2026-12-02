#!/usr/bin/env bash
# 把結果打包帶回來（只有數字和模型輸出，沒有模型檔）。產生 nano4-results-<日期>.tgz
set -euo pipefail
cd "$(dirname "$0")"
OUT=nano4-results-$(date +%Y%m%d-%H%M).tgz
tar czf "$OUT" results logs results-gpu.txt 2>/dev/null || tar czf "$OUT" results logs
ls -la "$OUT"
