---
id: research.readme
title: 研究資料索引
version: 0.1
status: draft
last_updated: 2026-11-28
source: 2026-11-27～28 桌面研究（web search ＋ 原文下載核對）；團隊閱讀清單 information-link
audience: [all]
tags: [research, sources, index]
related: [40-scenarios/data-sources.md, 10-policy/regulatory-checklist.md, 20-domain/sop-blueprint.md]
---

# 研究資料索引

這個資料夾收集產品設計與 pitch 會引用的外部資料。每一筆都標明**核對到什麼程度**，避免把二手摘要或推測當成事實引用。

## 文件

| 文件 | 內容 |
|---|---|
| [care-question-baseline.md](care-question-baseline.md) | 銀行公會「臨櫃作業關懷客戶提問參考範本」逐字整理，作為 SOP 基準 |
| [bank-practices.md](bank-practices.md) | 臺灣銀行與警政機關現有的臨櫃阻詐做法，以及饒炸165 能補的缺口 |
| [supervisory-findings.md](supervisory-findings.md) | 金管會檢查重點與檢查缺失、審計部報告：臨櫃關懷沒做好有官方證據 |
| [evasion-scripts.md](evasion-scripts.md) | 詐騙集團教長者怎麼應付行員：官方記錄的規避說詞與破解方式 |
| [elder-and-fraud-evidence.md](elder-and-fraud-evidence.md) | 長者心理（抗拒糾正、羞恥）、長者付款習慣、詐騙交付管道的研究與統計 |
| [sources/](sources/) | 可保存的原始檔（僅限官方公開、檔案小者） |

## 核對等級

| 等級 | 意思 |
|---|---|
| `verified-original` | 已下載原文，逐字核對過引用內容 |
| `verified-secondary` | 原文無法取得，但有可信二手來源（新聞、官方新聞稿）互相印證 |
| `unverified` | 只有單一摘要或 AI 整理，尚未看到原文；**不可對外引用** |
| `dead-link` | 連結失效，待找替代來源 |

## 來源登錄（RS-xx）

「清單」欄對應 Drive 上 [information-link](https://docs.google.com/document/d/1fb1x33Py7QKp7lCQKWJZ2HF00vxZdj7pTTccsIrw8s0/edit) 閱讀清單的編號。

### 監理、法規與官方表單

| ID | 清單 | 來源 | 年份 | 核對等級 | 用在哪 |
|---|---|---|---|---|---|
| `RS-01` | A01 | [臨櫃作業關懷客戶提問參考範本](https://law.banking.gov.tw/Chi/GetLawFile.ashx?FileID=0000242623)（[PDF](sources/)） | 103 年修正（2014） | `verified-original` | [care-question-baseline](care-question-baseline.md) |
| `RS-17` | A10 | [金管會同意修正範本函](https://law.banking.gov.tw/Chi/printNewsContent.aspx?msgid=1823)（金管銀法字第 10300213040 號） | 2014-08-07 | `verified-original` | 確認 `RS-01` 版本 |
| `RS-14` | A05 | [金管會 104 年函釋：強化臨櫃關懷提問](https://law.banking.gov.tw/Chi/FLAW/PrintFLAWDOC03.aspx?cnt=8&datatype=etype&eadmin=1&edate=20150631&recordNo=5&sdate=20150601) | 2015 | `verified-original` | [supervisory-findings](supervisory-findings.md) |
| `RS-13` | A09 | [金管會 99 年函釋：防詐納入內部稽核](https://law.fsc.gov.tw/LawContent.aspx?id=FE220848) | 2010 | `verified-original` | [supervisory-findings](supervisory-findings.md) |
| `RS-09` | A02 | [115 年度各業別金融檢查重點](https://www.ey.gov.tw/File/7B0F216AC9B6C083?A=C) | 2026 | `verified-original`（PDF 第 11、18–19 頁） | [supervisory-findings](supervisory-findings.md) |
| `RS-10` | A03 | [114 年度下半年主要檢查缺失](https://www.ey.gov.tw/File/A052164D6D5D8271?A=C) | 2025 下半年 | `verified-original`（PDF 第 8–9 頁） | [supervisory-findings](supervisory-findings.md) |
| `RS-12` | A04 | [115 年度上半年主要檢查缺失](https://www.ey.gov.tw/File/D325349CBE4E531B?A=C) | 2026 上半年 | `verified-original`（PDF 第 7–8 頁） | [supervisory-findings](supervisory-findings.md) |
| `RS-11` | A06 | [審計部：政府推動金融機構阻詐情形之審計](https://press.audit.gov.tw/journal/file.php?id=ocFYQ5gWGEqualWGEqualSYqMOWGSlashLOgKfojAZ&type=read) | 政府審計季刊 182 期 | `verified-original` | [supervisory-findings](supervisory-findings.md) |
| `RS-15` | A07 | [防制詐欺犯罪危害應遵循事項辦法](https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=G0380271) | 現行 | `verified-original`（僅確認條文存在） | 法規背景 |
| `RS-16` | A08 | [詐欺犯罪危害防制條例](https://law.moj.gov.tw/LawClass/LawAll.aspx?pcode=D0080226) | 現行 | `verified-original`（僅確認條文存在） | 法規背景 |

### 銀行現有做法

| ID | 清單 | 來源 | 年份 | 核對等級 | 用在哪 |
|---|---|---|---|---|---|
| `RS-18` | B01 | [新光銀行 2023 ESG Report](https://job.ocu.edu.tw/webfile/company_file/20250306153204.pdf)（4.3.6 節） | 2023 | `verified-original` | [bank-practices](bank-practices.md) |
| `RS-03` | B02 | [國泰世華 2023 永續報告書](https://job.ocu.edu.tw/webfile/company_file/20250306161542.pdf) | 2023 | `verified-original`（PDF 第 48 頁） | [bank-practices](bank-practices.md) |
| `RS-05` | B03 | [第一銀行臨櫃阻詐措施](https://www.firstbank.com.tw/sites/fcb/zh_TW/1565700283883) | 2023-10-30 | `verified-original`（網站擋自動讀取，內文由團隊從瀏覽器取得） | [bank-practices](bank-practices.md) |
| `RS-19` | B04 | [元大銀行公平待客／防詐說明](https://yuantabank.com.tw/bank/companyGovernance/principlesFairly/list6.do) | 現行頁面 | `verified-original` | [bank-practices](bank-practices.md) |
| `RS-20` | B05、C07 | [合作金庫：臨櫃關懷提問成效優異行員](https://www.tcfhc.com.tw/news/message/news/2024/049-1130805) | 2024-08-05 | `verified-original` | [bank-practices](bank-practices.md) |
| `RS-07` | B06 | [玉山銀行防範詐騙專區](https://www.esunbank.com/zh-tw/about/announcement/anti-fraud)；指定聯絡人新聞（[經濟日報](https://money.udn.com/money/story/5613/8829861)） | 現行／2025 | `verified-original` | [bank-practices](bank-practices.md) |
| `RS-08` | B07 | 玉山 × 台大防詐問卷新聞稿（[連結](https://www.esunbank.com/zh-tw/about/news-center/detail?id=62E3B7538EAE4571A3051C24682BD88F&p=) 已轉址，內文由團隊另外取得） | 2024-06-18 | `verified-original`（內文） | [bank-practices](bank-practices.md) |

### 警政案例與詐團規避話術

| ID | 清單 | 來源 | 年份 | 核對等級 | 用在哪 |
|---|---|---|---|---|---|
| `RS-02` | C10 | [113 年警政工作年報](https://www.npa.gov.tw/ch/app/data/doc?detailNo=1452952369716269056&module=wg062&type=s) | 2024 | `verified-original`（PDF 第 88 頁） | [bank-practices](bank-practices.md) |
| `RS-21` | C01 | [刑事局：假投資教戰「浴缸裝修費」](https://www.cib.npa.gov.tw/ch/app/news/view?id=1887&module=news&serno=7dbd32e0-df8f-4ab9-b1b5-1d667bce263d) | 2026-01-24 | `verified-original` | [evasion-scripts](evasion-scripts.md) |
| `RS-22` | C02 | [警廣：旗山分局關懷提領提問表](https://www.pbs.npa.gov.tw/ch/app/data/view?id=18740&module=wg183&serno=840feddc-cb09-45d4-8c86-c1dfcabf9ce1) | 2024-12-11 | `verified-original`（提問表附件未公開） | [evasion-scripts](evasion-scripts.md) |
| `RS-23` | C03 | [警廣：羅東分局「詐騙集團教戰民眾臨櫃提款常見用語」](https://www.pbs.npa.gov.tw/ch/app/data/view?id=18740&module=wg183&serno=a5513184-ee47-4dc9-9988-d7393ba76f4c) | 2024-05-10 | `verified-original` | [evasion-scripts](evasion-scripts.md) |
| `RS-24` | C04 | [刑事局：114 年上半年假檢警案件分析](https://www.moi.gov.tw/News_Content.aspx?n=2&s=330876) | 2025-08-16 | `verified-original` | [elder-and-fraud-evidence](elder-and-fraud-evidence.md) |
| `RS-25` | C05 | [「冷靜想想」反詐系列 10 集](https://shinhua.tainan.gov.tw/cl.aspx?n=46949) | — | `verified-original`（僅逐集摘要） | [evasion-scripts](evasion-scripts.md) |
| `RS-26` | C06 | [永和分局：行員關懷提問攔阻假親友](https://www.yonghe.police.ntpc.gov.tw/fp-401-93083-15.html) | 2022-03-10 | `verified-original` | [evasion-scripts](evasion-scripts.md) |
| `RS-27` | C09 | [警政署：反詐提問警民合作](https://www.npa.gov.tw/ch/app/data/view?id=2206&module=wg054&serno=9744cd90-a343-44d0-ab6d-4ebc77ca1b96) | 2023-06-12 | `verified-original` | [supervisory-findings](supervisory-findings.md) |

### 訓練

| ID | 清單 | 來源 | 核對等級 |
|---|---|---|---|
| `RS-04` | D01 | [金融業臨櫃阻詐宣導 E-Course](https://www.tabf.org.tw/CourseDetail.aspx?PID=653752) | `verified-original`（僅課程說明） |
| `RS-28` | D02 | [銀行公會 2026 分行櫃檯人員進階培訓](https://inspire.tabf.org.tw/course_detail.php?cid=13&id=5) | `verified-original`（僅課綱，含失智症個案） |

### 已失效

| ID | 來源 | 狀態 |
|---|---|---|
| `RS-06` | 汐止區農會信用部業務規章 | `dead-link`（原連結 404） |

長者心理與統計的學術來源列在 [elder-and-fraud-evidence.md](elder-and-fraud-evidence.md) 文末。

## 目前最重要的發現

1. **痛點有官方證據。** 金管會 2026 年把「臨櫃關懷提問措施落實情形」列為檢查重點（`RS-09`）。2025 下半年檢查查到銀行對同日大額匯入再領現的客戶，沒問出交易目的是否合理，改善作法直接指向 `RS-01` 範本（`RS-10`）。
2. **demo 的劇情有真實案例。** 羅東警分局記錄：詐騙集團教婦人跟行員說「錢是給女兒買房子的頭期款」，行員追問後發現收款人姓名和女兒不同才破案（`RS-23`）。這幾乎就是 demo 裡「外孫買房 → 收款人對不上」的情節。
3. **詐騙集團會事先教長輩怎麼應付行員**，而且有固定說詞：裝修、親友買房頭期款、親戚急用、匯給國外親友投資房地產（`RS-23`、`RS-21`、`RS-25`）。行員要辨識的不只是「異常交易」，還有「被教過的正常說詞」。見 [evasion-scripts](evasion-scripts.md)。
4. **SOP 基準已經存在。** 銀行公會範本（`RS-01`）是現行的固定問題，2014 年修正版（`RS-17`）。2015 年函釋另外要求，遇到非本人提領、金額或頻率異常、**交易過程保持手機通話**時也要關懷提問（`RS-14`）。
5. **銀行已經在教行員「話術」。** 國泰有話術教戰手冊（`RS-03`），新光把警政署的「常見規避理由與建議應答內容」發給分行（`RS-18`），第一銀行有提醒紙卡（`RS-05`），警政署要求行員「隨時準備 2 項以上的問題」（`RS-02`）。所以 pitch 不能說「銀行只有制式問句」。
6. **讓客戶自己讀案例有研究支持。** 玉山與台大的產學合作發現，客戶閱讀詐騙案例會產生自省意識，行員再關懷時更能幫客戶識別是否受騙（`RS-08`）。這支持 demo 裡「讓客戶看相似新聞」的設計。
7. **長者自尊是現有做法沒有處理的缺口。** 範本只寫「請委婉說明」，沒說怎麼委婉；研究顯示長者容易抗拒糾正、也怕丟臉（見 [elder-and-fraud-evidence](elder-and-fraud-evidence.md)）。

## 還缺的資料

| 缺口 | 建議找法 | 適合誰做 |
|---|---|---|
| 警政署「行員臨櫃關懷提問措施建議表」「遭詐民眾臨櫃匯款情境分析」全文（新光報告證實內含「常見規避理由與建議應答內容」，`RS-18`） | 問在銀行工作的親友；函詢警政署 | PM |
| 羅東分局宣導單、旗山分局提問表的附件 | 向分局索取 | PM |
| 國泰「高風險交易臨櫃話術」等手冊內容 | 非公開，訪談行員比較實際 | PM |
| 依交付方式（臨櫃／ATM／面交）拆分的長者被害統計 | 刑事局詐欺統計、165 打詐儀錶板 | PM |
| 65 歲以上網銀、行動支付使用率 | 數發部 114 年數位近用調查報告年齡分表 | PM |
| 行員實際遇到長者生氣、不願回答的情境 | 訪談 3–5 位櫃台行員 | PM |
