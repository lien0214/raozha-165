"""現成語音情緒模型的可行性測試（ryan5080 GPU 1）：emotion2vec+ base／large、SenseVoiceSmall。

只測「能不能跑、多快、吃多少顯示卡記憶體、輸出長什麼樣」，沒有情緒的標準答案，不算準確率。
音檔：taigispeech 測試集（台語）抽樣＋mtk-tts 合成語音。結果寫到 run/（不進 git）。
授權：模型權重是 FunASR Model License v1.1（可使用、修改、分享；要標示來源、保留模型名稱），程式碼 MIT。
"""

from __future__ import annotations

import glob
import json
import random
import statistics
import sys
import time
from pathlib import Path

import torch
from funasr import AutoModel

ROOT = Path.home() / "remote/rao-zha-165"
OUT = Path(__file__).parent / "run"
OUT.mkdir(exist_ok=True)
N = int(sys.argv[1]) if len(sys.argv) > 1 else 60

random.seed(0)
taigi = sorted(glob.glob(str(ROOT / "data/taigispeech/data/test/audio/*")))
tts = sorted(glob.glob(str(ROOT / "experiments/2026-11-29-mtk-tts/run/audio/*.wav")))
clips = [("taigi", p) for p in random.sample(taigi, min(N, len(taigi)))] + [("tts", p) for p in tts[: N // 2]]
print(f"clips: {len(clips)} (taigi {min(N, len(taigi))}, tts {min(N // 2, len(tts))})", flush=True)

MODELS = {
    "emotion2vec_plus_base": dict(model="emotion2vec/emotion2vec_plus_base", hub="hf"),
    "emotion2vec_plus_large": dict(model="emotion2vec/emotion2vec_plus_large", hub="hf"),
    "sensevoice_small": dict(model="FunAudioLLM/SenseVoiceSmall", hub="hf"),
}

summary = {}
for name, kw in MODELS.items():
    torch.cuda.empty_cache()
    torch.cuda.reset_peak_memory_stats()
    t0 = time.time()
    m = AutoModel(model=kw["model"], hub=kw["hub"], device="cuda:0", disable_update=True)
    load_s = time.time() - t0
    rows, lat = [], []
    for i, (src, p) in enumerate(clips):
        t = time.time()
        if name.startswith("emotion2vec"):
            r = m.generate(p, granularity="utterance", extract_embedding=False)[0]
            top = max(range(len(r["scores"])), key=lambda k: r["scores"][k])
            out = {"label": r["labels"][top], "score": round(float(r["scores"][top]), 3),
                   "all": {lb: round(float(s), 3) for lb, s in zip(r["labels"], r["scores"])}}
        else:
            r = m.generate(input=p, language="auto", use_itn=False)[0]
            out = {"raw": r["text"][:160]}  # 例如 <|zh|><|SAD|><|Speech|><|woitn|>…
        dt = time.time() - t
        if i >= 2:  # 前兩個當暖機
            lat.append(dt)
        rows.append({"src": src, "file": Path(p).name, "sec": round(dt, 3), **out})
    peak = torch.cuda.max_memory_allocated() / 2**20
    (OUT / f"{name}.jsonl").write_text("\n".join(json.dumps(x, ensure_ascii=False) for x in rows) + "\n")
    labels = {}
    for x in rows:
        k = x.get("label") or next((tag for tag in ("HAPPY", "SAD", "ANGRY", "NEUTRAL", "FEARFUL", "DISGUSTED", "SURPRISED", "EMO_UNKNOWN") if tag in x.get("raw", "")), "?")
        labels[k] = labels.get(k, 0) + 1
    summary[name] = {
        "load_s": round(load_s, 1),
        "p50_s": round(statistics.median(lat), 3),
        "p95_s": round(sorted(lat)[int(len(lat) * 0.95) - 1], 3),
        "peak_gpu_mib": round(peak),
        "labels": dict(sorted(labels.items(), key=lambda kv: -kv[1])),
    }
    print(name, json.dumps(summary[name], ensure_ascii=False), flush=True)
    del m

(OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1))
print("done", flush=True)
