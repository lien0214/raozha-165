---
id: research.elder-evidence
title: 長者與詐騙：研究與統計
version: 0.1
status: draft
last_updated: 2026-11-28
source: 2026-11-27 桌面研究（web search 摘要；多數未逐篇讀原文）
audience: [product, pitch]
tags: [research, elderly, dignity, statistics]
related: [70-research/README.md, 70-research/bank-practices.md]
---

# 長者與詐騙：研究與統計

> ⚠️ 本頁大多來自搜尋摘要，**還沒逐篇讀原文**，核對等級視同 `verified-secondary` 或更低。放進 pitch 前，請打開原文確認數字與上下文。

## 一、長者心理：為什麼「直接勸」沒用

| 發現 | 來源 | 限制 |
|---|---|---|
| 家屬討論長輩受騙的貼文中，約 68% 描述長輩抗拒或繼續被騙，約三分之一接受勸阻 | [Family Intervention Barriers（arXiv）](https://arxiv.org/html/2611.24899) | 論壇觀察，不是實驗 |
| 防詐設計要尊重長者的自主與決定權 | [Hear Us, then Protect Us（CHI）](https://dl.acm.org/doi/full/10.1145/3706598.3714423) | 參與式設計研究，樣本小 |
| 53% 的人認為受害者自己也有責任；責怪讓受害者更不願意說出來 | [AARP](https://www.aarp.org/money/scams-fraud/victim-blaming/) | 美國調查 |
| 尷尬、羞恥是長者不通報的原因之一 | [Havers et al. 2024](https://discovery.ucl.ac.uk/10198960/1/Health%20%20%20Social%20Care%20in%20the%20Community%20-%202024%20-%20Havers%20-%20Exploring%20the%20Factors%20Preventing%20Older%20Adults%20From%20Reporting.pdf)、[DOJ](https://www.justice.gov/elderjustice/media/1412891/dl) | 英美資料 |
| 長者不喜歡「專門針對長者」的金融產品，希望用一般產品並照顧到自己的需求 | [Financial Health Network 報告（PBS 報導）](https://www.pbs.org/wnet/chasing-the-dream/2020/08/hey-personal-finance-apps-how-about-serving-older-people) | 美國焦點團體，質性 |
| 一次性防詐提醒會消退；6 個月後只有收過追加提醒的人，對詐騙投資的興趣明顯降低 | [PMC9765817](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC9765817/)、[PMC12759407](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12759407/) | 摘要轉述，需讀原文 |

**對產品的意義：** 不說「詐騙」、讓長輩自己發現、不另做「老人版」、結案後追加提醒，這些設計都有研究支持。

## 二、長者金融剝削量表

| 量表 | 內容 | 來源 |
|---|---|---|
| LFDSS（2016） | 給接觸長者的專業人員使用的篩檢量表，場景包括金融服務 | [PMC4827151](https://pmc.ncbi.nlm.nih.gov/articles/PMC4827151)、[NIJ](https://nij.ojp.gov/library/publications/lichtenberg-financial-decision-screening-scale-lfdss-new-tool-assessing) |
| FEVS | 17 題，三個面向：財務掌握度、心理脆弱性、人際關係緊張；α = 0.82，AUC = 0.80；另有約 9 題短版 | [PMC7768735](https://pmc.ncbi.nlm.nih.gov/articles/PMC7768735)、[PMC7741514](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7741514/) |

⚠️ 這些量表是給人用的研究工具，沒有驗證過能讓 AI 從對話推論。只能說「參考」，正式使用前要確認授權。

## 三、長者怎麼付錢

**臺灣：**
- 65 歲以上上網率 51.6%（數發部 2023 年調查，[工商時報](https://www.ctee.com.tw/news/20240530701055-431401)）。這是上網率，不是網銀使用率。
- 全體民眾網路銀行使用率 59.8%、行動支付 51.0%（[數發部 114 年數位近用調查](https://www-api.moda.gov.tw/File/Get/moda/zh-tw/UtFPqDu90WXGz2h)）。**沒有找到 65 歲以上的分項數字**。
- 臺灣企銀推出行動銀行 App 樂齡版（[中時](https://wantrich.chinatimes.com/news/20260902900508-420101)），沒有公開使用率。

**國外（參考用）：**
- 日本 2026 年調查（1,420 人）：長者在銀行最常做的是用 ATM 存提款（76.8%），以面對面服務為主，對網銀謹慎（[コスモラボ](https://cosmolab.jp/report/bank_2606/)）。
- 香港：長者覺得臨櫃比較「實在」，但排隊對體力是負擔；八成以上用過網路，只有兩成在網上理財（[香港消委會](https://www.consumer.org.hk/tc/press-release/p-569-age-friendliness-of-banking-services)）。
- 美國：50 歲以上有三分之二從沒用過支付 App（2022 年 Pew，見 [Boston Fed WP2408](https://www.bostonfed.org/-/media/Documents/Workingpapers/PDF/2024/WP2408POST_2.pdf)）。

## 四、詐騙怎麼讓長者交錢

**手法：**
- 2024 年 65 歲以上被害人 9,335 人，佔全體被害人 7.05%（[TVBS](https://news.tvbs.com.tw/local/3100279)）。
- 115 年（2026 年）1–9 月，65 歲以上被害**件數**最多的是假網拍（26.42%），**財損**最高的是假投資（47.19%）（刑事局，見 [工商時報](https://www.ctee.com.tw/news/20260102700012-430404) 等搜尋結果，出處待確認）。
- 長者常見手法：假檢警、猜猜我是誰、解除分期付款（[TVBS](https://news.tvbs.com.tw/local/2793526)，年份不明）。
- 假檢警佔 2025 年 8 月單月財損約 15.81%，排第三（[聯合新聞網](https://udn.com/news/story/124490/8948666)）。

**假檢警被害人輪廓**（`RS-24`，刑事局 114 年上半年分析，verified-original）：
- 2,713 件、財損 53.1 億元，**每案平均近 200 萬元**。
- 女性被害人是男性的 2 倍；**50 歲以上女性約佔 5 成 2**；職業為退休及家管者約 3 成 7。
- 冒用機構以戶政事務所最多（2 成 3）。
- **交付方式以「交付金融卡」最多，佔 5 成 7。**

⚠️ 最後一點對我們很重要：假檢警被害人**多數是把金融卡交出去**，不一定會走到臨櫃。臨櫃攔得到的是需要解定存、贖回、大額領現或匯款的那一部分。pitch 不要說「假檢警都會到臨櫃」。

**交付管道**（依官方宣導資料整理）：

| 管道 | 怎麼發生 | 常見手法 | 來源 |
|---|---|---|---|
| 臨櫃 | 解定存、贖回基金或保險，再匯到「監管帳戶」或領現金 | 假檢警、假投資 | [內政部](https://www.moi.gov.tw/News_Content.aspx?n=4&s=339591)、[新北八里區公所](https://www.bali.ntpc.gov.tw/userfiles/3180200/files/%E6%85%8E%E9%98%B2%E5%81%87%E6%AA%A2%E8%AD%A6%E3%80%8C%E7%9B%A3%E7%AE%A1%E5%B8%B3%E6%88%B6%E3%80%8D(1).pdf) |
| 面交 | 現金或提款卡、存摺交給上門的「專人」或車手 | 假檢警 | [法務部](https://www.phc.moj.gov.tw/media/173957/092710373760.pdf) |
| ATM | 照電話指示操作；也被用來躲避臨櫃關懷提問 | 解除分期付款 | [聯合新聞網](https://udn.com/news/story/124490/9580089)、[蕃新聞](https://n.yam.com/Article/20260722876009) |
| 超商 | 買遊戲點數或 Apple、Google 禮物卡 | 假交友、假客服 | [聯合新聞網](https://udn.com/news/story/6810/9518920) |

**對產品的意義：** 金額大的假檢警、假投資常要臨櫃解定存或領大筆現金，臨櫃仍是對的切入點。詐騙集團改用 ATM 躲避關懷提問，反過來證明臨櫃關懷有效。
