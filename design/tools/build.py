"""把 snapshots.json（真的產品畫面）＋一個風格，產生可逐步播放的 mockup（index.html）。

每個風格只有一個檔案：<類別>/<風格>/index.html。可以手改的部分在檔案最上面三個區塊：
  <script type="application/json" id="meta">  {"name", "category", "summary", "fonts": [Google Fonts URL],
                                               "palette": {...}, "type": "...", "refs": [...], "ux": [...]}
  <script type="text/css" id="theme">          疊在產品 CSS 之上（class 名稱跟 apps/web 一樣 → 選中的風格可以直接搬回產品）
                                               body 有 class="teller" 或 "customer"，兩邊同名的 class 用它區分
  <script type="text/plain" id="patch">        （選用）在畫面裡改 DOM，示範版面／文字的改動；選中後要在 apps/web 實作
改完後跑 build.py 重新產生（設計說明、標題跟著 meta 更新；畫面換成最新的 snapshots.json）。
design/current/index.html 沒有 theme＝目前產品的樣子。

用法：python3 design/tools/build.py design/current design/civic/plain-gov ...
      python3 design/tools/build.py --all      # design/ 底下所有含 id="meta" 的 index.html
      python3 design/tools/build.py --new design/<類別>/<風格>   # 開一個空白風格
"""

from __future__ import annotations

import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # design/
SNAP = ROOT / "current" / "snapshots.json"

PLAYER = """<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<!-- 可手改的區塊：meta／theme／patch（改完跑 python3 design/tools/build.py 重新產生） -->
<script type="application/json" id="meta">
{meta}
</script>
<script type="text/css" id="theme">
{theme}
</script>
<script type="text/plain" id="patch">
{patch}
</script>
<style>
*{{box-sizing:border-box}}
body{{margin:0;font:14px/1.5 -apple-system,"PingFang TC","Noto Sans TC",sans-serif;background:#e9ebef;color:#1b2230}}
.bar{{display:flex;gap:12px;align-items:center;flex-wrap:wrap;padding:10px 16px;background:#fff;border-bottom:1px solid #d5d9e0;position:sticky;top:0;z-index:2}}
.bar h1{{font-size:15px;margin:0;font-weight:700}}
.bar .meta{{color:#5b6475;font-size:13px}}
.seg{{display:inline-flex;border:1px solid #c9ced8;border-radius:8px;overflow:hidden}}
.seg button{{border:0;background:#fff;padding:6px 12px;font:inherit;cursor:pointer}}
.seg button.on{{background:#1b2230;color:#fff}}
.nav button{{border:1px solid #c9ced8;background:#fff;border-radius:8px;padding:6px 10px;font:inherit;cursor:pointer}}
.wrap{{display:grid;grid-template-columns:240px minmax(0,1fr);gap:0;min-height:calc(100vh - 52px)}}
.steps{{background:#fff;border-right:1px solid #d5d9e0;padding:8px;overflow:auto}}
.steps button{{display:block;width:100%;text-align:left;border:0;background:none;padding:8px 10px;border-radius:8px;font:inherit;cursor:pointer;color:#1b2230}}
.steps button small{{display:block;color:#6b7383;font-size:12px}}
.steps button.on{{background:#eef1f6;font-weight:600}}
.stage{{padding:16px;overflow:auto}}
.note{{margin:0 0 10px;color:#3f4756}}
.frame{{width:100%;background:#fff;border-radius:10px;box-shadow:0 1px 3px rgba(0,0,0,.08);overflow:hidden;position:relative}}
.frame iframe{{border:0;transform-origin:0 0;position:absolute;top:0;left:0}}
.info{{margin-top:14px;background:#fff;border-radius:10px;padding:14px 16px;font-size:13.5px}}
.info h2{{font-size:15px;margin:0 0 6px}}
.sw{{display:inline-flex;align-items:center;gap:6px;margin:0 12px 6px 0}}
.sw i{{width:18px;height:18px;border-radius:4px;border:1px solid rgba(0,0,0,.15);display:inline-block}}
@media(max-width:800px){{.wrap{{grid-template-columns:1fr}}.steps{{display:flex;overflow-x:auto}}.steps button{{min-width:140px}}}}
</style></head><body>
<div class="bar"><h1>{name}</h1><span class="meta">{category}</span>
<span class="seg" id="who"><button data-w="teller" class="on">行員端</button><button data-w="customer">客戶端</button></span>
<span class="nav"><button id="prev">← 上一步</button> <button id="next">下一步 →</button></span>
<span class="meta">← → 鍵切換步驟</span></div>
<div class="wrap"><nav class="steps" id="steps"></nav>
<main class="stage"><p class="note" id="note"></p><div class="frame" id="frame"><iframe id="f" title="畫面"></iframe></div>
<section class="info"><h2>設計說明</h2>{info}</section></main></div>
<script>
{{
const D={data};
const src=id=>document.getElementById(id).textContent;D.theme=src("theme");D.patch=src("patch");
const SIZE={{teller:[1440,900],customer:[1280,800]}};
let i=0,who="teller";
const f=document.getElementById("f"),frame=document.getElementById("frame");
const steps=document.getElementById("steps");
steps.innerHTML=D.steps.map((s,k)=>`<button data-k="${{k}}">${{k+1}}. ${{s.title}}<small>${{s.note}}</small></button>`).join("");
function doc(){{const s=D.steps[i];return `<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">${{D.fonts}}<style>${{D.css[who]}}</style><style>${{D.theme}}</style></head><body class="${{who}}">${{s[who]}}<script>${{D.patch}}<\\/script></body></html>`}}
function fit(){{const [w,h]=SIZE[who];const k=frame.clientWidth/w;f.style.width=w+"px";f.style.height=h+"px";f.style.transform=`scale(${{k}})`;frame.style.height=(h*k)+"px"}}
function show(){{f.srcdoc=doc();fit();document.getElementById("note").textContent=D.steps[i].note;
 for(const b of steps.children)b.classList.toggle("on",+b.dataset.k===i);
 for(const b of document.querySelectorAll("#who button"))b.classList.toggle("on",b.dataset.w===who);
 history.replaceState(null,"",`#${{who}}-${{D.steps[i].id}}`)}}
steps.onclick=e=>{{const b=e.target.closest("button");if(b){{i=+b.dataset.k;show()}}}};
document.getElementById("who").onclick=e=>{{const b=e.target.closest("button");if(b){{who=b.dataset.w;show()}}}};
document.getElementById("prev").onclick=()=>{{i=Math.max(0,i-1);show()}};
document.getElementById("next").onclick=()=>{{i=Math.min(D.steps.length-1,i+1);show()}};
addEventListener("keydown",e=>{{if(e.key==="ArrowRight")document.getElementById("next").click();if(e.key==="ArrowLeft")document.getElementById("prev").click()}});
addEventListener("resize",fit);
function route(){{const m=location.hash.match(/^#(teller|customer)-(.+)$/);if(m){{who=m[1];const k=D.steps.findIndex(s=>s.id===m[2]);if(k>=0)i=k}}show()}}
addEventListener("hashchange",route);
route();
}}
</script></body></html>
"""


def info_html(meta: dict) -> str:
    parts = [f"<p>{html.escape(meta.get('summary', ''))}</p>"]
    if pal := meta.get("palette"):
        parts.append(
            "<p>"
            + "".join(
                f'<span class="sw"><i style="background:{html.escape(v)}"></i>{html.escape(k)} {html.escape(v)}</span>'
                for k, v in pal.items()
            )
            + "</p>"
        )
    if t := meta.get("type"):
        parts.append(f"<p>字體：{html.escape(t)}</p>")
    if refs := meta.get("refs"):
        parts.append("<p>參考：" + "；".join(html.escape(r) for r in refs) + "</p>")
    if ux := meta.get("ux"):
        parts.append("<ul>" + "".join(f"<li>{html.escape(x)}</li>" for x in ux) + "</ul>")
    return "\n".join(parts)


def strip_toasts(h: str) -> str:
    """擷取時剛好浮在畫面上的通知（toast）不放進 mockup。"""
    return re.sub(r'<div class="toasts"[^>]*>.*?</div></div>|<div class="toasts"[^>]*></div>', '<div class="toasts"></div>', h, flags=re.DOTALL)


BLOCK = r'<script type="{t}" id="{i}">\n?(.*?)\n?</script>'


def read_source(folder: Path) -> tuple[dict, str, str]:
    """從現有的 index.html 讀回 meta／theme／patch。"""
    h = (folder / "index.html").read_text(encoding="utf-8")

    def block(t: str, i: str) -> str:
        m = re.search(BLOCK.format(t=re.escape(t), i=i), h, flags=re.DOTALL)
        if not m:
            raise SystemExit(f"{folder}/index.html 找不到 id={i} 區塊")
        return m.group(1).replace("<\\/", "</")

    return json.loads(block("application/json", "meta")), block("text/css", "theme"), block("text/plain", "patch")


def build(folder: Path, snap: dict, meta: dict, theme: str, patch: str) -> Path:
    for name, text in (("theme", theme), ("patch", patch)):
        if "</script" in text.lower():
            raise SystemExit(f"{folder}: {name} 裡不能出現 </script")
    fonts = "".join(f'<link rel="stylesheet" href="{html.escape(u)}">' for u in meta.get("fonts", []))
    steps = [{**s, "teller": strip_toasts(s["teller"]), "customer": strip_toasts(s["customer"])} for s in snap["steps"]]
    data = {"css": snap["css"], "steps": steps, "fonts": fonts}
    # </script> 不能出現在內嵌 JSON 裡
    blob = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    name = meta.get("name", folder.name)
    out = folder / "index.html"
    out.write_text(
        PLAYER.format(
            title=html.escape(f"饒炸165 設計｜{name}"),
            name=html.escape(name),
            category=html.escape(meta.get("category", "")),
            info=info_html(meta),
            meta=json.dumps(meta, ensure_ascii=False, indent=2).replace("</", "<\\/"),
            theme=theme.strip("\n"),
            patch=patch.strip("\n"),
            data=blob,
        ),
        encoding="utf-8",
    )
    return out


def main(argv: list[str]) -> None:
    snap = json.loads(SNAP.read_text(encoding="utf-8"))
    if argv[:1] == ["--new"]:
        for a in argv[1:]:
            f = Path(a).resolve()
            f.mkdir(parents=True, exist_ok=True)
            meta = {"name": f.name, "category": f.parent.name, "summary": "", "fonts": [], "palette": {}, "ux": []}
            print("new", build(f, snap, meta, "/* 風格 CSS */", "").relative_to(ROOT.parent))
        return
    folders = (
        sorted(p.parent for p in ROOT.rglob("index.html") if 'id="meta"' in p.read_text(encoding="utf-8"))
        if argv == ["--all"]
        else [Path(a).resolve() for a in argv]
    )
    for f in folders:
        print("built", build(f, snap, *read_source(f)).relative_to(ROOT.parent))


if __name__ == "__main__":
    main(sys.argv[1:] or ["--all"])
