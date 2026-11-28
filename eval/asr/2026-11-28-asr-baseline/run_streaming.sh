#!/usr/bin/env bash
# Runs all streaming / concurrency benchmarks against a service already started via serve.py on GPU 0.
set -u
cd "$(dirname "$0")"
source ~/remote/rao-zha-165/Taiwan-Tongues-ASR-CE/asr_api/bin/activate
PY="python -I"

# --- per-language, single stream (as implemented: language forced to zh by server) ---
$PY stream_bench.py --lang zhtw    --sessions 5 --utts 4 --tag c1_zhtw
$PY stream_bench.py --lang hokkien --sessions 4 --utts 5 --tag c1_hokkien
$PY stream_bench.py --lang hakka   --sessions 5 --utts 3 --tag c1_hakka
$PY stream_bench.py --lang en      --sessions 5 --utts 4 --tag c1_en_wszh
$PY stream_bench.py --lang en      --sessions 5 --utts 4 --ws-lang en --tag c1_en_wsen

# --- concurrency: zhtw, ~30 s streams (8 utts), N simultaneous ---
for N in 1 2 4 8; do
  nvidia-smi -i 0 --query-gpu=timestamp,memory.used,utilization.gpu --format=csv,noheader,nounits -lms 250 > gpu_c${N}.csv &
  MON=$!
  $PY stream_bench.py --lang zhtw --sessions $(( N<4 ? 4 : N )) --utts 8 --concurrency $N --seed 7 --tag conc_${N}
  kill $MON
done
echo ALLDONE
