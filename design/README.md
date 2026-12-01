# 饒炸165 設計 mockup

| 路徑 | 內容 |
|---|---|
| `current/` | **目前產品**：從真的產品擷取的行員＋客戶畫面（2026-12-01 起：先問清楚 → 有疑點才處置 → 客戶決定，不分級），`index.html` 可逐步播放 |
| `<類別>/<風格>/index.html` | 10 版風格，每版只有這一個檔：最上面的 `meta`／`theme`／`patch` 區塊可手改，套在同一組畫面上 |
| `tools/` | `capture.mjs` 擷取畫面、`sanitize.py` 換掉新聞內容、`build.py` 重新產生 `index.html`（`--new` 開新風格） |
| `teller.html`、`customer.html` | 舊版手刻互動 mockup（teller 為 v0.1.0 全語音版；v0.0.2 見 tag `design-v0.0.2`），保留參考 |

## 風格版本

| 類別 | 資料夾 | 版本 |
|---|---|---|
| 公務信任 | `civic/` | `plain-gov` 公文清楚、`swiss-grid` 瑞士網格、`universal-ud` 通用設計 UD |
| 金融穩重 | `finance/` | `trust-navy` 穩重海軍藍、`passbook` 存摺、`ops-console` 作業台 |
| 溫暖照護 | `care/` | `calm-sage` 安心照護、`taigi-home` 台語厝內（有 patch） |
| 高對比清楚 | `clarity/` | `high-contrast` 高對比、`stage-signal` 階段號誌（有 patch；原「強度號誌」，產品不再分級後改跟著階段變色） |

有 patch 的版本牽涉操作／文字改動：選中後要在 `apps/web` 實作並跑 e2e，不能只搬 CSS。

## 為什麼用「真實畫面＋風格 CSS」

- 每一版都套在同一組畫面上，比較公平。
- `theme` 區塊用的 class 名稱跟 `apps/web` 一樣：選中的風格可以直接搬回產品（行為改動另外在產品分支改，並跑 e2e）。

## 改風格

1. 直接改 `index.html` 最上面的區塊：`id="meta"`（名稱、說明、配色、字體）、`id="theme"`（CSS）、`id="patch"`（DOM 改動，選用）。
2. 跑 `python3 design/tools/build.py --all`：設計說明和標題跟著 meta 更新。（只改 theme／patch 不跑也看得到，播放器直接讀這兩個區塊。）

## 重新擷取（產品畫面改了之後）

```bash
# 先起整套：make up && make seed
cp design/tools/capture.mjs e2e/_capture.mjs
(cd e2e && node _capture.mjs ../design/current/snapshots.json)
python3 design/tools/sanitize.py design/current/snapshots.json
python3 design/tools/build.py --all
```

版本用 git tag（例如 `design-v0.3.0`），不另外複製資料夾。
