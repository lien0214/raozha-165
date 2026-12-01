"""把快照裡的真實新聞內容換成示意文字（新聞有著作權，不放進 repo）。

產品畫面上的「相似案例」來自 data/news（不 commit）；mockup 只需要版面，所以標題、摘要、出處、連結都換掉。
用法：python3 design/tools/sanitize.py design/current/snapshots.json   （capture 之後跑一次）
"""

from __future__ import annotations

import json
import re
import sys

SAMPLE_TITLES = [
    "（示意）長輩解定存要匯給網友，行員關懷後取消",
    "（示意）自稱檢察官要求轉帳到監管帳戶，家人到場確認",
    "（示意）假投資群組催促加碼，郵局查金流後勸阻",
    "（示意）假冒親友借錢週轉，客戶打原本號碼後發現",
]
SAMPLE_BODY = "（示意文字）一位長輩到銀行要把定存解約後匯出，行員依關懷提問發現收款人是網路上認識、沒見過面的人，陪同撥打 165 確認後，客戶決定取消匯款。"
SAMPLE_SRC = "案例摘要・來源：（示意）"


def clean(h: str, titles: dict[str, str]) -> str:
    for real, fake in titles.items():
        h = h.replace(real, fake)
    # 摘要內文（客戶畫面 .story、行員預覽 .news）
    h = re.sub(r'(<article class="(?:story|news)">.*?<h[14]>.*?</h[14]>)<p>.*?</p>', rf"\1<p>{SAMPLE_BODY}</p>", h, flags=re.S)
    h = re.sub(r'<div class="(src|src-note)">.*?</div>', rf'<div class="\1">{SAMPLE_SRC}</div>', h, flags=re.S)
    h = re.sub(r'href="https?://[^"]+"', 'href="#"', h)
    return h


def main(path: str) -> None:
    d = json.load(open(path, encoding="utf-8"))
    found: list[str] = []
    for s in d["steps"]:
        for w in ("teller", "customer"):
            for t in re.findall(r'class="citem[^"]*">.*?<b>(.*?)</b>', s[w], flags=re.S) + re.findall(
                r'<article class="(?:story|news)">.*?<h[14]>(.*?)</h[14]>', s[w], flags=re.S
            ):
                if t not in found and not t.startswith("（示意）"):
                    found.append(t)
    titles = {t: SAMPLE_TITLES[i % len(SAMPLE_TITLES)] for i, t in enumerate(found)}
    for s in d["steps"]:
        s["teller"], s["customer"] = clean(s["teller"], titles), clean(s["customer"], titles)
    left = [w for s in d["steps"] for w in ("teller", "customer") if re.search("中央社|公視|CNA|cna.com", s[w])]
    json.dump(d, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"replaced {len(titles)} titles; leftovers: {left}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "design/current/snapshots.json")
