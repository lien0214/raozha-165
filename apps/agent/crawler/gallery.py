"""產生海報選圖用的本機圖庫頁：data/news/gallery.html（不進 git）。

只列 poster_ok 的圖（165／金管會官方宣導素材：可依宣導需要使用、不得改作，要標註出處）。
用瀏覽器打開 data/news/gallery.html，點圖看原始頁面。
"""

import html
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[3] / "data" / "news"


def main():
    arts = {a["id"]: a for a in map(json.loads, open(DATA / "articles.jsonl", encoding="utf-8"))}
    imgs = [i for i in map(json.loads, open(DATA / "images.jsonl", encoding="utf-8")) if i.get("poster_ok") and i.get("local_path")]
    cards = []
    for i in imgs:
        a = arts.get(i["article_id"], {})
        rel = Path(i["local_path"]).resolve().relative_to(DATA.resolve()) if Path(i["local_path"]).is_absolute() else Path(i["local_path"]).relative_to("data/news") if str(i["local_path"]).startswith("data/news") else Path(i["local_path"])
        cards.append(
            f'<figure><a href="{html.escape(i["page_url"])}" target="_blank"><img loading="lazy" src="{html.escape(str(rel))}"></a>'
            f'<figcaption><b>{html.escape(a.get("title", "")[:40])}</b><br>{html.escape(a.get("source", ""))}・{html.escape((a.get("published_at") or "")[:10])}'
            f'<br><small>{html.escape(i.get("license", "")[:80])}</small></figcaption></figure>'
        )
    page = (
        '<!doctype html><meta charset="utf-8"><title>海報選圖・饒炸165</title>'
        "<style>body{font-family:system-ui,'PingFang TC';margin:20px}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(220px,1fr));gap:14px}"
        "figure{margin:0;border:1px solid #ddd;border-radius:10px;overflow:hidden}img{width:100%;height:220px;object-fit:cover;display:block}"
        "figcaption{padding:8px;font-size:12px;line-height:1.5}small{color:#777}</style>"
        f"<h1>海報可用圖片（{len(cards)} 張）</h1><p>官方宣導素材：原圖使用、不得改作、標註「資料來源：內政部警政署刑事警察局 165」或金管會。含人物的照片使用前再確認。</p>"
        "<main>" + "".join(cards) + "</main>"
    )
    (DATA / "gallery.html").write_text(page, encoding="utf-8")
    print(f"wrote {DATA / 'gallery.html'} ({len(cards)} images)")


if __name__ == "__main__":
    main()
