"""Regenerate the counts section of data/news/README.md from the jsonl files."""

from __future__ import annotations

import collections
import re

from common import ARTICLES, DATA, FAILURES, IMAGES, load_jsonl

README = DATA / "README.md"
START, END = "<!-- STATS:START -->", "<!-- STATS:END -->"


def table(counter: collections.Counter, head: str) -> str:
    rows = [f"| {head} | n |", "|---|---:|"] + [f"| {k} | {v} |" for k, v in counter.most_common()]
    return "\n".join(rows)


def render() -> str:
    arts, imgs = load_jsonl(ARTICLES), load_jsonl(IMAGES)
    fails = load_jsonl(FAILURES)
    src = collections.Counter(a["source"] for a in arts)
    st = collections.Counter(t for a in arts for t in a["scam_types"])
    pt = collections.Counter(p for a in arts for p in a["patterns"])
    years = collections.Counter((a.get("published_at") or "????")[:4] for a in arts)
    official = sum(1 for a in arts if a["license"] != "copyrighted-news")
    ci = sum(a["counter_intercept"] for a in arts)
    el = sum(a["elder"] for a in arts)
    both = sum(a["counter_intercept"] and a["elder"] for a in arts)
    pok = sum(i["poster_ok"] for i in imgs)
    url_re = re.compile(r"https?://\S+")
    fsrc = collections.Counter(f["source"] + ": " + url_re.sub("", f["reason"])[:80] for f in fails)
    out = [
        f"- articles: **{len(arts)}** (official/government: {official}, news: {len(arts) - official})",
        f"- counter_intercept (bank/post-office counter intervention): **{ci}**",
        f"- elder: **{el}**; counter_intercept AND elder: **{both}**",
        f"- images: **{len(imgs)}** (poster_ok: **{pok}**)",
        "", "### By source", table(src, "source"),
        "", "### By scam_type", table(st, "scam_type"),
        "", "### By pattern", table(pt, "pattern"),
        "", "### By year (published_at)", table(collections.Counter(dict(sorted(years.items()))), "year"),
        "", "### Logged failures (data/news/failures.jsonl)",
        table(fsrc, "source: reason") if fsrc else "(none)",
    ]
    return "\n".join(out)


def write_readme():
    body = render()
    if README.exists():
        txt = README.read_text(encoding="utf-8")
        if START in txt and END in txt:
            pre, rest = txt.split(START, 1)
            post = rest.split(END, 1)[1]
            README.write_text(f"{pre}{START}\n{body}\n{END}{post}", encoding="utf-8")
            print(body)
            return
    README.write_text(f"# data/news\n\n## Counts\n\n{START}\n{body}\n{END}\n", encoding="utf-8")
    print(body)
