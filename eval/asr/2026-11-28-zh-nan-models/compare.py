"""國語／台語候選模型比較（同一份樣本、同一套正規化）。

Usage: CUDA_VISIBLE_DEVICES=0 python -I compare.py --data ~/remote/rao-zha-165/data/hf/x --out .
樣本：與 2026-11-28-asr-baseline 相同（seed 42，每語言最多 100 句），語言一律給 zh。
"""
import argparse
import gc
import json
import os
import random
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jiwer  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

import textnorm as tn  # noqa: E402

R = os.path.expanduser("~/remote/rao-zha-165")
MODELS = {
    "taiwan-tongues": f"{R}/Taiwan-Tongues-ASR-CE/models",
    "breeze-25": f"{R}/models_ct2/breeze-25",
    "breeze-26": f"{R}/models_ct2/breeze-26",
    "helios-v6m": f"{R}/models_ct2/helios-v6m",
}
LANGS = ("zhtw", "hokkien")
SEED, N = 42, 100
LONG = 6  # 參考答案正規化後 ≥ 6 字算「句子」，其餘多是單詞


def load_items(data_dir, lang):
    import glob
    items = []
    for txt in sorted(glob.glob(os.path.join(data_dir, lang, "*.txt"))):
        stem = txt[:-4]
        audio = next((stem + e for e in (".mp3", ".wav", ".flac") if os.path.exists(stem + e)), None)
        if audio:
            items.append({"key": os.path.basename(stem), "audio": audio,
                          "ref": open(txt, encoding="utf-8").read().strip()})
    return items


def pct(xs, p):
    xs = sorted(xs)
    k = (len(xs) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--models", default=",".join(MODELS))
    a = ap.parse_args()

    samples = {}
    for lang in LANGS:
        items = load_items(a.data, lang)
        samples[lang] = random.Random(SEED).sample(items, min(N, len(items)))

    rows, summary = [], {}
    for name in a.models.split(","):
        t0 = time.perf_counter()
        model = WhisperModel(MODELS[name], device="cuda", compute_type="float16")
        load_s = time.perf_counter() - t0
        for _ in range(2):  # 暖機，丟掉
            list(model.transcribe(samples["zhtw"][0]["audio"], language="zh", vad_filter=True)[0])
        summary[name] = {"load_s": load_s}
        for lang in LANGS:
            L = []
            for it in samples[lang]:
                ref = tn.strip_hokkien_romanization(it["ref"]) if lang == "hokkien" else it["ref"]
                t = time.perf_counter()
                segs, info = model.transcribe(it["audio"], language="zh", vad_filter=True, beam_size=5)
                hyp = "".join(s.text for s in segs).strip()
                dt = time.perf_counter() - t
                rn, hn = tn.norm_zh(ref), tn.norm_zh(hyp)
                if not rn:
                    continue
                r = {"model": name, "lang": lang, "key": it["key"], "ref": it["ref"], "hyp": hyp,
                     "ref_norm": rn, "hyp_norm": hn, "cer": jiwer.cer(rn, hn), "dur": info.duration,
                     "time": dt, "script": tn.script_profile(hyp)["kind"]}
                rows.append(r)
                L.append(r)
                print(name, lang, it["key"], round(dt, 2), round(r["cer"], 2), "|", it["ref"], "|", hyp, flush=True)
            longs = [r for r in L if len(r["ref_norm"]) >= LONG]
            s = {
                "n": len(L), "n_long": len(longs),
                "cer": jiwer.cer([r["ref_norm"] for r in L], [r["hyp_norm"] for r in L]),
                "cer_long": jiwer.cer([r["ref_norm"] for r in longs], [r["hyp_norm"] for r in longs]) if longs else None,
                "exact": sum(r["cer"] == 0 for r in L) / len(L),
                "rtf": sum(r["time"] for r in L) / sum(r["dur"] for r in L),
                "lat_p50": pct([r["time"] for r in L], 50), "lat_p95": pct([r["time"] for r in L], 95),
                "scripts": {k: sum(r["script"] == k for r in L) for k in ("han", "latin", "mixed", "empty")},
            }
            summary[name][lang] = s
            print(json.dumps({name: {lang: s}}, ensure_ascii=False), flush=True)
        del model
        gc.collect()

    meta = {"gpu": os.environ.get("CUDA_VISIBLE_DEVICES"), "compute_type": "float16", "language": "zh",
            "beam_size": 5, "vad_filter": True, "seed": SEED, "n": N, "long_threshold_chars": LONG,
            "warmup": "2 runs discarded per model", "models": {k: MODELS[k] for k in a.models.split(",")}}
    with open(os.path.join(a.out, "compare_results.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "summary": summary, "rows": rows}, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
