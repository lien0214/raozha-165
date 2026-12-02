"""組員的情緒標註 vs emotion2vec+ large 的預測（TaigiSpeech 台語長輩錄音，第一批 80 句）。

資料不進 git：data/hokkien-speech.manifest.json（模型預測）、data/hokkien-speech 情緒標註 - <標註者>.csv。
用法：python eval/emotion/2026-12-03-annie/compare.py "data/hokkien-speech 情緒標註 - Annie.csv"
"""

import collections
import csv
import json
import sys

ZH = {"害怕": "fearful", "吃驚": "surprised", "生氣": "angry", "中立": "neutral", "難過": "sad", "開心": "happy", "厭惡": "disgusted"}
NEG = {"fearful", "sad", "angry", "disgusted"}
AUD = {"fearful": "fear", "sad": "sad", "angry": "irritated", "disgusted": "irritated"}  # session.AUDIO_AFFECT 的對應

rows = list(csv.reader(open(sys.argv[1], encoding="utf-8")))[2:]
man = {x["id"]: x for x in json.load(open("data/hokkien-speech.manifest.json"))}
ok = [(ZH[r[2]], man[r[0]]["pred_e2v_large"], man[r[0]]["pred_score"], r) for r in rows if r[0] in man and r[2] in ZH]
n = len(ok)
print(f"標註 {len(rows)} 句，可比對 {n} 句（排除「聽不清楚」「其他」）")
print(f"7 類一致：{sum(a == b for a, b, _, _ in ok)}/{n}")
sk = [(AUD.get(a, "none"), AUD.get(b, "none"), s) for a, b, s, _ in ok]
print(f"系統 4 類（害怕／難過／不耐煩／沒有）一致：{sum(a == b for a, b, _ in sk)}/{n}")
fire = [(a, b) for a, b, s in sk if s >= 0.7 and b != "none"]
print(f"系統會跳語氣提示：{len(fire)} 句，其中標註者也這樣聽：{sum(a == b for a, b in fire)}")
tp = sum(1 for a, b, _, _ in ok if a in NEG and b in NEG)
fp = sum(1 for a, b, _, _ in ok if a not in NEG and b in NEG)
fn = sum(1 for a, b, _, _ in ok if a in NEG and b not in NEG)
tn = n - tp - fp - fn
print(f"負面 vs 不負面：TP {tp} FP {fp} FN {fn} TN {tn}；準確率 {(tp + tn) / n:.0%}，負面召回 {tp / max(1, tp + fn):.0%}，負面精確 {tp / max(1, tp + fp):.0%}")
print("混淆（標註 → 模型）：", collections.Counter((a, b) for a, b, _, _ in ok).most_common(10))
