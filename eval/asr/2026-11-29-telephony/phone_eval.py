"""電話音質對 Breeze-ASR-26 的影響（不換模型，只換音訊）。

三種音訊：
  wide   原始錄音（16 kHz 以上）
  narrow 降到 8 kHz（網路電話／手機窄頻）
  g711   300–3400 Hz 帶通 + 8 kHz μ-law（市話 PSTN 的 G.711，最差情況）
資料與指標沿用 2026-11-28-zh-nan-models：
  國語 Common Voice 100 句、台語 Common Voice 100 句 → CER
  TaigiSpeech 長輩台語 960 句 → 關鍵詞意圖準確率（同一組固定規則）

Usage（ryan5080）:
  CUDA_VISIBLE_DEVICES=0 python -I phone_eval.py --cv ~/remote/rao-zha-165/data/hf/x \
      --taigi ~/remote/rao-zha-165/data/taigispeech --out run
"""

import argparse
import json
import os
import random
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PREV = os.path.join(os.path.dirname(HERE), "2026-11-28-zh-nan-models")
sys.path.insert(0, PREV)
import jiwer  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

import textnorm as tn  # noqa: E402
from compare import LANGS, MODELS, N, SEED, load_items, pct  # noqa: E402
from taigispeech_eval import classify  # noqa: E402

CONDS = {
    "wide": None,
    "narrow": ["-ar", "8000", "-c:a", "pcm_s16le"],
    "g711": ["-af", "highpass=f=300,lowpass=f=3400", "-ar", "8000", "-c:a", "pcm_mulaw"],
}


def convert(src: str, cond: str, cache: str) -> str:
    if CONDS[cond] is None:
        return src
    dst = os.path.join(cache, cond, os.path.basename(src).rsplit(".", 1)[0] + ".wav")
    if not os.path.exists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-ac", "1", *CONDS[cond], dst], check=True)
    return dst


def asr(model, path: str) -> tuple[str, float]:
    t = time.perf_counter()
    segs, _ = model.transcribe(path, language="zh", vad_filter=True, beam_size=5)
    return "".join(s.text for s in segs).strip(), time.perf_counter() - t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cv", required=True)
    ap.add_argument("--taigi", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default="breeze-26")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    cache = os.path.join(a.out, "audio")

    model = WhisperModel(MODELS[a.model], device="cuda", compute_type="float16")
    cv = {lang: random.Random(SEED).sample(load_items(a.cv, lang), N) for lang in LANGS}
    split = os.path.join(a.taigi, "data", "test")
    taigi = [json.loads(line) for line in open(os.path.join(split, "metadata.jsonl"), encoding="utf-8")]
    for _ in range(2):  # 暖機
        asr(model, cv["zhtw"][0]["audio"])

    rows, summary = [], {"model": a.model, "conds": list(CONDS)}
    for cond in CONDS:
        s = summary[cond] = {}
        for lang in LANGS:
            refs, hyps = [], []
            for it in cv[lang]:
                ref = tn.strip_hokkien_romanization(it["ref"]) if lang == "hokkien" else it["ref"]
                hyp, dt = asr(model, convert(it["audio"], cond, cache))
                rn, hn = tn.norm_zh(ref), tn.norm_zh(hyp)
                if rn:
                    refs.append(rn)
                    hyps.append(hn)
                rows.append({"cond": cond, "set": lang, "key": it["key"], "ref": ref, "hyp": hyp, "time": dt})
            s[f"cer_{lang}"] = jiwer.cer(refs, hyps)
        ok, none, times = 0, 0, []
        for it in taigi:
            hyp, dt = asr(model, convert(os.path.join(split, it["file_name"]), cond, cache))
            pred = classify(hyp)
            ok += pred == it["intent"]
            none += pred == "NONE"
            times.append(dt)
            rows.append({"cond": cond, "set": "taigispeech", "key": it["file_name"], "intent": it["intent"], "hyp": hyp, "pred": pred, "time": dt})
        s["taigi_intent_acc"] = ok / len(taigi)
        s["taigi_none_rate"] = none / len(taigi)
        s["taigi_n"] = len(taigi)
        s["lat_p50"] = pct(times, 50)
        print(cond, json.dumps(s, ensure_ascii=False), flush=True)

    # 每種情況各挑 5 句台語，列出三種音訊的輸出，方便人工看
    by = {}
    for r in rows:
        if r["set"] == "taigispeech":
            by.setdefault(r["key"], {})[r["cond"]] = r["hyp"]
    examples = [{"file": k, **v} for k, v in list(by.items())[::120][:8]]
    with open(os.path.join(a.out, "phone_results.json"), "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "examples": examples, "rows": rows}, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
