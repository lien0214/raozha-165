"""簡報用效能圖（1920×1080 PNG，大字）。數字都來自 2026-12-04 的實測與 eval/，見每張圖的註解。

uv run --no-project --with matplotlib python eval/charts/make_charts.py
"""

from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm

matplotlib.use("Agg")
FONT = "/System/Library/Fonts/STHeiti Medium.ttc"
fm.fontManager.addfont(FONT)
plt.rcParams.update({
    "font.family": fm.FontProperties(fname=FONT).get_name(),
    "font.size": 26, "axes.titlesize": 34, "axes.labelsize": 26,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.edgecolor": "#9aa0ab", "xtick.color": "#3a4150", "ytick.color": "#3a4150",
})
RED, INK, GREY, LIGHT = "#cc2b25", "#141a26", "#9aa0ab", "#d9dce2"
OUT = Path(__file__).resolve().parents[2] / "docs/assets/charts"
OUT.mkdir(parents=True, exist_ok=True)


def fig(title, note):
    f, ax = plt.subplots(figsize=(19.2, 10.8), dpi=100)
    f.subplots_adjust(left=0.25, right=0.93, top=0.92, bottom=0.14)
    # 不放標題（簡報上自己下標）
    f.text(0.04, 0.035, note, fontsize=18, color="#5b6475")
    return f, ax


def hbars(ax, labels, values, colors, fmt, xmax):
    y = range(len(labels))[::-1]
    ax.barh(list(y), values, color=colors, height=0.55)
    ax.set_yticks(list(y), labels, fontsize=30)
    ax.set_xlim(0, xmax)
    ax.tick_params(axis="y", length=0)
    ax.set_xticks([])
    for yi, v in zip(y, values):
        ax.text(v + xmax * 0.015, yi, fmt(v), va="center", fontsize=34, color=INK, fontweight="bold")


# 1. 語音辨識延遲：同一句 6 秒錄音，在 AWS 上各量 3 次（infra/aws：CPU c7i.4xlarge vs SageMaker g5.xlarge）
f, ax = fig("語音辨識改用 GPU：一句話從 3.5 秒降到 0.6 秒", "Breeze-ASR-26，同一句 6.1 秒長輩語音，AWS 上各量 3 次取平均（2026-12-04）")
cpu, gpu = (3.338 + 3.884 + 3.309) / 3, (0.696 + 0.506 + 0.504) / 3
hbars(ax, ["CPU\n(c7i.4xlarge)", "GPU\n(SageMaker g5)"], [cpu, gpu], [GREY, RED], lambda v: f"{v:.1f} 秒", 4.4)
f.savefig(OUT / "01-asr-latency.png"); plt.close(f)

# 2. Haiku 5.5 一句的理解時間：關掉 thinking 前後（AWS Bedrock，AI 電話 10 題情境的所有呼叫）
f, ax = fig("LLM 理解一句話：中位數約 1 秒", "Claude Haiku 5.5（AWS Bedrock）。關閉 thinking 前 68 次、後 43–57 次呼叫的中位數（2026-12-04）")
hbars(ax, ["預設\n(thinking 開)", "關閉 thinking"], [2.81, 1.03], [GREY, RED], lambda v: f"{v:.1f} 秒", 3.5)
f.savefig(OUT / "02-llm-latency.png"); plt.close(f)

# 3. 話術理解：10 題新情境（含辨識錯字、台語用字），整通電話走對的題數（agenttest，修正選句前）
f, ax = fig("聽懂話術：Haiku 5.5 把通過題數從 3 題提高到 5 題", "10 題新情境（含辨識錯字、台語用字），同一套流程只換理解方式；每題一通、人工判定（2026-12-04）")
hbars(ax, ["關鍵字規則", "Haiku 4.5", "Haiku 5.5"], [3, 4, 5], [GREY, GREY, RED], lambda v: f"{v:.0f} / 10", 11.5)
f.savefig(OUT / "03-understanding.png"); plt.close(f)

# 4. 選句流程修正前後（Haiku 5.5）：舊 10 題、新 10 題（新題第一次跑，未針對它調整）
f, ax = fig("修正 agent 流程後：沒看過的新情境 7 / 10 通過", "Haiku 5.5。舊題是修正依據；新題第一次跑、之後才補兩個漏洞。每題一通、人工判定（2026-12-04）")
hbars(ax, ["修正前（舊 10 題）", "修正後（舊 10 題）", "修正後（新 10 題）"], [5, 10, 7], [GREY, INK, RED], lambda v: f"{v:.0f} / 10", 11.5)
f.savefig(OUT / "04-agent-fix.png"); plt.close(f)

# 5. 對話 RAG：983 句測試查詢（eval/rag/conv_eval.py），詐騙句的兩項指標
f, ax = fig("對話 RAG：混合檢索比單一方法多 2–4 個百分點", "983 句測試查詢、資料庫不含同一案例（eval/rag/conv_eval.py）。差距接近誤差（約 ±2.5 點），權重依測試集挑選，數字偏樂觀")
methods = ["BM25", "向量", "混合（採用）"]
judge, feat = [94.0, 93.5, 95.5], [44.5, 45.0, 48.8]
import numpy as np  # noqa: E402

x = np.arange(len(methods))
w = 0.36
ax.spines["left"].set_visible(False)
b1 = ax.bar(x - w / 2, judge, w, color=[LIGHT, LIGHT, "#e8a09d"], label="判對詐騙／正常")
b2 = ax.bar(x + w / 2, feat, w, color=[GREY, GREY, RED], label="話術特徵重疊（第一名）")
for bars in (b1, b2):
    for b in bars:
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.5, f"{b.get_height():.1f}%", ha="center", fontsize=28, color=INK, fontweight="bold")
ax.set_xticks(x, methods, fontsize=30)
ax.set_yticks([]); ax.set_ylim(0, 112); ax.tick_params(axis="x", length=0)
ax.legend(loc="upper center", ncol=2, frameon=False, fontsize=24, bbox_to_anchor=(0.5, 1.08))
f.subplots_adjust(left=0.06)
f.savefig(OUT / "05-rag.png"); plt.close(f)

# 6. 各段延遲（AWS）：說完到出現建議問句
f, ax = fig("客戶說完到行員看到新建議：約 3 秒", "停頓判斷為設定值；辨識、LLM 為 AWS 實測中位數；網路為估計（台灣→美西）（2026-12-04）")
parts = [("判斷說完", 0.7, LIGHT), ("語音辨識（GPU）", 0.57, RED), ("網路", 0.2, LIGHT), ("LLM 理解", 1.0, INK), ("改寫下一句", 0.7, GREY)]
left = 0
for k, (name, v, c) in enumerate(parts):
    ax.barh(0, v, left=left, color=c, height=0.5, edgecolor="white", linewidth=3)
    up = k % 2 == 0  # 標籤上下錯開，窄的區段才不會擠在一起
    ax.text(left + v / 2, 0.36 if up else -0.36, name, ha="center", va="bottom" if up else "top", fontsize=26, color=INK)
    ax.text(left + v / 2, 0, f"{v:.1f}", ha="center", va="center", fontsize=28, color="white" if c in (RED, INK, GREY) else INK, fontweight="bold")
    left += v
ax.text(left + 0.06, 0, f"≈ {left:.1f} 秒", va="center", fontsize=36, color=RED, fontweight="bold")
ax.set_xlim(0, left + 0.8); ax.set_ylim(-0.9, 0.9); ax.set_yticks([]); ax.set_xticks([])
ax.spines["bottom"].set_visible(False)
f.subplots_adjust(left=0.05)
f.savefig(OUT / "06-pipeline.png"); plt.close(f)
# 7. 相似案例 RAG：300 段對話（eval/rag/case_eval.md）
f, ax = fig("", "216 段詐騙對話＋84 段正常對話；語料 467 篇；同一案例不算。話術特徵用標註（上限）（eval/rag/case_eval.md）")
methods = ["BM25", "向量", "混合（採用）"]
t1, t3 = [62.5, 65.7, 65.3], [74.5, 71.8, 73.1]
x = np.arange(3)
ax.spines["left"].set_visible(False)
b1 = ax.bar(x - w / 2, t1, w, color=[GREY, GREY, RED], label="第一名類型對")
b2 = ax.bar(x + w / 2, t3, w, color=[LIGHT, LIGHT, "#e8a09d"], label="前三名有對")
for bars in (b1, b2):
    for b in bars:
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 1.5, f"{b.get_height():.1f}%", ha="center", fontsize=28, color=INK, fontweight="bold")
ax.set_xticks(x, methods, fontsize=30)
ax.set_yticks([]); ax.set_ylim(0, 100); ax.tick_params(axis="x", length=0)
ax.legend(loc="upper center", ncol=2, frameon=False, fontsize=26, bbox_to_anchor=(0.5, 1.06))
f.subplots_adjust(left=0.06)
f.savefig(OUT / "07-case-rag.png"); plt.close(f)

# 8. 話術特徵抓得準不準的影響（同一份 300 段，混合檢索）
f, ax = fig("", "混合檢索，216 段詐騙對話：案例卡要偵測到 ≥ 2 個對話特徵才顯示（eval/rag/case_eval.md）")
hbars(ax, ["只用關鍵字規則", "話術特徵正確\n（LLM 理想情況）"], [35.6, 72.2], [GREY, RED], lambda v: f"{v:.1f}%", 100)
f.savefig(OUT / "08-features-matter.png"); plt.close(f)
# 9. 語音辨識後 LLM 還抓得到話術嗎（eval/asr/2026-12-04-asr-to-llm）
f, ax = fig("", "華語 60 句（詐騙 40、正常 20），TTS 合成聲音（上限）；Breeze-ASR-26 → Claude Haiku 5.5（eval/asr/2026-12-04-asr-to-llm）")
hbars(ax, ["原文直接給 LLM", "語音辨識後\n（標準聲音）", "語音辨識後\n（長輩聲音）"], [100, 97.5, 95.0], [LIGHT, RED, RED], lambda v: f"{v:.1f}%", 118)
f.savefig(OUT / "09-asr-to-llm.png"); plt.close(f)

# 10. 大數字：正常對話誤跳案例卡
f = plt.figure(figsize=(19.2, 10.8), dpi=100)
f.text(0.5, 0.58, "2.4%", ha="center", va="center", fontsize=220, color=RED, fontweight="bold")
f.text(0.5, 0.30, "正常客戶被誤跳出案例卡的比例", ha="center", fontsize=48, color=INK)
f.text(0.5, 0.20, "84 段正常對話中 2 段", ha="center", fontsize=34, color="#5b6475")
f.text(0.04, 0.035, "相似案例 RAG 評測，案例卡需偵測到 ≥ 2 個對話特徵才顯示；樣本小，不能當成誤報率（eval/rag/case_eval.md）", fontsize=18, color="#5b6475")
f.savefig(OUT / "10-false-card.png"); plt.close(f)
print("saved", sorted(p.name for p in OUT.glob("*.png")))
