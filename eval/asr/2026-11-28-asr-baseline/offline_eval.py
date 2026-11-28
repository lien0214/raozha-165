"""Offline accuracy + speed per language.

Usage: CUDA_VISIBLE_DEVICES=0 python -I offline_eval.py --data ~/remote/rao-zha-165/data/hf/x --out .
"""
import argparse
import glob
import json
import os
import random
import statistics
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jiwer  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

import textnorm as tn  # noqa: E402

# The model (whisper-large-v2 fine-tune) has NO <|nan|>/<|hak|> tokens; faster-whisper
# rejects language="nan"/"hak". The only usable "given" code for Hokkien/Hakka is zh.
GIVEN_LANG = {"zhtw": "zh", "hokkien": "zh", "hakka": "zh", "en": "en"}
EXPECTED_DETECT = {"zhtw": "zh", "hokkien": "zh", "hakka": "zh", "en": "en"}
N_SAMPLE = 100
SEED = 42


def load_items(data_dir, lang):
    items = []
    for txt in sorted(glob.glob(os.path.join(data_dir, lang, "*.txt"))):
        stem = txt[:-4]
        audio = next((stem + e for e in (".mp3", ".wav", ".flac") if os.path.exists(stem + e)), None)
        if audio is None:
            continue
        with open(txt, encoding="utf-8") as f:
            ref = f.read().strip()
        items.append({"key": os.path.basename(stem), "audio": audio, "ref": ref})
    return items


def pct(xs, p):
    xs = sorted(xs)
    if not xs:
        return None
    k = (len(xs) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def run_one(model, path, language):
    t0 = time.perf_counter()
    segs, info = model.transcribe(path, language=language, vad_filter=True, beam_size=5)
    text = "".join(s.text for s in segs)
    dt = time.perf_counter() - t0
    return text.strip(), info, dt


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--model", default=os.path.expanduser("~/remote/rao-zha-165/Taiwan-Tongues-ASR-CE/models"))
    args = ap.parse_args()

    model = WhisperModel(args.model, device="cuda", compute_type="float16")
    # warm-up (discarded)
    warm = load_items(args.data, "zhtw")[0]["audio"]
    for _ in range(2):
        run_one(model, warm, "zh")

    rows, summary = [], {}
    for lang in ("zhtw", "hokkien", "hakka", "en"):
        items = load_items(args.data, lang)
        rng = random.Random(SEED)
        sample = rng.sample(items, min(N_SAMPLE, len(items)))
        for it in sample:
            ref_raw = it["ref"]
            ref_for_cer = tn.strip_hokkien_romanization(ref_raw) if lang == "hokkien" else ref_raw
            r = {"lang": lang, "key": it["key"], "ref": ref_raw}
            for mode, code in (("given", GIVEN_LANG[lang]), ("auto", None)):
                hyp, info, dt = run_one(model, it["audio"], code)
                r[f"hyp_{mode}"] = hyp
                r[f"time_{mode}"] = dt
                r["dur"] = info.duration
                if mode == "auto":
                    r["detected"] = info.language
                    r["detected_p"] = info.language_probability
                if lang == "en":
                    rn, hn = tn.norm_en(ref_for_cer), tn.norm_en(hyp)
                    r[f"wer_{mode}"] = jiwer.wer(rn, hn) if rn else None
                    rn, hn = rn.replace(" ", ""), hn.replace(" ", "")
                else:
                    rn, hn = tn.norm_zh(ref_for_cer), tn.norm_zh(hyp)
                r[f"ref_norm"] = rn
                r[f"hyp_norm_{mode}"] = hn
                r[f"cer_{mode}"] = jiwer.cer(rn, hn) if rn else None
                r[f"script_{mode}"] = tn.script_profile(hyp)
            rows.append(r)
            print(lang, it["key"], round(r["dur"], 2), round(r["time_given"], 3), r["detected"], r["cer_given"], "|", ref_raw, "|", r["hyp_given"], flush=True)

        L = [r for r in rows if r["lang"] == lang and r["ref_norm"]]
        s = {"n": len(L), "audio_total_s": sum(r["dur"] for r in L)}
        for mode in ("given", "auto"):
            # corpus-level CER: total edits / total ref chars
            refs = [r["ref_norm"] for r in L]
            hyps = [r[f"hyp_norm_{mode}"] for r in L]
            s[f"cer_{mode}_corpus"] = jiwer.cer(refs, hyps)
            s[f"cer_{mode}_mean_utt"] = statistics.mean(r[f"cer_{mode}"] for r in L)
            if lang == "en":
                refs_w = [tn.norm_en(r["ref"]) for r in L]
                hyps_w = [tn.norm_en(r[f"hyp_{mode}"]) for r in L]
                s[f"wer_{mode}_corpus"] = jiwer.wer(refs_w, hyps_w)
            t = [r[f"time_{mode}"] for r in L]
            s[f"rtf_{mode}"] = sum(t) / s["audio_total_s"]
            s[f"lat_{mode}_p50"] = pct(t, 50)
            s[f"lat_{mode}_p95"] = pct(t, 95)
            kinds = {}
            for r in L:
                k = r[f"script_{mode}"]["kind"]
                kinds[k] = kinds.get(k, 0) + 1
            s[f"script_kinds_{mode}"] = kinds
        det = {}
        for r in L:
            det[r["detected"]] = det.get(r["detected"], 0) + 1
        s["detected_counts"] = det
        s["detect_acc_vs_expected"] = det.get(EXPECTED_DETECT[lang], 0) / len(L)
        s["dur_p50"] = pct([r["dur"] for r in L], 50)
        s["dur_max"] = max(r["dur"] for r in L)
        summary[lang] = s
        print(json.dumps({lang: s}, ensure_ascii=False), flush=True)

    meta = {
        "gpu": os.environ.get("CUDA_VISIBLE_DEVICES"),
        "compute_type": "float16",
        "transcribe_kwargs": {"vad_filter": True, "beam_size": 5, "vad_parameters": "faster-whisper defaults (Silero VAD)", "initial_prompt": None},
        "given_lang": GIVEN_LANG,
        "seed": SEED,
        "n_sample": N_SAMPLE,
        "warmup": "2 runs on zhtw[0] discarded",
    }
    with open(os.path.join(args.out, "offline_results.json"), "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "summary": summary, "rows": rows}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(args.out, "offline_rows.tsv"), "w", encoding="utf-8") as f:
        cols = ["lang", "key", "dur", "time_given", "time_auto", "detected", "detected_p", "cer_given", "cer_auto", "ref", "hyp_given", "hyp_auto"]
        f.write("\t".join(cols) + "\n")
        for r in rows:
            f.write("\t".join(str(r.get(c, "")).replace("\t", " ").replace("\n", " ") for c in cols) + "\n")


if __name__ == "__main__":
    main()
