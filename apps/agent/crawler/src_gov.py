"""Official / government sources.

- 165dashboard.tw (內政部警政署 165打詐儀錶板): JSON API under /CIB_DWS_API/api/
    * CaseStudy/GetDailyCaseStudyList?date=<ISO>  -> 10 featured cases before date (walk backwards)
    * CaseStudy/GetCaseStudy?id=                  -> full case (CaseContent/TacticAnalysis/PreventionTips)
    * CaseSummary/GetCaseSummaryList (POST)       -> per-city first-person case summaries, keyword search
    * DownloadArea/GetEnableCategory + GetDownloadAreaMediaList (POST) -> 宣導圖卡 (base64 images)
- 165.npa.gov.tw (165全民防騙網): /api/article/list/<cat>, /api/article/detail/<cat>/<id>
- www.fsc.gov.tw (金管會) 新聞稿 keyword search 「詐騙」
"""

from __future__ import annotations

import base64
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from common import (Http, HostBlocked, Store, log_failure, make_article, method_types, sid)

DASH = "https://165dashboard.tw/CIB_DWS_API/api"
NPA = "https://165.npa.gov.tw"
FSC = "https://www.fsc.gov.tw/ch/"

LIC_165 = "TW-gov: 內政部警政署/刑事警察局 (165). Text: gov website content. Images: 165宣導素材—可視宣導需要下載使用、未經許可不得改作 (use as-is, credit 刑事警察局)"
LIC_FSC = "TW-gov: 金融監督管理委員會 新聞稿 (政府網站資料開放宣告 / OGDL-1.0 assumed; attribute 金管會)"
SINCE = "2022-01-01"


def _date(s: str | None) -> str | None:
    if not s:
        return None
    return s[:10]


# ------------------------------------------------------------ 165dashboard case studies

def dashboard_case_studies(http: Http, store: Store, limit: int = 200):
    seen, date, n = set(), "2099-01-01T00:00:00.000Z", 0
    while n < limit:
        try:
            body = http.get(f"{DASH}/CaseStudy/GetDailyCaseStudyList", params={"date": date},
                            check_robots=False).json().get("body") or []
        except HostBlocked:
            return
        except Exception as e:  # noqa: BLE001
            log_failure("165dashboard", date, repr(e))
            return
        new = [c for c in body if c["Id"] not in seen]
        if not new:
            break
        for c in new:
            seen.add(c["Id"])
            url = f"https://165dashboard.tw/fraud-method/{c['Id']}"
            if (c.get("CaseDate") or "")[:10] < SINCE:
                continue
            if store.has(url):
                continue
            try:
                d = http.get(f"{DASH}/CaseStudy/GetCaseStudy", params={"id": c["Id"]},
                             check_robots=False).json()["body"]
            except Exception as e:  # noqa: BLE001
                log_failure("165dashboard", url, repr(e))
                d = c
            text = (f"{d.get('CaseContent','')}\n【詐騙手法分析】\n{d.get('TacticAnalysis','')}"
                    f"\n【防詐建議】\n{d.get('PreventionTips','')}")
            a = make_article(source="165打詐儀錶板-詐騙案例", url=url, title=d["CaseTitle"],
                             published_at=_date(d.get("CaseDate")), text=text, license=LIC_165,
                             redistribute=False, hint_types=method_types(d.get("FraudMethod", "")),
                             extra={"fraud_method": d.get("FraudMethod")})
            store.add_article(a)
            n += 1
        date = min(c["CaseDate"] for c in body)
        if date[:10] < SINCE:
            break
    print(f"[165dashboard case studies] +{n}")


# ------------------------------------------------------------ 165dashboard city case summaries

SUMMARY_KEYWORDS = ["行員", "臨櫃", "郵局", "定存", "監管", "換號碼", "面交"]


def dashboard_case_summaries(http: Http, store: Store, per_keyword: int = 30):
    total = 0
    for kw in SUMMARY_KEYWORDS:
        got, page = 0, 1
        while got < per_keyword and page <= 6:
            payload = {"UsingPaging": True, "NumberOfPerPage": 50, "PageIndex": page,
                       "SortOrderInfos": [{"SortField": "CaseDate", "SortOrder": "DESC"}],
                       "SearchTermInfos": [], "Keyword": kw, "CityId": None, "CaseDate": None}
            try:
                body = http.post(f"{DASH}/CaseSummary/GetCaseSummaryList", json=payload,
                                 check_robots=False).json()["body"]
            except HostBlocked:
                return
            except Exception as e:  # noqa: BLE001
                log_failure("165dashboard", f"CaseSummary kw={kw} p={page}", repr(e))
                break
            rows = body.get("Detail") or []
            if not rows:
                break
            for r in rows:
                url = f"https://165dashboard.tw/city-case-summary#{r['Id']}"
                if store.has(url) or len(r.get("Summary") or "") < 120:
                    continue
                a = make_article(source="165打詐儀錶板-縣市案例摘要", url=url,
                                 title=f"{r.get('CityName','')}｜{r.get('CaseTitle','')}",
                                 published_at=_date(r.get("CaseDate")), text=r["Summary"],
                                 license=LIC_165, redistribute=False,
                                 hint_types=method_types(r.get("CaseTitle", "")),
                                 extra={"fraud_method": r.get("CaseTitle"), "city": r.get("CityName")})
                # keep only summaries that carry a recognisable scenario
                if kw in ("行員", "臨櫃", "郵局") and not a["counter_intercept"]:
                    continue
                store.add_article(a)
                got += 1
                total += 1
                if got >= per_keyword:
                    break
            page += 1
    print(f"[165dashboard case summaries] +{total}")


# ------------------------------------------------------------ 165dashboard download area (posters)

def dashboard_posters(http: Http, store: Store, per_category: int = 24):
    url_page = "https://165dashboard.tw/download-area"
    try:
        cats = http.get(f"{DASH}/DownloadArea/GetEnableCategory", check_robots=False).json()["body"]
    except Exception as e:  # noqa: BLE001
        log_failure("165dashboard", "GetEnableCategory", repr(e))
        return
    n = 0
    for c in cats:
        art_url = f"https://165dashboard.tw/download-area/{c['Id']}"
        aid = sid(art_url)
        payload = {"UsingPaging": True, "NumberOfPerPage": per_category, "PageIndex": 1, "Id": c["Id"],
                   "SearchTermInfos": [{"SearchField": "Status", "SearchValue": "1"}]}
        try:
            body = http.post(f"{DASH}/DownloadArea/GetDownloadAreaMediaList", json=payload,
                             params={k: v for k, v in payload.items() if k != "SearchTermInfos"},
                             check_robots=False).json()["body"]
        except Exception as e:  # noqa: BLE001
            log_failure("165dashboard", art_url, repr(e))
            continue
        ids = []
        for i, m in enumerate(body.get("Detail") or []):
            img = m.get("Image") or {}
            if not img.get("Data"):
                continue
            fn = (img.get("FileName") or "x.jpg").lower()
            ext = "png" if fn.endswith(".png") else "jpg"
            iid = store.add_image(http, aid, art_url,
                                  f"{DASH}/DownloadArea/GetDownlodAreaImage?id={m['Id']}", i,
                                  alt=f"165打詐儀錶板 下載專區：{c['CategoryName']}", license=LIC_165,
                                  poster_ok=True, data=base64.b64decode(img["Data"]), ext=ext)
            if iid:
                ids.append(iid)
                n += 1
        if ids and not store.has(art_url):
            a = make_article(source="165打詐儀錶板-下載專區", url=art_url,
                             title=f"165打詐儀錶板 宣導素材：{c['CategoryName']}",
                             published_at=_date(c.get("CreateTime")),
                             text=f"內政部警政署165打詐儀錶板「下載專區」宣導圖卡分類：{c['CategoryName']}（共{len(ids)}張圖）。",
                             license=LIC_165, redistribute=False, extra={"kind": "poster_collection"})
            a["images"] = ids
            store.add_article(a)
    print(f"[165dashboard posters] +{n} images")


def dashboard_imagecards(http: Http, store: Store):
    """ImageCard (圖卡) + Advocacy (宣導貼文封面圖) lists — official 宣導 infographics."""
    n = 0
    for ep, kind, title_k, img_k in [("ImageCard/GetImageCardList", "圖卡", "Title", "ImageUrl"),
                                     ("Advocacy/GetAdvocacyList", "宣導貼文", "Title", "CoverImageUrl")]:
        page = 1
        while page <= 10:
            payload = {"UsingPaging": True, "NumberOfPerPage": 20, "PageIndex": page,
                       "SortOrderInfos": [], "SearchTermInfos": []}
            try:
                body = http.post(f"{DASH}/{ep}", json=payload, check_robots=False).json()["body"]
            except Exception as e:  # noqa: BLE001
                log_failure("165dashboard", ep, repr(e))
                break
            for it in body.get("Detail") or []:
                url = f"https://165dashboard.tw/#{ep.split('/')[0]}-{it['Id']}"
                if store.has(url) or not it.get(img_k):
                    continue
                a = make_article(source=f"165打詐儀錶板-{kind}", url=url, title=it[title_k],
                                 published_at=_date(it.get("PublishDate") or it.get("CreateTime")),
                                 text=it.get("Content") or f"165打詐儀錶板{kind}：{it[title_k]}",
                                 license=LIC_165, redistribute=False, extra={"kind": "poster"})
                iid = store.add_image(http, a["id"], "https://165dashboard.tw/",
                                      "https://165dashboard.tw" + it[img_k], 0, alt=it[title_k],
                                      license=LIC_165, poster_ok=True)
                if iid:
                    a["images"] = [iid]
                    n += 1
                store.add_article(a)
            if page >= (body.get("TotalPages") or 1):
                break
            page += 1
    print(f"[165dashboard imagecards/advocacy] +{n} images")


# ------------------------------------------------------------ 165.npa.gov.tw articles

NPA_CATS = {"1": "最新消息", "5": "防詐宣導", "6": "宣導素材", "9": "資訊公告", "A": "常見問答"}
NPA_SKIP = re.compile(r"通報|排名|清單|境外帳戶|高風險業者|儀錶板 邀您|更多")


def npa_articles(http: Http, store: Store):
    n = 0
    for cat, cname in NPA_CATS.items():
        try:
            items = http.get(f"{NPA}/api/article/list/{cat}").json()
        except HostBlocked:
            return
        except Exception as e:  # noqa: BLE001
            log_failure("165.npa.gov.tw", f"list {cat}", repr(e))
            continue
        for it in items:
            if (it.get("publishDate") or "")[:10] < SINCE:
                continue
            if cat in "9" and NPA_SKIP.search(it["title"]):
                continue
            if cat in "56" and it["title"].startswith("📌"):
                continue
            url = f"{NPA}/#/article/{cat}/{it['id']}"
            if store.has(url):
                continue
            try:
                d = http.get(f"{NPA}/api/article/detail/{cat}/{it['id']}").json()
            except HostBlocked:
                return
            except Exception as e:  # noqa: BLE001
                log_failure("165.npa.gov.tw", url, repr(e))
                continue
            soup = BeautifulSoup(d.get("content") or "", "html.parser")
            for br in soup.find_all("br"):
                br.replace_with("\n")
            text = "\n".join(p.get_text(" ", strip=True) for p in soup.find_all(["p", "li", "td", "h2", "h3"])) \
                or soup.get_text("\n", strip=True)
            a = make_article(source=f"165全民防騙網-{cname}", url=url, title=d.get("title") or it["title"],
                             published_at=_date(d.get("publishDate")), text=text, license=LIC_165,
                             redistribute=False)
            imgs = []
            for k, img in enumerate(soup.find_all("img")):
                src = img.get("src") or ""
                if not src or src.startswith("data:"):
                    continue
                full = urljoin(NPA + "/", src)
                own = full.startswith(NPA + "/")  # external (fbcdn/ytimg…) images are not 165's to license
                iid = store.add_image(http, a["id"], url, full, k, alt=img.get("alt") or a["title"],
                                      license=LIC_165 if own else "third-party (embedded in 165 page); unknown",
                                      poster_ok=own)
                if iid:
                    imgs.append(iid)
            a["images"] = imgs
            if len(a["text"]) < 30 and not imgs:
                continue
            store.add_article(a)
            n += 1
    print(f"[165.npa.gov.tw] +{n}")


# ------------------------------------------------------------ FSC press releases

def fsc_press(http: Http, store: Store, pages: int = 6):
    n = 0
    for page in range(1, pages + 1):
        list_url = (f"{FSC}home.jsp?id=96&parentpath=0,2&mcustomize=news_list.jsp"
                    f"&keyword=%E8%A9%90%E9%A8%99&page={page}")
        try:
            html = http.get(list_url).text
        except HostBlocked:
            return
        except Exception as e:  # noqa: BLE001
            log_failure("fsc.gov.tw", list_url, repr(e))
            break
        links = re.findall(r'href="(home\.jsp\?id=96&parentpath=0,2&mcustomize=news_view\.jsp&dataserno=(\d+)&dtable=News)"', html)
        if not links:
            break
        stop = False
        for href, serno in dict.fromkeys(links):
            if serno[:4] < SINCE[:4]:
                stop = True
                continue
            url = FSC + href
            if store.has(url):
                continue
            try:
                soup = BeautifulSoup(http.get(url).text, "html.parser")
            except HostBlocked:
                return
            except Exception as e:  # noqa: BLE001
                log_failure("fsc.gov.tw", url, repr(e))
                continue
            main = soup.select_one("div.maincontent") or soup.select_one("div#ap")
            if not main:
                continue
            title_el = main.select_one(".subject") or soup.find("h3")
            title = title_el.get_text(" ", strip=True) if title_el else soup.title.get_text(strip=True)
            for br in main.find_all("br"):
                br.replace_with("\n")
            text = main.get_text("\n", strip=True)
            if text.startswith(title):
                text = text[len(title):]
            m = re.search(r"20\d\d-\d\d-\d\d", text[:40])
            pub = m.group(0) if m else f"{serno[:4]}-{serno[4:6]}-{serno[6:8]}"
            a = make_article(source="金管會-新聞稿", url=url, title=title, published_at=pub, text=text,
                             license=LIC_FSC, redistribute=False)
            imgs = []
            for k, img in enumerate(main.find_all("img")):
                src = img.get("src") or ""
                if src and not src.startswith("data:") and "icon" not in src.lower():
                    iid = store.add_image(http, a["id"], url, urljoin(url, src), k,
                                          alt=img.get("alt") or title, license=LIC_FSC, poster_ok=True)
                    if iid:
                        imgs.append(iid)
            a["images"] = imgs
            store.add_article(a)
            n += 1
        if stop:
            break
    print(f"[fsc.gov.tw] +{n}")
