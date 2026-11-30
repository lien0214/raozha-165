# 饒炸165 設計 mockup

| 路徑 | 內容 |
|---|---|
| `current/` | **目前產品**（v0.3.0）：從真的產品擷取 13 個步驟的行員＋客戶畫面，`index.html` 可逐步播放 |
| `<類別>/<風格>/` | 各風格版本（在各自的類別分支上）：`theme.css`＋`meta.json`，套在同一組畫面上 |
| `tools/` | `capture.mjs` 擷取畫面、`sanitize.py` 換掉新聞內容、`build.py` 產生 `index.html` |
| `teller.html`、`customer.html` | 舊版手刻互動 mockup（v0.0.2，分段版之前），保留參考 |

## 為什麼用「真實畫面＋風格 CSS」

- 每一版都套在同一組畫面上，比較公平。
- `theme.css` 用的 class 名稱跟 `apps/web` 一樣：選中的風格可以直接搬回產品（行為改動另外在產品分支改，並跑 e2e）。

## 重新擷取（產品畫面改了之後）

```bash
# 產品分支：make up && make seed
cp design/tools/capture.mjs <產品 repo>/e2e/_capture.mjs
(cd <產品 repo>/e2e && node _capture.mjs <這裡>/design/current/snapshots.json)
python3 design/tools/sanitize.py design/current/snapshots.json
python3 design/tools/build.py --all
```

版本用 git tag（例如 `design-v0.3.0`），不另外複製資料夾。
