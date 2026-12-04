"""簡報用效能圖：標準 matplotlib 長條圖（座標軸、刻度、格線），不放標題，顏色用產品紅＋灰。

數字來源：
- 09：eval/asr/2026-12-04-asr-to-llm（華語 60 句）
- 07、08、10：eval/rag/case_eval.json（300 段對話）
- 05：eval/rag/conv_eval.py（983 句查詢）
- 03、04：AI 電話 10＋10 題情境（2026-12-04 文字測試，人工判定）

字型：Noto Sans TC（從本機可變字型轉出 Regular／Bold 到 eval/charts/fonts/，不進 git）。

    uv run --no-project --with matplotlib --with numpy --with fonttools python eval/charts/make_charts.py
"""

from pathlib import Path

import matplotlib
import matplotlib.pyplot as plt
import numpy as np
from matplotlib import font_manager as fm
from matplotlib.ticker import PercentFormatter

matplotlib.use("Agg")
HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "docs/assets/charts"
OUT.mkdir(parents=True, exist_ok=True)


def load_fonts() -> str:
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
    return fm.FontProperties(fname=str(reg)).get_name()


plt.rcParams.update({
    "font.family": load_fonts(), "font.size": 30,
    "axes.labelsize": 32, "xtick.labelsize": 30, "ytick.labelsize": 26, "legend.fontsize": 26,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": "#e3e6eb", "grid.linewidth": 1, "axes.axisbelow": True,
    "axes.edgecolor": "#8a909b", "axes.linewidth": 1.2,
})
RED, SOFT, GREY, LIGHT, INK, MUTE = "#cc2b25", "#eba5a2", "#8a909b", "#cfd3da", "#141a26", "#5b6475"


def lines(note: str, width: int = 38) -> list[str]:
    """照「，；。」斷句再組成每行 ≤ width 字（中文不能照空格斷）。"""
    import re

    out, cur = [], ""
    for part in re.findall(r"[^，；。]+[，；。]?", note):
        if cur and len(cur) + len(part) > width:
            out.append(cur)
            cur = ""
        cur += part
    return out + ([cur] if cur else [])


def new(note: str, sub: str = ""):
    """投影片左側 2/3（16:9 的 2/3 寬 → 約 1280×1080）。註解自動換行。"""
    f, ax = plt.subplots(figsize=(10.667, 9), dpi=120)
    f.subplots_adjust(left=0.17, right=0.97, top=0.82, bottom=0.37)
    f.text(0.04, 0.95, sub, fontsize=32, color=INK, fontweight="bold", va="center")
    f.text(0.04, 0.025, "\n".join(lines(note)), fontsize=19, color=MUTE, va="bottom")
    return f, ax


def bars(ax, labels, vals, ns, colors, ylabel, ymax=128):
    """單一數列：x 軸標籤附上 n，柱子上標數值。"""
    x = np.arange(len(labels))
    b = ax.bar(x, vals, width=0.55, color=colors)
    ax.bar_label(b, labels=[f"{v:.1f}%\n{n}" for v, n in zip(vals, ns)], padding=8, fontsize=30, color=INK)
    ax.set_xticks(x, labels)
    ax.set_ylim(0, ymax)
    ax.yaxis.set_major_formatter(PercentFormatter(decimals=0))
    ax.set_yticks(range(0, 101, 20))
    ax.set_ylabel(ylabel)


def grouped(ax, labels, series, n, ylabel):
    """series：[(名稱, 數值, 顏色列表)]，每組柱子用同一個 n。"""
    x = np.arange(len(labels))
    w = 0.36
    for k, (name, vals, cols) in enumerate(series):
        b = ax.bar(x + (k - 0.5) * w, vals, w, color=cols, label=name)
        ax.bar_label(b, labels=[f"{v:.1f}%\n{round(v * n / 100)}/{n}" for v in vals], padding=5, fontsize=15, color=INK)
    ax.set_xticks(x, labels)
    ax.set_ylim(0, 115)
    ax.yaxis.set_major_formatter(PercentFormatter(decimals=0))
    ax.set_yticks(range(0, 101, 20))
    ax.set_ylabel(ylabel)
    leg = ax.legend(loc="upper left", ncol=1, frameon=False)
    for h, (_, _, cols) in zip(leg.legend_handles, series):
        h.set_color(cols[-1])


# 09 語音辨識後 LLM 還抓得到話術嗎
f, ax = new(sub="語音辨識後，LLM 仍抓到 95% 以上的詐騙話術", note="華語客戶句 60 句（詐騙 40、正常 20），聲音為 TTS 合成；Breeze-ASR-26 → Claude Haiku 5.5。正常句誤標三種條件都是 2/20。")
bars(ax, ["原文\n直接給 LLM", "語音辨識後\n標準聲音", "語音辨識後\n長輩聲音"], [100.0, 97.5, 95.0],
     ["40/40", "39/40", "38/40"], [LIGHT, RED, RED], "詐騙句抓到正確話術")
f.savefig(OUT / "09-asr-to-llm.png"); plt.close(f)

# 08 話術特徵抓得準，案例卡才會出現
f, ax = new(sub="話術特徵抓得準，案例卡顯示率可以翻倍", note="216 段詐騙對話，混合檢索；案例卡要偵測到 ≥ 2 個對話特徵才顯示。「特徵正確」用資料標註代替（理想情況，非 Haiku 實測）。")
bars(ax, ["只用\n關鍵字規則", "話術特徵正確\n（理想）"], [35.6, 72.2], ["77/216", "156/216"], [GREY, RED], "案例卡顯示率")
f.savefig(OUT / "08-features-matter.png"); plt.close(f)

# 07 相似案例 RAG（兩個指標各一張）
M3 = ["BM25\n關鍵字", "向量\n語意", "混合\n採用"]
NOTE07 = "216 段詐騙對話，案例庫 467 篇，同一案例不算；話術特徵用資料標註。三種方法差距在誤差內（約 ±6 個百分點）。"
f, ax = new(sub="相似案例比對：第一名就是正確手法", note=NOTE07)
bars(ax, M3, [62.5, 65.7, 65.3], ["135/216", "142/216", "141/216"], [GREY, GREY, RED], "第一名手法類型正確")
f.savefig(OUT / "07a-case-rag-top1.png"); plt.close(f)
f, ax = new(sub="相似案例比對：前三名內有正確手法", note=NOTE07)
bars(ax, M3, [74.5, 71.8, 73.1], ["161/216", "155/216", "158/216"], [GREY, GREY, RED], "前三名有正確類型")
f.savefig(OUT / "07b-case-rag-top3.png"); plt.close(f)

# 10 正常對話誤跳案例卡（跟詐騙對話的顯示率並排，才看得出差別）
f, ax = new(sub="詐騙對話跳出案例卡，正常對話幾乎不會", note="同一份評測：詐騙 216 段、正常 84 段，話術特徵用資料標註；正常對話只有 2 段，不能當成誤報率。")
bars(ax, ["詐騙對話", "正常對話"], [72.2, 2.4], ["156/216", "2/84"], [RED, GREY], "跳出案例卡的比例")
f.savefig(OUT / "10-false-card.png"); plt.close(f)

# 05 對話 RAG（類似對話，兩個指標各一張）
NOTE05 = "983 句測試查詢中的 400 句詐騙句，資料庫 1,280 筆（不含同一案例）。差距接近誤差（約 ±2.5 個百分點）；權重依測試集挑選，偏樂觀。"
f, ax = new(sub="類似對話檢索：判對詐騙或正常", note=NOTE05)
bars(ax, M3, [94.0, 93.5, 95.5], ["376/400", "374/400", "382/400"], [GREY, GREY, RED], "判對詐騙／正常")
f.savefig(OUT / "05a-conv-rag-judge.png"); plt.close(f)
f, ax = new(sub="類似對話檢索：找到話術相同的對話", note=NOTE05)
bars(ax, M3, [44.5, 45.0, 48.8], ["178/400", "180/400", "195/400"], [GREY, GREY, RED], "話術特徵有重疊")
f.savefig(OUT / "05b-conv-rag-features.png"); plt.close(f)

# 03 聽懂話術：規則 vs LLM（AI 電話 10 題）
f, ax = new(sub="換成 LLM 理解，AI 電話走對的題數變多", note="AI 電話 10 題新情境（含辨識錯字、台語用字），同一套流程只換理解方式；每題 1 通、人工判定，不能當成準確率。")
bars(ax, ["關鍵字規則", "Haiku 4.5", "Haiku 5.5"], [30.0, 40.0, 50.0], ["3/10", "4/10", "5/10"], [GREY, GREY, RED], "整通走對的題數比例")
f.savefig(OUT / "03-understanding.png"); plt.close(f)

# 04 修正 agent 流程前後（AI 電話，備用）
f, ax = new(sub="修正 agent 流程後，新情境 7 / 10 走對", note="AI 電話、Haiku 5.5；舊 10 題是修正依據，新 10 題第一次跑（之後才補兩個漏洞）。每題 1 通、人工判定。")
bars(ax, ["修正前\n舊 10 題", "修正後\n舊 10 題", "修正後\n新 10 題"], [50.0, 100.0, 70.0],
     ["5/10", "10/10", "7/10"], [GREY, INK, RED], "整通走對的題數比例")
f.savefig(OUT / "04-agent-fix.png"); plt.close(f)

print("saved", sorted(p.name for p in OUT.glob("*.png")))
