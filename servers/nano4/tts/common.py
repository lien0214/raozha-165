"""各模型 synth.py 共用：讀參數、每句 N 版的迴圈、記錄時間與 VRAM。"""
import json
import sys
import time
from pathlib import Path


def args():
    lines, ref_wav, ref_text, out, n = sys.argv[1:6]
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    return json.load(open(lines, encoding="utf-8")), ref_wav, ref_text, out, int(n)


def run(name, load, synth):
    """load() → model；synth(model, text, ref_wav, ref_text, out_path) 寫出 wav。"""
    import soundfile as sf
    import torch

    lines, ref_wav, ref_text, out, n = args()
    t = time.time()
    model = load()
    meta = {"model": name, "load_s": round(time.time() - t, 1), "gpu": torch.cuda.get_device_name(0)}
    synth(model, "你好。", ref_wav, ref_text, str(out / "_warm.wav"))  # 暖機，不計時
    (out / "_warm.wav").unlink(missing_ok=True)
    torch.cuda.reset_peak_memory_stats()
    with open(out / "timings.jsonl", "w", encoding="utf-8") as log:
        for lid, text in lines:
            for k in range(1, n + 1):
                f = out / f"{lid}-v{k}.wav"
                t = time.time()
                synth(model, text, ref_wav, ref_text, str(f))
                dt = time.time() - t
                dur = sf.info(str(f)).duration
                row = {"line": lid, "take": k, "file": f.name, "text": text, "synth_s": round(dt, 2),
                       "audio_s": round(dur, 2), "rtf": round(dt / dur, 3) if dur else None}
                log.write(json.dumps(row, ensure_ascii=False) + "\n")
                print(f"{f.name} {dt:.1f}s / {dur:.1f}s audio", flush=True)
    meta["peak_vram_gb"] = round(torch.cuda.max_memory_allocated() / 2**30, 2)
    json.dump(meta, open(out / "meta.json", "w"), ensure_ascii=False, indent=1)
    print(meta, flush=True)
