#!/usr/bin/env bash
# 把 GPU 機器的 asr、embed 轉到本機（port 讀 config.yaml），斷線 3 秒後重連。
set -euo pipefail
cd "$(dirname "$0")/.."
g() { python3 scripts/config.py get "$@"; }
H=$(g tunnel.ssh_host) A=$(g ports.asr 8100) E=$(g ports.embed 8102) RA=$(g tunnel.remote_asr 8100) RE=$(g tunnel.remote_embed 8102)
[ -n "$H" ] || { echo "config.yaml 沒有 tunnel.ssh_host"; exit 1; }
while true; do
  ssh -N -o ServerAliveInterval=10 -o ServerAliveCountMax=3 -o ConnectTimeout=10 -o ExitOnForwardFailure=yes \
    -L "$A:127.0.0.1:$RA" -L "$E:127.0.0.1:$RE" "$H" || true
  echo "$(date +%T) 斷線，3 秒後重連"
  sleep 3
done
