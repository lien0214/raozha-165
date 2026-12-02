"""反向辨識打分：每個檔案丟 Breeze-ASR-26，跟原句算 CER；每句挑 CER 最低的一版放到 best/；寫 report.md。
用法：python score.py lines.json out
CER 只看「念得對不對」（漏字、念錯字），不代表好不好聽——前幾名還是要人聽。"""
import json
import re
import shutil
import sys
from pathlib import Path

import numpy as np
import soundfile as sf
import torch
from transformers import pipeline

lines = dict(json.load(open(sys.argv[1], encoding="utf-8")))
out = Path(sys.argv[2])
asr = pipeline("automatic-speech-recognition", model="MediaTek-Research/Breeze-ASR-26",
               torch_dtype=torch.float16, device=0)


def norm(s):
    return re.sub(r"[\s，。？！、,.?!「」：；…]", "", s).lower()


def cer(hyp, ref):
    h, r = norm(hyp), norm(ref)
    d = list(range(len(h) + 1))
    for i, rc in enumerate(r, 1):
        prev, d[0] = d[0], i
        for j, hc in enumerate(h, 1):
            prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (rc != hc))
    return d[len(h)] / max(len(r), 1)


def load16k(f):
    x, sr = sf.read(f, dtype="float32", always_2d=True)
    x = x.mean(axis=1)
    n = int(len(x) * 16000 / sr)
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype("float32")


summary, per_line = [], {}
for mdir in sorted(p for p in out.iterdir() if p.is_dir()):
    tf = mdir / "timings.jsonl"
    if not tf.exists():
        continue
    rows = [json.loads(x) for x in open(tf, encoding="utf-8")]
    for r in rows:
        r["asr"] = asr({"raw": load16k(str(mdir / r["file"])), "sampling_rate": 16000},
                       generate_kwargs={"language": "zh", "task": "transcribe"})["text"].strip()
        r["cer"] = round(cer(r["asr"], lines[r["line"]]), 3)
        print(f"{mdir.name:10s} {r['file']:12s} CER {r['cer']:.2f}  {r['asr']}", flush=True)
    json.dump(rows, open(mdir / "scored.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    best_dir = mdir / "best"
    shutil.rmtree(best_dir, ignore_errors=True)
    best_dir.mkdir()
    bests = []
    for lid in lines:
        cand = [r for r in rows if r["line"] == lid]
        if not cand:
            continue
        # 先比 CER；平手時挑長度最接近各版中位數的（避開忽快忽慢、亂停頓的版本）
        med = sorted(r["audio_s"] for r in cand)[len(cand) // 2]
        b = min(cand, key=lambda r: (r["cer"], abs(r["audio_s"] - med), r["take"]))
        shutil.copy(mdir / b["file"], best_dir / f"{lid}.wav")
        bests.append(b)
        per_line.setdefault(lid, {})[mdir.name] = b
    meta = json.load(open(mdir / "meta.json")) if (mdir / "meta.json").exists() else {}
    summary.append({
        "model": mdir.name, "gpu": meta.get("gpu", ""), "load_s": meta.get("load_s"),
        "vram": meta.get("peak_vram_gb"),
        "rtf": round(sum(r["rtf"] for r in rows) / len(rows), 3),
        "sec_per_line": round(sum(r["synth_s"] for r in rows) / len(rows), 2),
        "cer_all": round(sum(r["cer"] for r in rows) / len(rows), 3),
        "cer_best": round(sum(b["cer"] for b in bests) / len(bests), 3),
        "perfect": sum(b["cer"] == 0 for b in bests), "n": len(bests),
    })

md = ["# 華語 TTS 比較", "",
      "CER：Breeze-ASR-26 反向辨識跟原句的字元錯誤率（越低越好；只代表念得準不準，好不好聽要人聽）。",
      "「挑過的 CER」＝每句從 N 版裡挑 CER 最低的一版（平手時挑長度最接近中位數的）。挑出來的音檔在 `<模型>/best/`。", "",
      "| 模型 | GPU | 載入秒數 | VRAM 峰值 GB | 平均 RTF | 每句秒數 | 全部 CER | 挑過的 CER | 完全正確句數 |",
      "|---|---|---|---|---|---|---|---|---|"]
for s in summary:
    md.append(f"| {s['model']} | {s['gpu']} | {s['load_s']} | {s['vram']} | {s['rtf']} | {s['sec_per_line']} "
              f"| {s['cer_all']} | {s['cer_best']} | {s['perfect']}/{s['n']} |")
md += ["", "## 每一句（挑過的版本）", ""]
for lid, text in lines.items():
    md.append(f"**{lid}** {text}")
    for m, b in per_line.get(lid, {}).items():
        md.append(f"- {m}（v{b['take']}，CER {b['cer']}）：{b['asr']}")
    md.append("")
(out / "report.md").write_text("\n".join(md), encoding="utf-8")
print("\n".join(md[:8 + len(summary)]))
