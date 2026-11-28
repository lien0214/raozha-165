#!/usr/bin/env bash
# 下載並轉換國語／台語候選模型為 CTranslate2 float16（faster-whisper 用）
set -euo pipefail
cd ~/remote/rao-zha-165/Taiwan-Tongues-ASR-CE && source asr_api/bin/activate
H=~/remote/rao-zha-165/models_hf; C=~/remote/rao-zha-165/models_ct2
INC=(--include "*.json" "*.txt" "*.safetensors" "LICENSE" "README.md")
hf download MediaTek-Research/Breeze-ASR-25 "${INC[@]}" --local-dir $H/breeze-25
hf download MediaTek-Research/Breeze-ASR-26 "${INC[@]}" --local-dir $H/breeze-26
hf download chienhsinlin/helioslm-asr-tw-v6m "${INC[@]}" --local-dir $H/helios-v6m
# Breeze-26 沒附 tokenizer.json；HeliosLM 沒附 preprocessor_config.json（large-v3 需要 128 mel）
[ -f $H/breeze-26/tokenizer.json ] || cp $H/breeze-25/tokenizer.json $H/breeze-26/tokenizer.json
[ -f $H/helios-v6m/preprocessor_config.json ] || hf download openai/whisper-large-v3 preprocessor_config.json --local-dir $H/helios-v6m
for m in breeze-25 breeze-26 helios-v6m; do
  [ -f $C/$m/model.bin ] && continue
  ct2-transformers-converter --model $H/$m --output_dir $C/$m --quantization float16 \
    --copy_files tokenizer.json preprocessor_config.json
done
du -sh $C/*
echo PREP_DONE
