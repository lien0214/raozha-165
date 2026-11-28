"""沒有 GPU 時，Breeze-ASR-26 用 CPU（int8）跑得動嗎？（不換模型）

跟 apps/asr 的設定一樣：
  定稿   beam 5、vad_filter、condition_on_previous_text=False、without_timestamps
  暫定字幕 beam 1、只轉前 2 秒（講話中每秒轉一次，越講越長；這裡量 2 秒的情況）
比較：GPU fp16（參考）vs CPU int8 × 4／8／16 執行緒（大約對應 AWS c7i.xlarge／2xlarge／4xlarge 的 vCPU 數）
樣本：TaigiSpeech 長輩台語 30 句（看意圖準確率有沒有因 int8 掉）＋ 國語 Common Voice 20 句
音訊先解碼成 numpy（serving 也是），不算解碼時間。

⚠️ ryan5080 是 i7-14700K（桌機 P-core，單核比雲端 Xeon 快），CPU 數字偏樂觀。

Usage（ryan5080，GPU 0；跑的時候不要有其他 CPU 重的工作）:
  CUDA_VISIBLE_DEVICES=0 python -I cpu_bench.py --out run
"""

import argparse
import json
import os
import random
import sys
import time

R = os.path.expanduser("~/remote/rao-zha-165")
sys.path.insert(0, f"{R}/experiments/2026-11-28-zh-nan-models")
from faster_whisper import WhisperModel, decode_audio  # noqa: E402

from compare import MODELS, load_items, pct  # noqa: E402
from taigispeech_eval import classify  # noqa: E402

SR = 16000
CONFIGS = [("gpu-fp16", "cuda", "float16", 0), ("cpu-int8-4t", "cpu", "int8", 4), ("cpu-int8-8t", "cpu", "int8", 8), ("cpu-int8-16t", "cpu", "int8", 16)]


def run(model, audio, final):
    segs, _ = model.transcribe(
        audio,
        language="zh",
        beam_size=5 if final else 1,
        vad_filter=final,
        condition_on_previous_text=False,
        without_timestamps=True,
    )
    return "".join(s.text for s in segs).strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    split = f"{R}/data/taigispeech/data/test"
    meta = [json.loads(x) for x in open(f"{split}/metadata.jsonl", encoding="utf-8")]
    taigi = random.Random(29).sample(meta, 30)
    zh = random.Random(29).sample(load_items(f"{R}/data/hf/x", "zhtw"), 20)
    items = [("nan", os.path.join(split, t["file_name"]), t["intent"]) for t in taigi] + [("zh", z["audio"], None) for z in zh]
    audios = [decode_audio(p, sampling_rate=SR) for _, p, _ in items]

    summary, rows = {}, []
    for name, device, ctype, threads in CONFIGS:
        kw = {"cpu_threads": threads} if device == "cpu" else {}
        t0 = time.perf_counter()
        model = WhisperModel(MODELS["breeze-26"], device=device, compute_type=ctype, **kw)
        load_s = time.perf_counter() - t0
        run(model, audios[0], True)  # 暖機
        fin, part, ok = [], [], 0
        for (lang, path, intent), audio in zip(items, audios):
            t = time.perf_counter()
            hyp = run(model, audio, True)
            dt = time.perf_counter() - t
            fin.append((dt, len(audio) / SR))
            t = time.perf_counter()
            run(model, audio[: 2 * SR], False)
            part.append(time.perf_counter() - t)
            if intent:
                ok += classify(hyp) == intent
            rows.append({"cfg": name, "lang": lang, "file": os.path.basename(path), "hyp": hyp, "final_s": dt, "dur_s": len(audio) / SR})
        lat = [d for d, _ in fin]
        summary[name] = {
            "load_s": round(load_s, 1),
            "final_p50": round(pct(lat, 50), 2),
            "final_p95": round(pct(lat, 95), 2),
            "rtf": round(sum(lat) / sum(s for _, s in fin), 3),
            "partial2s_p50": round(pct(part, 50), 2),
            "partial2s_p95": round(pct(part, 95), 2),
            "taigi_intent_acc_30": round(ok / len(taigi), 3),
            "audio_s_mean": round(sum(s for _, s in fin) / len(fin), 2),
        }
        print(name, json.dumps(summary[name]), flush=True)
        del model
    with open(f"{a.out}/cpu_results.json", "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "rows": rows}, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
