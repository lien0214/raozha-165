"""從 TaigiSpeech 測試集（CC-BY-4.0）挑 80 句給組員標情緒。

先用 emotion2vec+ large 對 960 句全部預測一次，依「預測的情緒」分層抽樣，讓各種情緒都有；
同時分散說話者與意圖（測試集只有 6 位說話者，每位最多 14 句）。預測結果只放在 manifest（不給標註的人看，避免影響判斷）。
輸出：run/hokkien-speech/（80 個 wav ＋ manifest.json）
第二批：`python select.py 2` → run/hokkien-speech-2/，排除第一批已挑的句子，編號 H081–H160。
"""

from __future__ import annotations

import json
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path

import sys

from funasr import AutoModel

ROOT = Path.home() / "remote/rao-zha-165/data/taigispeech"
BATCH = int(sys.argv[1]) if len(sys.argv) > 1 else 1
OUT = Path(__file__).parent / ("run/hokkien-speech" if BATCH == 1 else f"run/hokkien-speech-{BATCH}")
PREV = Path(__file__).parent / "run/hokkien-speech.manifest.json"  # 第一批的對照表（第二批要排除）
shutil.rmtree(OUT, ignore_errors=True)
OUT.mkdir(parents=True)
N, PER_SPK = 80, 14  # 測試集只有 6 位說話者

meta = [json.loads(x) for x in (ROOT / "data/test/metadata.jsonl").read_text().splitlines()]
if BATCH > 1:
    used = {x["source_file"] for x in json.loads(PREV.read_text())}
    meta = [r for r in meta if Path(r["file_name"]).name not in used]
    print("excluded", len(used), "left", len(meta))
ages = {}
for p in (ROOT / "metadata").glob("*_profile.json"):
    j = json.loads(p.read_text())
    ages[j["userId"]] = j["profile"].get("age", "")

m = AutoModel(model="emotion2vec/emotion2vec_plus_large", hub="hf", device="cuda:0", disable_update=True)
for r in meta:
    out = m.generate(str(ROOT / "data/test" / r["file_name"]), granularity="utterance", extract_embedding=False)[0]
    k = max(range(len(out["scores"])), key=lambda i: out["scores"][i])
    r["pred"], r["score"] = out["labels"][k].split("/")[-1], round(float(out["scores"][k]), 3)
print("pred dist:", Counter(r["pred"] for r in meta))

random.seed(42 + BATCH)
by_pred = defaultdict(list)
for r in [x for x in meta if x["pred"] != "<unk>"]:
    by_pred[r["pred"]].append(r)
for v in by_pred.values():
    random.shuffle(v)
# 每種預測情緒先拿一樣多（少的全拿），剩下的名額依比例補
quota = {k: min(len(v), 12) for k, v in by_pred.items()}
picked, spk = [], Counter()
for k in sorted(by_pred, key=lambda k: len(by_pred[k])):
    for r in by_pred[k]:
        if sum(1 for x in picked if x["pred"] == k) >= quota[k] or len(picked) >= N:
            break
        if spk[r["speaker_id"]] < PER_SPK:
            picked.append(r)
            spk[r["speaker_id"]] += 1
rest = [r for r in meta if r not in picked and r["pred"] != "<unk>"]
random.shuffle(rest)
for r in rest:
    if len(picked) >= N:
        break
    if spk[r["speaker_id"]] < PER_SPK:
        picked.append(r)
        spk[r["speaker_id"]] += 1
random.shuffle(picked)  # 標註順序打亂，不依情緒排

manifest = []
for i, r in enumerate(picked, 1):
    sid = f"H{i + (BATCH - 1) * N:03d}"
    src = ROOT / "data/test" / r["file_name"]
    shutil.copy(src, OUT / f"{sid}.wav")
    manifest.append({"id": sid, "file": f"{sid}.wav", "source_file": Path(r["file_name"]).name,
                     "speaker": r["speaker_id"], "age": ages.get(r["speaker_id"], ""), "intent": r["intent"],
                     "pred_e2v_large": r["pred"], "pred_score": r["score"]})
(OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
print("picked", len(manifest), "speakers", len(spk), "pred", Counter(x["pred_e2v_large"] for x in manifest),
      "intent", Counter(x["intent"] for x in manifest))
