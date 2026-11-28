"""Build / refresh the local fraud-case corpus under data/news/.

Re-runnable and idempotent: URLs already in data/news/articles.jsonl are skipped.

    uv run --with requests --with beautifulsoup4 python apps/agent/crawler/run_all.py
    ... run_all.py --only news --news-limit 200
    ... run_all.py --stats          # just rewrite README counts
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from common import Http, Store, retag_all  # noqa: E402
import src_gov  # noqa: E402
import src_news  # noqa: E402
import stats  # noqa: E402

STEPS = {
    "dashboard_cases": lambda h, s, a: src_gov.dashboard_case_studies(h, s, limit=a.case_limit),
    "dashboard_summaries": lambda h, s, a: src_gov.dashboard_case_summaries(h, s, per_keyword=a.summary_per_kw),
    "dashboard_posters": lambda h, s, a: src_gov.dashboard_posters(h, s),
    "dashboard_imagecards": lambda h, s, a: src_gov.dashboard_imagecards(h, s),
    "npa":lambda h, s, a: src_gov.npa_articles(h, s),
    "fsc": lambda h, s, a: src_gov.fsc_press(h, s),
    "news": lambda h, s, a: src_news.crawl_news(h, s, limit=a.news_limit),
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", choices=list(STEPS), help="run only these steps")
    ap.add_argument("--case-limit", type=int, default=200)
    ap.add_argument("--summary-per-kw", type=int, default=20)
    ap.add_argument("--news-limit", type=int, default=160)
    ap.add_argument("--stats", action="store_true", help="only regenerate README stats")
    ap.add_argument("--retag", action="store_true", help="with --stats: re-apply tagging rules first")
    a = ap.parse_args()
    if not a.stats:
        http, store = Http(), Store()
        for name in a.only or STEPS:
            print(f"== {name}")
            try:
                STEPS[name](http, store, a)
            except Exception as e:  # noqa: BLE001
                print(f"!! step {name} failed: {e!r}")
    if not a.stats or a.retag:
        retag_all(Store())
    stats.write_readme()


if __name__ == "__main__":
    main()
