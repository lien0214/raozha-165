"""Mainstream news (CNA 中央社, PTS 公視新聞網).

Seeds come from seeds_news.txt (URLs found via web search for the queries listed there).
From each fetched article we also follow in-page links to other articles on the same site
whose anchor text mentions 詐 (related-news boxes), breadth-first, up to --news-limit.

Full text is stored locally only for retrieval: license=copyrighted-news, redistribute=false,
images poster_ok=false.
"""

from __future__ import annotations

import json
import re
from collections import deque
from pathlib import Path
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from common import LICENSE_NEWS, Http, HostBlocked, Store, log_failure, make_article

HERE = Path(__file__).parent
SEEDS = HERE / "seeds_news.txt"
SINCE = "2022-01-01"

SITES = {
    "www.cna.com.tw": {
        "name": "中央社CNA",
        "article": re.compile(r"^https://www\.cna\.com\.tw/news/a[a-z]+/(\d{12})\.aspx$"),
        "body": ["div.paragraph"],
    },
    "news.pts.org.tw": {
        "name": "公視新聞網PNN",
        "article": re.compile(r"^https://news\.pts\.org\.tw/article/(\d+)$"),
        "body": ["div.post-article", "article"],
    },
}
RELEVANT = re.compile(r"詐")
STRONG = re.compile(r"行員|臨櫃|郵局|銀行|阻詐|攔|長者|老翁|老婦|翁|婦|嬤|定存|監管|假檢警|假投資|假交友|猜猜|換號碼|解除分期")


def norm(url: str) -> str:
    url = url.split("#")[0].split("?")[0]
    return url.rstrip("/") if "pts.org.tw" in url else url


def read_seeds() -> list[str]:
    if not SEEDS.exists():
        return []
    out = []
    for line in SEEDS.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            out.append(norm(line.split()[0]))
    return out


def meta(soup, *names):
    for n in names:
        m = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
        if m and m.get("content"):
            return m["content"].strip()
    return None


def parse(url: str, html: str, site: dict):
    soup = BeautifulSoup(html, "html.parser")
    title = meta(soup, "og:title") or (soup.title.get_text(strip=True) if soup.title else "")
    title = re.split(r"\s*[|｜]\s*(社會|生活|政治|地方|財經|產經|國際|科技|文化|運動|重點|公視|中央社)", title)[0].strip()
    pub = (meta(soup, "article:published_time", "pubdate") or "")[:10] or None
    body = None
    for sel in site["body"]:
        body = soup.select_one(sel)
        if body:
            break
    if not body:
        return None
    for bad in body.select("script, style, figure, .moreArticle, .paragraph-ad, .ad, iframe, aside"):
        bad.decompose()
    paras = [p.get_text(" ", strip=True) for p in body.find_all("p")]
    text = "\n".join(p for p in paras if p) or body.get_text("\n", strip=True)
    image = meta(soup, "og:image")
    links = []
    for a in soup.find_all("a", href=True):
        href = norm(urljoin(url, a["href"]))
        if site["article"].match(href):
            links.append((href, a.get_text(" ", strip=True)))
    return {"title": title, "published_at": pub, "text": text, "image": image, "links": links}


def crawl_news(http: Http, store: Store, limit: int = 160):
    seeds = read_seeds()
    q = deque((u, True) for u in seeds)
    seen = set(store.articles) | set()
    queued = set(seeds)
    n = 0
    while q and n < limit:
        url, is_seed = q.popleft()
        host = urlparse(url).netloc
        site = SITES.get(host)
        if not site or host in http.blocked:
            continue
        m = site["article"].match(url)
        if not m:
            continue
        if "cna.com.tw" in host and m.group(1)[:8] < SINCE.replace("-", ""):
            continue
        if url in seen:
            continue
        seen.add(url)
        try:
            html = http.get(url).text
        except HostBlocked:
            continue
        except PermissionError as e:
            log_failure(site["name"], url, str(e))
            continue
        except Exception as e:  # noqa: BLE001
            log_failure(site["name"], url, repr(e))
            continue
        p = parse(url, html, site)
        if not p or len(p["text"]) < 150:
            log_failure(site["name"], url, "no body text parsed")
            continue
        if p["published_at"] and p["published_at"] < SINCE:
            continue
        for href, anchor in p["links"]:
            if href not in queued and href not in seen and RELEVANT.search(anchor) and STRONG.search(anchor):
                queued.add(href)
                q.append((href, False))
        if not RELEVANT.search(p["title"] + p["text"][:400]):
            continue
        a = make_article(source=site["name"], url=url, title=p["title"], published_at=p["published_at"],
                         text=p["text"], license=LICENSE_NEWS, redistribute=False,
                         extra={"seed": is_seed})
        if p["image"]:
            iid = store.add_image(http, a["id"], url, p["image"], 0, alt=p["title"],
                                  license=LICENSE_NEWS, poster_ok=False)
            if iid:
                a["images"] = [iid]
        store.add_article(a)
        n += 1
        if n % 20 == 0:
            print(f"  news … {n}")
    print(f"[news] +{n} (queue left {len(q)})")
