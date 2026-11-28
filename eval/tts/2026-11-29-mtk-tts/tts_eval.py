"""聯發科華語 TTS 比較，用 Breeze-ASR-26 當評審（不換模型）。

引擎：
  breezyvoice   BreezyVoice-300M（CosyVoice，聲音複製；用 repo 附的示範聲音）
  breeze2-vits  Breeze2-VITS-onnx（BreezyVoice 蒸餾版，sherpa-onnx，CPU）
  vits-mr       vits-mr-20250709（sherpa-onnx，CPU）
兩種互評：
  TTS→STT  10 句臨櫃台詞 → TTS → ASR → 與原文的 CER（聽得懂嗎）
  STT→TTS  10 段真人錄音（國語 5、長輩台語 5）→ ASR 得到 A → TTS → ASR 得到 B → CER(A, B)（念得回來嗎）
台語 TTS（BreezyVoice 26）沒有開源，不在這裡。

Usage（ryan5080，在 BreezyVoice repo 目錄執行，因為它用相對路徑載資源）:
  cd ~/remote/rao-zha-165/tts/BreezyVoice && CUDA_VISIBLE_DEVICES=0 PYTHONUTF8=1 .venv/bin/python \
     ~/remote/rao-zha-165/experiments/2026-11-29-mtk-tts/tts_eval.py --out ~/remote/rao-zha-165/experiments/2026-11-29-mtk-tts/run
"""

import argparse
import json
import os
import random
import shutil
import sys
import time

R = os.path.expanduser("~/remote/rao-zha-165")
sys.path.insert(0, os.getcwd())  # BreezyVoice repo
sys.path.insert(0, f"{R}/experiments/2026-11-28-zh-nan-models")
import jiwer  # noqa: E402
import soundfile as sf  # noqa: E402
import torch  # noqa: E402
import torchaudio  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

# BreezyVoice 綁 torchaudio 2.3；Blackwell 只能用新版 torch（cu128），補回被移除的 API（不改 repo 原始碼）
torchaudio.set_audio_backend = lambda *a, **k: None


def _ta_load(path, *a, **k):
    data, sr = sf.read(path, dtype="float32", always_2d=True)
    return torch.from_numpy(data.T.copy()), sr


def _ta_save(path, wav, sr, *a, **k):
    sf.write(path, wav.detach().cpu().numpy().T, sr)


torchaudio.load, torchaudio.save = _ta_load, _ta_save

import textnorm as tn  # noqa: E402

LINES = [
    "阿嬤，這筆錢是要做什麼用的？",
    "真正的檢察官跟警察，不會叫您匯款或交錢。",
    "您先把電話掛掉，我們慢慢確認就好。",
    "我們幫您打165，問問看比較放心。",
    "這個帳戶是第一次往來，請問收款人是您的什麼人？",
    "要不要先打電話給您兒子，跟他說一聲？",
    "定存提前解約會損失利息，您確定今天要辦嗎？",
    "有人叫您不要跟家人講，這點要特別小心。",
    "這筆交易先暫停，您回家跟家人討論後再來也可以。",
    "您的錢還在帳戶裡，謝謝您願意多確認一下。",
]
PROMPT_WAV = "data/example.wav"
PROMPT_TXT = "在密碼學中，加密是將明文資訊改變為難以讀取的密文內容，使之不可讀的方法。只有擁有解密方法的對象,經由解密過程才能將密文還原為正常可讀的內容。"


def engines():
    out = {}

    def breezyvoice():
        from g2pw import G2PWConverter
        from single_inference import CustomCosyVoice, single_inference

        cv = CustomCosyVoice(f"{R}/tts/models/breezyvoice")
        conv = G2PWConverter()
        return lambda text, path: single_inference(PROMPT_WAV, text, path, cv, conv, PROMPT_TXT)

    def sherpa(name):
        import sherpa_onnx

        d = f"{R}/tts/models/{name}"
        onnx = next(f for f in os.listdir(d) if f.endswith(".onnx"))
        cfg = sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(
                vits=sherpa_onnx.OfflineTtsVitsModelConfig(
                    model=f"{d}/{onnx}", lexicon=f"{d}/lexicon.txt", tokens=f"{d}/tokens.txt"
                ),
                provider="cpu",
                num_threads=4,
            )
        )
        tts = sherpa_onnx.OfflineTts(cfg)

        def run(text, path):
            a = tts.generate(text, sid=0, speed=1.0)
            sf.write(path, a.samples, a.sample_rate)

        return run

    out["breezyvoice"] = breezyvoice
    out["breeze2-vits"] = lambda: sherpa("breeze2-vits")
    out["vits-mr"] = lambda: sherpa("vits-mr")
    return out


def cer(a: str, b: str) -> float:
    a, b = tn.norm_zh(a), tn.norm_zh(b)
    return jiwer.cer(a, b) if a else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--engines", default="breezyvoice,breeze2-vits,vits-mr")
    a = ap.parse_args()
    os.makedirs(f"{a.out}/audio", exist_ok=True)
    asr_model = WhisperModel(f"{R}/models_ct2/breeze-26", device="cuda", compute_type="float16")

    def asr(path):
        segs, _ = asr_model.transcribe(path, language="zh", vad_filter=True, beam_size=5)
        return "".join(s.text for s in segs).strip()

    # STT→TTS 的來源：國語 Common Voice 5 段、TaigiSpeech 長輩台語 5 段（不同意圖各一）
    sys.path.insert(0, f"{R}/experiments/2026-11-28-zh-nan-models")
    from compare import load_items

    cv = random.Random(7).sample(load_items(f"{R}/data/hf/x", "zhtw"), 5)
    split = f"{R}/data/taigispeech/data/test"
    meta = [json.loads(x) for x in open(f"{split}/metadata.jsonl", encoding="utf-8")]
    seen, taigi = set(), []
    for it in random.Random(7).sample(meta, len(meta)):
        if it["intent"] not in seen:
            seen.add(it["intent"])
            taigi.append(it)
        if len(taigi) == 5:
            break
    sources = [("zh", x["audio"]) for x in cv] + [("nan", os.path.join(split, x["file_name"])) for x in taigi]
    src_rows = []
    for i, (lang, path) in enumerate(sources):
        ext = os.path.splitext(path)[1]
        keep = f"{a.out}/audio/src{i:02d}_{lang}{ext}"
        shutil.copy(path, keep)
        src_rows.append({"i": i, "lang": lang, "audio": os.path.basename(keep), "stt": asr(path)})

    rows, summary = [], {}
    for name in a.engines.split(","):
        synth = engines()[name]()
        synth("暖機。", f"{a.out}/audio/_warm.wav")
        tts_stt, stt_tts, times, durs = [], [], [], []
        for i, text in enumerate(LINES):
            p = f"{a.out}/audio/{name}_line{i:02d}.wav"
            t = time.perf_counter()
            synth(text, p)
            dt = time.perf_counter() - t
            dur = sf.info(p).duration
            hyp = asr(p)
            c = cer(text, hyp)
            tts_stt.append(c)
            times.append(dt)
            durs.append(dur)
            rows.append({"engine": name, "kind": "tts_stt", "i": i, "text": text, "asr": hyp, "cer": c, "audio": os.path.basename(p), "synth_s": dt, "dur_s": dur})
        for s in src_rows:
            if not tn.norm_zh(s["stt"]):
                continue
            p = f"{a.out}/audio/{name}_src{s['i']:02d}.wav"
            synth(s["stt"], p)
            back = asr(p)
            c = cer(s["stt"], back)
            stt_tts.append(c)
            rows.append({"engine": name, "kind": "stt_tts", "i": s["i"], "lang": s["lang"], "text": s["stt"], "asr": back, "cer": c, "audio": os.path.basename(p), "src_audio": s["audio"]})
        summary[name] = {
            "tts_stt_cer": sum(tts_stt) / len(tts_stt),
            "stt_tts_cer": sum(stt_tts) / max(1, len(stt_tts)),
            "rtf": sum(times) / sum(durs),
            "synth_s_mean": sum(times) / len(times),
        }
        print(name, json.dumps(summary[name]), flush=True)
    os.remove(f"{a.out}/audio/_warm.wav")
    with open(f"{a.out}/tts_results.json", "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "sources": src_rows, "rows": rows, "lines": LINES}, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
