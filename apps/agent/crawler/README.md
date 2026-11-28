# 新聞與 165 案例爬蟲（RAG 語料）

產出 `data/news/`（不進 git）：`articles.jsonl`（文章與標籤）、`images.jsonl`＋`images/`（圖片與授權）。
相似案例檢索（`raozha_agent.retrieval`）讀 `articles.jsonl`。

```bash
# repo 根目錄；可重跑（已抓過的網址會跳過）
uv run --with requests --with beautifulsoup4 python apps/agent/crawler/run_all.py
uv run --with requests --with beautifulsoup4 python apps/agent/crawler/run_all.py --stats --retag   # 改了標籤規則後重新標註
```

- 來源：165 打詐儀錶板與 165 全民防騙網（讀它們網頁背後的 JSON API）、金管會新聞稿、中央社、公視（`seeds_news.txt` 是用網路搜尋找到的新聞網址）。
- 禮貌：通用 User-Agent、遵守 robots.txt、同一主機每次間隔 ≥ 1.1 秒、遇到 403／429 就停止連那個主機。
- 授權：新聞全文只留在本機做檢索（`redistribute=false`），客戶螢幕只顯示標題、短摘要與出處；新聞圖片 `poster_ok=false`。
  165 宣導素材可依宣導需要下載使用、**不得改作**（原圖使用、標註刑事警察局）；含人物的記者會照片使用前要再確認。
- 詳細的來源統計、標籤規則與限制寫在產生的 `data/news/README.md`。
