"""TaigiSpeech（真人台語、多數 54 歲以上）意圖可辨識度測試。

資料集沒有逐字稿，只有 8 類意圖標籤，所以不算 CER，改測：
  ASR 輸出 → 固定關鍵字規則 → 意圖，看猜對多少。
關鍵字規則在看到任何模型輸出之前寫好，之後不依結果調整（避免偏袒某個模型）。
這是代理指標：規則漏掉的說法會拉低所有模型的分數，但不同模型之間可以相對比較。

Usage: CUDA_VISIBLE_DEVICES=0 python -I taigispeech_eval.py --data ~/remote/rao-zha-165/data/taigispeech --out run_taigi
"""
import argparse
import gc
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import opencc  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

from compare import MODELS, pct  # noqa: E402

_s2t = opencc.OpenCC("s2t")

# 華語＋台語漢字常見寫法。依序判斷：取消 → 燈（關/開）→ 跌倒 → 呼吸胸口 → 疼痛 → 聯絡人 → 求救
KW = {
    "CANCEL_ALERT": r"取消|不用了|不需要|毋免|免啦|免了|沒事|無代誌|無事|停止|誤按|按錯|不小心",
    "LIGHT": r"燈|電火|火",
    "LIGHT_OFF": r"關|熄|切|禁|暗",
    "LIGHT_ON": r"開|點|光|著",
    "FALL_HELP": r"跌倒|跋倒|摔|跌|跋|倒落|倒咧|爬不起|起不來|徛袂起|起袂來",
    "BREATHING_CHEST_EMERG": r"喘|呼吸|胸|心臟|心口|透袂|氣不|氣袂|悶",
    "PAIN_GENERAL": r"痛|疼|艱苦|不舒服|無爽快|難受|酸",
    "CALL_CONTACT": r"電話|聯絡|叫.{0,3}(兒子|女兒|後生|查某囝|囝|孫|家人|阮翁|阮某|先生|太太)|打給|拍予|敲予|撥",
    "SOS_CALL": r"救命|救人|緊急|幫忙|鬥相共|救護|119|一一九|報警|來人|有人|求救|SOS",
}


def classify(text: str) -> str:
    t = _s2t.convert(text or "").replace("臺", "台")
    if re.search(KW["CANCEL_ALERT"], t):
        return "CANCEL_ALERT"
    if re.search(KW["LIGHT"], t):
        if re.search(KW["LIGHT_OFF"], t):
            return "LIGHT_OFF"
        if re.search(KW["LIGHT_ON"], t):
            return "LIGHT_ON"
    for k in ("FALL_HELP", "BREATHING_CHEST_EMERG", "PAIN_GENERAL", "CALL_CONTACT", "SOS_CALL"):
        if re.search(KW[k], t):
            return k
    return "NONE"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--models", default=",".join(MODELS))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    split = os.path.join(a.data, "data", "test")
    items = [json.loads(line) for line in open(os.path.join(split, "metadata.jsonl"), encoding="utf-8")]
    ages = {}
    for sp in {it["speaker_id"] for it in items}:
        p = os.path.join(a.data, "metadata", f"{sp}_profile.json")
        if os.path.exists(p):
            ages[sp] = json.load(open(p, encoding="utf-8"))["profile"].get("age")

    rows, summary = [], {"speaker_ages": ages}
    for name in a.models.split(","):
        model = WhisperModel(MODELS[name], device="cuda", compute_type="float16")
        for _ in range(2):
            list(model.transcribe(os.path.join(split, items[0]["file_name"]), language="zh", vad_filter=True)[0])
        L = []
        for it in items:
            path = os.path.join(split, it["file_name"])
            t = time.perf_counter()
            segs, info = model.transcribe(path, language="zh", vad_filter=True, beam_size=5)
            hyp = "".join(s.text for s in segs).strip()
            dt = time.perf_counter() - t
            pred = classify(hyp)
            r = {"model": name, "file": it["file_name"], "speaker": it["speaker_id"], "intent": it["intent"],
                 "hyp": hyp, "pred": pred, "ok": pred == it["intent"], "dur": info.duration, "time": dt}
            rows.append(r)
            L.append(r)
            print(name, it["file_name"], it["intent"], pred, round(dt, 2), "|", hyp, flush=True)
        per_intent = {k: sum(r["ok"] for r in L if r["intent"] == k) / max(1, sum(r["intent"] == k for r in L))
                      for k in sorted({r["intent"] for r in L})}
        per_speaker = {s: sum(r["ok"] for r in L if r["speaker"] == s) / sum(r["speaker"] == s for r in L)
                       for s in sorted({r["speaker"] for r in L})}
        summary[name] = {
            "n": len(L), "intent_acc": sum(r["ok"] for r in L) / len(L),
            "none_rate": sum(r["pred"] == "NONE" for r in L) / len(L),
            "empty_rate": sum(not r["hyp"] for r in L) / len(L),
            "per_intent": per_intent, "per_speaker": per_speaker,
            "rtf": sum(r["time"] for r in L) / sum(r["dur"] for r in L),
            "lat_p50": pct([r["time"] for r in L], 50), "lat_p95": pct([r["time"] for r in L], 95),
        }
        print(json.dumps({name: summary[name]}, ensure_ascii=False), flush=True)
        del model
        gc.collect()

    # 每個意圖各挑 3 句，列出所有模型的輸出，方便人工看
    by_file = defaultdict(dict)
    for r in rows:
        by_file[r["file"]][r["model"]] = r["hyp"]
    examples, seen = [], Counter()
    for it in items:
        if seen[it["intent"]] < 3 and it["file_name"] in by_file:
            seen[it["intent"]] += 1
            examples.append({"file": it["file_name"], "intent": it["intent"], "speaker": it["speaker_id"],
                             **by_file[it["file_name"]]})
    meta = {"keyword_rules": KW, "language": "zh", "beam_size": 5, "vad_filter": True,
            "note": "rules fixed before seeing outputs; proxy metric, relative comparison only"}
    with open(os.path.join(a.out, "taigispeech_results.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "summary": summary, "examples": examples, "rows": rows}, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
