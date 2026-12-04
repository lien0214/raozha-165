"""簡報用效能圖（1920×1080 PNG，不放標題）。每張圖上方寫「資料條件」、每個數字附「幾分之幾」。

數字來源：
- 09：eval/asr/2026-12-04-asr-to-llm（華語 60 句）
- 07、08、10：eval/rag/case_eval.json（300 段對話）
- 05：eval/rag/conv_eval.py（983 句查詢）
- 03、04：AI 電話 10＋10 題情境（2026-12-04 文字測試，人工判定）

字型：Noto Sans TC（從使用者電腦的可變字型轉出 Regular／Bold，放在 eval/charts/fonts/，不進 git）。

    uv run --no-project --with matplotlib --with numpy --with fonttools python eval/charts/make_charts.py
"""

from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager as fm

matplotlib.use("Agg")
HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "docs/assets/charts"
OUT.mkdir(parents=True, exist_ok=True)


def fonts() -> tuple[str, str]:
    d = HERE / "fonts"
    reg, bold = d / "NotoSansTC-Regular.ttf", d / "NotoSansTC-Bold.ttf"
    if not bold.exists():
        from fontTools.ttLib import TTFont
        from fontTools.varLib import instancer

        d.mkdir(exist_ok=True)
        src = Path.home() / "Library/Fonts/NotoSansTC-VariableFont_wght.ttf"
        for w, p in ((400, reg), (700, bold)):
            instancer.instantiateVariableFont(TTFont(src), {"wght": w}).save(p)
    for p in (reg, bold):
        fm.fontManager.addfont(str(p))
    return fm.FontProperties(fname=str(reg)).get_name(), fm.FontProperties(fname=str(bold)).get_name()


REG, BOLD = fonts()
plt.rcParams.update({
    "font.family": REG, "font.size": 26,
    "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
    "axes.edgecolor": "#c3c8d0", "xtick.color": "#3a4150", "ytick.color": "#141a26",
})
RED, SOFT, INK, GREY, LIGHT, MUTE = "#cc2b25", "#eba5a2", "#141a26", "#9aa0ab", "#d9dce2", "#5b6475"


def fig(cond: str, src: str, left: float = 0.27):
    """cond：資料條件（上方，看得清楚的大小）；src：出處（下方小字）。"""
    f, ax = plt.subplots(figsize=(19.2, 10.8), dpi=100)
    f.subplots_adjust(left=left, right=0.9, top=0.8, bottom=0.12)
    f.text(0.04, 0.92, cond, fontsize=26, color=INK, fontweight="bold", va="center")
    f.text(0.04, 0.035, src, fontsize=17, color=MUTE)
    return f, ax


def hbars(ax, rows, colors, xmax):
    """rows：[(標籤, 百分比, 分子, 分母)]"""
    y = list(range(len(rows)))[::-1]
    ax.barh(y, [r[1] for r in rows], color=colors, height=0.56)
    ax.set_yticks(y, [r[0] for r in rows], fontsize=30)
    ax.set_xlim(0, xmax)
    ax.set_xticks([])
    ax.tick_params(axis="y", length=0, pad=14)
    for yi, (_, v, a, b) in zip(y, rows):
        ax.text(v + xmax * 0.012, yi + 0.07, f"{v:.1f}%", va="center", fontsize=40, color=INK, fontweight="bold")
        ax.text(v + xmax * 0.012, yi - 0.24, f"{a} / {b}", va="center", fontsize=22, color=MUTE)


def grouped(ax, methods, a, b, colors_a, colors_b, labels, n):
    x = np.arange(len(methods))
    w = 0.36
    for off, vals, cols in ((-w / 2, a, colors_a), (w / 2, b, colors_b)):
        bars = ax.bar(x + off, vals, w, color=cols)
        for bar, v in zip(bars, vals):
            cx = bar.get_x() + bar.get_width() / 2
            ax.text(cx, v + 5.5, f"{v:.1f}%", ha="center", fontsize=30, color=INK, fontweight="bold")
            ax.text(cx, v + 1.6, f"{round(v * n / 100)}/{n}", ha="center", fontsize=19, color=MUTE)
    ax.set_xticks(x, methods, fontsize=30)
    ax.set_yticks([])
    ax.set_ylim(0, 112)
    ax.tick_params(axis="x", length=0, pad=12)
    hs = [plt.Rectangle((0, 0), 1, 1, color=c) for c in (colors_a[-1], colors_b[-1])]
    ax.legend(hs, labels, loc="upper left", ncol=2, frameon=False, fontsize=24, bbox_to_anchor=(0, 1.08))


# 09 語音辨識後 LLM 還抓得到話術嗎
f, ax = fig("條件：華語客戶句 60 句（詐騙 40、正常 20）・聲音為 TTS 合成・百分比＝40 句詐騙句中抓到正確話術",
            "Breeze-ASR-26 → Claude Haiku 5.5；正常句誤標三種條件都是 2/20（來自 LLM，不是辨識）。eval/asr/2026-12-04-asr-to-llm")
hbars(ax, [("原文直接給 LLM", 100.0, 40, 40), ("語音辨識後（標準聲音）", 97.5, 39, 40), ("語音辨識後（長輩聲音）", 95.0, 38, 40)],
      [LIGHT, RED, RED], 125)
f.savefig(OUT / "09-asr-to-llm.png"); plt.close(f)

# 08 話術特徵抓得準，案例卡才會出現
f, ax = fig("條件：216 段詐騙對話・混合檢索・案例卡要偵測到 ≥ 2 個對話特徵才顯示",
            "「話術特徵正確」用資料標註代替，是理想情況、不是 Haiku 實測。語料 467 篇。eval/rag/case_eval.md")
hbars(ax, [("只用關鍵字規則", 35.6, 77, 216), ("話術特徵正確（理想）", 72.2, 156, 216)], [GREY, RED], 100)
f.savefig(OUT / "08-features-matter.png"); plt.close(f)

# 07 相似案例 RAG
f, ax = fig("條件：216 段詐騙對話・案例庫 467 篇・同一案例不算・話術特徵用資料標註（理想）",
            "類型對照與每一步設定見 eval/rag/case_eval.md。三種方法差距在誤差內（約 ±6 個百分點）", left=0.06)
ax.spines["bottom"].set_visible(True)
grouped(ax, ["BM25（關鍵字）", "向量（語意）", "混合（採用）"], [62.5, 65.7, 65.3], [74.5, 71.8, 73.1],
        [GREY, GREY, RED], [LIGHT, LIGHT, SOFT], ["第一名手法類型正確", "前三名有正確類型"], 216)
f.savefig(OUT / "07-case-rag.png"); plt.close(f)

# 10 正常對話誤跳案例卡（大數字）
f = plt.figure(figsize=(19.2, 10.8), dpi=100)
f.text(0.04, 0.92, "條件：84 段正常交易對話（隨機抽樣）・案例卡要偵測到 ≥ 2 個對話特徵才顯示", fontsize=26, color=INK, fontweight="bold", va="center")
f.text(0.5, 0.56, "2.4%", ha="center", va="center", fontsize=230, color=RED, fontweight="bold")
f.text(0.5, 0.30, "正常客戶被誤跳出案例卡", ha="center", fontsize=50, color=INK, fontweight="bold")
f.text(0.5, 0.21, "84 段中 2 段", ha="center", fontsize=36, color=MUTE)
f.text(0.04, 0.035, "樣本小，不能當成誤報率。eval/rag/case_eval.md", fontsize=17, color=MUTE)
f.savefig(OUT / "10-false-card.png"); plt.close(f)

# 05 對話 RAG（類似對話）
f, ax = fig("條件：983 句測試查詢中的 400 句詐騙句・資料庫 1,280 筆（不含同一案例）",
            "差距接近誤差（約 ±2.5 個百分點）；權重依測試集挑選，數字偏樂觀。eval/rag/conv_eval.py", left=0.06)
ax.spines["bottom"].set_visible(True)
grouped(ax, ["BM25（關鍵字）", "向量（語意）", "混合（採用）"], [94.0, 93.5, 95.5], [44.5, 45.0, 48.8],
        [LIGHT, LIGHT, SOFT], [GREY, GREY, RED], ["判對詐騙／正常", "話術特徵有重疊"], 400)
f.savefig(OUT / "05-rag.png"); plt.close(f)

# 03 聽懂話術：規則 vs LLM（AI 電話 10 題）
f, ax = fig("條件：AI 電話 10 題新情境（含辨識錯字、台語用字）・同一套流程只換理解方式",
            "每題 1 通、人工判定整通是否走對；不能當成準確率（2026-12-04）")
hbars(ax, [("關鍵字規則", 30.0, 3, 10), ("Haiku 4.5", 40.0, 4, 10), ("Haiku 5.5", 50.0, 5, 10)], [GREY, GREY, RED], 115)
f.savefig(OUT / "03-understanding.png"); plt.close(f)

# 04 修正 agent 流程前後（AI 電話，備用）
f, ax = fig("條件：AI 電話・Haiku 5.5・舊 10 題是修正依據，新 10 題第一次跑（之後才補兩個漏洞）",
            "每題 1 通、人工判定；不能當成準確率（2026-12-04）")
hbars(ax, [("修正前（舊 10 題）", 50.0, 5, 10), ("修正後（舊 10 題）", 100.0, 10, 10), ("修正後（新 10 題）", 70.0, 7, 10)],
      [GREY, INK, RED], 125)
f.savefig(OUT / "04-agent-fix.png"); plt.close(f)

print("saved", sorted(p.name for p in OUT.glob("*.png")))
