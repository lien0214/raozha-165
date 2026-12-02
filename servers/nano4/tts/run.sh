#!/usr/bin/env bash
# 華語 TTS 比較：每個模型、每句合成 N 版 → Breeze-ASR-26 反向辨識自動挑最好的一版 → report.md
# 用法：bash run.sh indextts2 [N]        （N 預設 5）
#       bash run.sh all [N]              （engines/ 底下全部）
# 參考聲音：預設用 BreezyVoice 附的台灣腔範例（Apache-2.0）；要換成組員錄音就設
#   REF_WAV=/path/to/ref.wav REF_TEXT="錄音內容的逐字稿"
set -euo pipefail
cd "$(dirname "$0")"
HERE=$PWD
export PATH="$HOME/.local/bin:$PATH"
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh

N=${2:-5}
mkdir -p ref out
if [[ -z "${REF_WAV:-}" ]]; then
  [[ -f ref/example.wav ]] || curl -fsSL -o ref/example.wav \
    https://raw.githubusercontent.com/mtkresearch/BreezyVoice/d592c9d3e8927a0f53f68616387060dcd32a05ea/data/example.wav
  REF_WAV=$PWD/ref/example.wav
  REF_TEXT="在密碼學中，加密是將明文資訊改變為難以讀取的密文內容，使之不可讀的方法。只有擁有解密方法的對象，經由解密過程，才能將密文還原為正常可讀的內容。"
fi
export REF_WAV REF_TEXT

models=("$1")
[[ "$1" == all ]] && models=($(ls engines))

for m in "${models[@]}"; do
  echo "=== $m"
  [[ -f envs/$m/.ok ]] || { bash engines/$m/setup.sh "$PWD/envs/$m" "$PWD/src" && touch envs/$m/.ok; } \
    || { echo "$m setup 失敗" | tee -a out/failed.txt; continue; }
  # 每個模型在自己的環境、自己的工作目錄裡合成（synth.py 統一介面：lines ref_wav ref_text out_dir N）
  wd=$(cat "envs/$m/workdir" 2>/dev/null || echo "$PWD")
  if ! ( cd "$wd" && "$HERE/envs/$m/.venv/bin/python" "$HERE/engines/$m/synth.py" \
      "$HERE/lines.json" "$REF_WAV" "$REF_TEXT" "$HERE/out/$m" "$N" ) 2>&1 | tee "out/$m.log"; then
    echo "$m synth 失敗" | tee -a out/failed.txt
  fi
done

# 反向辨識打分（共用一個環境）
[[ -f envs/_asr/.ok ]] || { uv venv -q -p 3.11 envs/_asr/.venv && \
  VIRTUAL_ENV=envs/_asr/.venv uv pip install -q torch transformers soundfile numpy accelerate && touch envs/_asr/.ok; }
envs/_asr/.venv/bin/python score.py lines.json out
bash pack.sh   # 整理成 zip 帶回來
echo "→ out/report.md；挑好的版本在 out/<模型>/best/；zip 在 $HERE"
