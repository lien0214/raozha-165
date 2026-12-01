---
id: scenarios.fictional-cases
title: 虛構詐騙案例庫（含插圖生成提示）
version: 0.1
status: draft
last_updated: 2026-12-02
source: apps/agent/scripts_build_cases.py 產生（不要手改，改腳本後重跑）
audience: [product, pitch, engineering]
tags: [cases, fictional, images]
related: [30-stories/platform.md, 50-architecture/guided-care.md]
---

# 虛構詐騙案例庫

共 46 則，全部虛構（S-13）：依 165 公開宣導的手法分類撰寫，沒有人名、具體地點、日期。沒有新聞語料時，相似案例檢索自動改用這份。每則的插圖可以用 `image_prompt` 貼進生圖工具產生，產生的圖放在 `apps/web/public/cases/<id>.png`。

## F-485b661a｜七旬婦接「地檢署」電話要解定存　行員陪同查證保住積蓄

- 類型：假冒檢警；通路：臨櫃；結果：攔下；特徵：AUTHORITY_CLAIM、SAFE_ACCOUNT、SECRECY_REQUEST、TD_TERMINATION

> 一位七十多歲的婦人到銀行，要把剛到期的定存解約，全部匯到一個個人帳戶。她說是「地檢署的書記官」打電話來，說她的帳戶被拿去洗錢，要先把錢放到「監管帳戶」保管。
> 行員依關懷提問詢問用途，婦人神情緊張，還說對方交代不能讓家人知道。行員沒有反駁，而是先請她坐下，陪她一起撥打 165。
> 165 專員說明，檢察官不會用電話辦案，也不會要民眾匯款到任何帳戶。婦人當場取消匯款，錢都還在。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly woman sitting at a bank counter with a kind teller, both looking at a desk phone on speaker, relief on her face.
```

## F-2ee202b3｜自稱警官要「清查帳戶」　老翁領現金前被行員攔下

- 類型：假冒檢警；通路：臨櫃；結果：攔下；特徵：AUTHORITY_CLAIM、CASH_HANDOVER、ON_CALL

> 一位八十歲的老先生到櫃台要提領大筆現金，說要交給「警察派來的專人」保管，等案子查清楚再還給他。
> 行員發現他一直看著手機，原來對方還在電話上指示。行員溫和地請他先掛掉電話，說明警察不會派人到家裡收錢。
> 老先生打給兒子確認後才發現被騙，決定不領了。行員也協助他通報。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly man at a bank counter holding a phone to his ear, a teller gently gesturing to put the phone down.
```

## F-62582919｜收到「法院公文」照片　婦人差點把房貸金匯出

- 類型：假冒檢警；通路：臨櫃；結果：攔下；特徵：AUTHORITY_CLAIM、URGENCY、FIRST_BENEFICIARY

> 一名婦人收到 LINE 傳來的「法院公文」照片，上面寫她涉及刑案、要繳保證金。對方說今天下午三點前不匯，帳戶就會被凍結。
> 她到銀行要匯款時，行員注意到收款人是個人名字，便問她這筆錢要做什麼用。婦人拿出手機給行員看「公文」。
> 行員陪她撥 165 查證，確認真正的法院不會用通訊軟體傳公文。婦人取消匯款。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a woman showing a smartphone with a blurred official-looking document to a bank teller, a wall clock in the background.
```

## F-9c73eac8｜手機銀行轉帳被暫停　行員回撥發現是假檢警

- 類型：假冒檢警；通路：電話；結果：攔下；特徵：AUTHORITY_CLAIM、SAFE_ACCOUNT、SECRECY_REQUEST、FIRST_BENEFICIARY

> 一位長輩用手機銀行要轉三十萬元給一個從沒往來過的帳戶，系統依規則先暫停，請行員打電話確認。
> 電話中，長輩說是「調查局」要他配合辦案，錢要先放到安全帳戶。行員一邊聽、一邊依序確認用途、是誰叫他匯、有沒有被交代保密。
> 了解完整經過後，行員說明調查局不會要民眾匯款，並建議他掛電話後打 165。長輩決定先不轉，錢一直都在帳戶裡。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly man at home on a video-call style phone screen with a calm bank staff member, a paused transfer screen icon.
```

## F-b10c227c｜被要求「每天回報行蹤」　獨居長輩靠鄰居發現異常

- 類型：假冒檢警；通路：臨櫃；結果：攔下；特徵：AUTHORITY_CLAIM、SECRECY_REQUEST、NOTE_SCRIPT、CASH_HANDOVER

> 一位獨居的阿嬤接到自稱警察的電話，說她涉案，要她每天回報行蹤，還要她把存款分批領出來。
> 鄰居發現她連續幾天都去不同的銀行，覺得奇怪，陪她到附近分行詢問。行員看到她帶著寫好帳號的紙條，提高警覺。
> 行員和鄰居一起陪她打 165，確認是詐騙。阿嬤之前領出的錢還沒交出去，及時保住。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly woman with a neighbor at a bank, holding a small handwritten note, a teller listening attentively.
```

## F-81663f87｜假冒戶政人員說身分被盜用　轉接「警官」再要求匯款

- 類型：假冒檢警；通路：ATM；結果：攔下；特徵：AUTHORITY_CLAIM、SAFE_ACCOUNT

> 一名男子接到電話，對方自稱戶政事務所人員，說他的身分證被盜用，接著把電話「轉接」給一位警官。
> 警官說他的帳戶涉及洗錢，要他把錢匯到指定帳戶「暫時監管」。男子到 ATM 要轉帳時，螢幕跳出防詐提醒。
> 他想起提醒內容，先打給家人，家人陪他打 165 確認後，他沒有轉帳。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a man standing at an ATM reading a large warning message on the screen, hesitating with his hand raised.
```

## F-392b49f7｜「老師」保證月賺兩成　婦人解約定存前被行員問出破綻

- 類型：假投資；通路：臨櫃；結果：攔下；特徵：HIGH_RETURN、ONLINE_ONLY、TD_TERMINATION、FIRST_BENEFICIARY

> 一位六十多歲的婦人加入網路上的投資群組，群組裡的「老師」每天報明牌，還說保證獲利、穩賺不賠。
> 她要解定存匯錢入金時，行員問她投資是誰介紹的、有沒有見過老師本人。婦人說都是在群組裡聊，沒有見過面。
> 行員說明正規投資不會保證獲利，也不會要求匯到個人帳戶。婦人決定先回家跟女兒討論。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a middle-aged woman at a bank counter showing a group chat with rising chart emojis, the teller asking a gentle question.
```

## F-fab19b2d｜投資平台顯示大賺卻領不出來　被要求再繳「保證金」

- 類型：假投資；通路：臨櫃；結果：攔下；特徵：HIGH_RETURN、URGENCY、COVER_STORY

> 一名退休教師在投資平台上看到帳面大賺，想把錢領出來時，客服說要先繳一筆「保證金」和稅金才能出金。
> 他到銀行要匯款，行員依序問他用途、收款人是誰、有沒有人催他今天一定要辦。他說客服說今天不繳，帳戶就會被凍結。
> 行員讓他看一則相似的案例，他自己發現情況一模一樣，決定不匯，並由行員協助通報。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a retired man looking at a tablet showing a bank-approved case story, his expression changing to realization.
```

## F-33b0ab79｜群組要求「不要跟銀行說是投資」　行員追問用途發現矛盾

- 類型：假投資；通路：臨櫃；結果：攔下；特徵：HIGH_RETURN、COVER_STORY、PRE_WARNED、SECRECY_REQUEST

> 一位長輩要匯一大筆錢，跟行員說是要「借給朋友周轉」。但再問下去，他說不出朋友的全名，也說不清楚朋友要做什麼。
> 行員溫和地再問一次這筆錢最後要給誰用，長輩才說其實是投資，群組裡的人交代不要跟銀行說是投資。
> 行員說明這是常見的話術，陪他打 165 確認。長輩取消匯款。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly man and a teller talking face to face, the teller listening with patience, a calm bank interior.
```

## F-5917904d｜手機銀行多次小額轉帳給新帳戶　電話確認後停損

- 類型：假投資；通路：電話；結果：攔下；特徵：HIGH_RETURN、ONLINE_ONLY、ON_CALL、FIRST_BENEFICIARY

> 一名婦人連續幾天用手機銀行轉帳給不同的新帳戶，金額越來越大。系統偵測到異常，暫停最後一筆並請行員回撥。
> 行員在電話裡先問用途，婦人說是投資「虛擬貨幣」，網路上的老師帶她操作，轉帳時老師還在電話上教她按。
> 行員說明轉帳時有人在電話上指示是常見的警訊，建議她先暫停。婦人同意，最後一筆沒有轉出。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a woman holding a smartphone showing several transfer icons, another phone call bubble in the background.
```

## F-b71d2bff｜看到名人推薦投資廣告　加入群組後被要求匯到私人帳戶

- 類型：假投資；通路：臨櫃；結果：攔下；特徵：HIGH_RETURN、ONLINE_ONLY、FIRST_BENEFICIARY

> 一位長輩在網路上看到冒用名人照片的投資廣告，點進去加入群組。群組裡有很多人分享獲利截圖。
> 他第一次匯款時，收款帳戶是個人名字。行員問他為什麼投資要匯到個人帳戶，他說老師說這樣比較快。
> 行員讓他看對照表：正規的投資不會匯到個人帳戶、不保證獲利。他決定先不匯。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly man looking at a laptop advertisement with a generic smiling figure silhouette and coins, skeptical teller beside.
```

## F-8029b2ea｜被騙後又遇「追回款項」詐騙　行員提醒二次受害

- 類型：假投資；通路：臨櫃；結果：攔下；特徵：COVER_STORY、ONLINE_ONLY、FIRST_BENEFICIARY

> 一名婦人之前投資被騙，最近有人自稱「律師事務所」，說可以幫她追回損失，但要先付手續費。
> 她到銀行要匯手續費時，行員問她怎麼知道這家律師事務所，她說是對方主動在網路上聯絡她。
> 行員說明這是常見的「二次詐騙」，真正的追償不會先要求匯款到個人帳戶。婦人取消匯款。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a worried woman at a bank counter, a teller showing a simple comparison card, warm lighting.
```

## F-d1436735｜網戀對象說包裹卡海關　婦人要匯「關稅」被攔下

- 類型：假交友；通路：臨櫃；結果：攔下；特徵：ONLINE_ONLY、COVER_STORY、FIRST_BENEFICIARY

> 一位寡居的婦人在交友軟體認識一位自稱在國外工作的男子，兩人每天聊天，但從沒見過面。
> 男子說寄了禮物給她，包裹卡在海關，要她先匯關稅。她到銀行匯款時，行員問她跟收款人是什麼關係。
> 婦人說收款人是「海關人員」。行員說明海關不會要求匯到個人帳戶，也問她有沒有跟對方見過面。婦人沉默後決定不匯。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly woman holding a phone with heart emojis in a chat, a teller kindly asking a question across the counter.
```

## F-88948afa｜網友說要來台灣結婚需要機票錢　長輩一週內匯了三次

- 類型：假交友；通路：臨櫃；結果：攔下；特徵：ONLINE_ONLY、COVER_STORY、FIRST_BENEFICIARY

> 一名六十多歲的男子在網路上認識一位「網友」，對方說要來台灣跟他結婚，但需要機票錢、簽證費。
> 他一週內第三次到銀行匯款時，行員發現收款人每次都不一樣。行員問他有沒有跟對方視訊或見過面，他說對方鏡頭壞了。
> 行員建議他先打給家人。兒子趕到銀行陪他打 165，確認是假交友詐騙。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a man in his sixties at a bank with his adult son arriving, the son putting a hand on his shoulder.
```

## F-b99dce37｜被要求「不要讓家人知道我們的事」　行員溫和追問保密原因

- 類型：假交友；通路：臨櫃；結果：攔下；特徵：ONLINE_ONLY、SECRECY_REQUEST、FAMILY_EMERGENCY

> 一位阿嬤要匯一筆錢給網路上認識的「朋友」，說對方生病住院需要醫藥費。
> 行員問她有沒有人交代不要跟家人說，阿嬤說對方說家人會反對他們交往，所以不要講。
> 行員沒有說教，只問她「為什麼不能讓家人知道呢」。阿嬤自己想了一下，決定回家先問女兒。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly woman thinking quietly at a bank counter, a teller waiting patiently with a gentle smile.
```

## F-2254744d｜手機銀行轉帳給「網友」　行員電話確認時客戶聽起來很害怕

- 類型：假交友；通路：電話；結果：攔下；特徵：ONLINE_ONLY、URGENCY、MULE_SIGNALS

> 一位長輩用手機銀行要轉一筆錢給網路上認識的人，系統因為收款帳戶被多位客戶轉入而暫停。
> 行員回撥時，長輩聲音很緊張，說對方說今天不轉就會出事。行員先安撫他：「錢現在都還在您的帳戶，很安全，我們慢慢來。」
> 情緒緩和後，行員再一項一項確認經過。長輩最後同意先不轉，並請家人陪同處理。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly man on the phone at home looking calmer, a soft speech bubble with a reassuring heart symbol.
```

## F-4cbc900a｜「猜猜我是誰」換新號碼借錢　阿公打回原號碼識破

- 類型：假親友借錢；通路：臨櫃；結果：攔下；特徵：NEW_PHONE、FAMILY_EMERGENCY、PAYEE_MISMATCH

> 一位阿公接到電話，對方叫他「阿公」，說自己是孫子，換了新號碼，最近急需一筆錢周轉。
> 阿公到銀行要匯款，行員問收款人是誰，阿公說是孫子。行員發現收款戶名跟阿公說的孫子名字不一樣。
> 行員請阿公用手機裡原本存的號碼打給孫子，孫子說根本沒有借錢。阿公取消匯款。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly grandfather calling on his own phone at a bank, smiling as he hears his real grandson's voice.
```

## F-a180c17e｜「兒子」說車禍要賠錢　母親要領現金交給「和解代表」

- 類型：假親友借錢；通路：臨櫃；結果：攔下；特徵：FAMILY_EMERGENCY、CASH_HANDOVER、URGENCY

> 一位母親接到電話，對方哭著說是她兒子，騎車撞到人，要馬上賠錢和解，還說會派「和解代表」來拿現金。
> 她到銀行要領大筆現金，行員問錢領出來要交給誰，她說是和解代表。行員請她先打給兒子本人確認。
> 兒子接起電話說他人好好的在上班。母親鬆了一口氣，沒有領錢。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a relieved mother at a bank holding a phone, a teller nearby, a cash envelope left untouched on the counter.
```

## F-f1056eb5｜假冒姪子說被扣在派出所　要姑姑匯保釋金

- 類型：假親友借錢；通路：臨櫃；結果：攔下；特徵：FAMILY_EMERGENCY、SECRECY_REQUEST、NEW_PHONE

> 一位婦人接到電話，對方說是她姪子，因為打架被扣在派出所，要她匯保釋金，還拜託她不要告訴其他家人。
> 行員問她怎麼確定是姪子，她說聲音有點像。行員說明台灣沒有用匯款交保釋金的做法，並建議她打給姪子原本的號碼。
> 姪子接起電話，說他根本沒事。婦人取消匯款。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a woman on the phone at a bank counter with a surprised but relieved face, a teller nodding.
```

## F-7d4a77d4｜用 AI 變聲假冒女兒求救　家人約定的「暗號」立了大功

- 類型：假親友借錢；通路：臨櫃；結果：攔下；特徵：FAMILY_EMERGENCY、URGENCY

> 一對老夫妻接到電話，聽起來就是女兒的聲音，說遇到麻煩急需用錢。他們差點就要去匯款。
> 老先生想起家裡約好的「暗號」，問對方暗號是什麼，對方答不出來就掛斷了。
> 他們到銀行詢問，行員稱讚他們的做法，並提醒現在有人會用技術模仿家人的聲音，家人之間約好暗號很有用。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly couple at home, one holding a phone, the other raising a finger as if remembering a secret word.
```

## F-71487c3c｜接到「誤設分期」電話　被引導到 ATM 操作「解除」

- 類型：假網購；通路：ATM；結果：攔下；特徵：ON_CALL、COVER_STORY、URGENCY

> 一名男子接到電話，說他網購時被誤設成分期付款，要他到 ATM 依照指示操作「解除設定」。
> 他在 ATM 前一邊講電話一邊按，螢幕跳出轉帳確認畫面。附近的銀行人員看到他在講電話又很慌張，上前關心。
> 銀行人員說明 ATM 沒有「解除分期」的功能，請他先掛電話。男子沒有完成轉帳。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a man at an ATM talking on the phone anxiously, a bank staff member approaching with a helpful gesture.
```

## F-abb70323｜網購賣家說要「驗證帳戶」　要求轉一塊錢後被盜刷

- 類型：假網購；通路：手機銀行；結果：受害；特徵：ONLINE_ONLY、COVER_STORY

> 一位婦人在網路上賣二手物品，買家說平台要她「驗證帳戶」，傳來一個連結要她輸入網銀帳號密碼。
> 她輸入後，帳戶被轉出一筆錢。她到銀行詢問時，行員協助她立刻凍結帳戶、變更密碼並通報。
> 行員提醒：任何要你輸入網銀密碼、驗證碼的連結都不要點。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a woman at a bank looking at a phone with a suspicious link symbol, a teller helping change a password.
```

## F-3b12e401｜假冒電商客服說訂單重複扣款　手機銀行操作被暫停

- 類型：假網購；通路：手機銀行；結果：攔下；特徵：ON_CALL、COVER_STORY、FIRST_BENEFICIARY

> 一名長輩接到自稱電商客服的電話，說訂單重複扣款，要他用手機銀行「退款驗證」。
> 他依照指示要轉帳時，因為轉帳時正在通話、收款帳戶又是新的，系統先暫停交易，請行員回撥。
> 行員說明退款不會要你轉帳出去，請他先掛斷客服電話。長輩沒有損失。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly man looking at a phone showing a paused transaction with a shield icon, relieved expression.
```

## F-2b3e9e5b｜中獎通知要先繳稅金　長輩匯款前打給女兒

- 類型：假中獎；通路：臨櫃；結果：攔下；特徵：URGENCY、COVER_STORY、FIRST_BENEFICIARY

> 一位阿嬤接到簡訊說她抽中大獎，要先繳「稅金」才能領獎。對方還說名額有限，今天要完成。
> 她到銀行匯款時，行員問她中的是什麼獎、怎麼參加的。阿嬤說她也不記得有參加。
> 行員建議她先打給女兒，女兒說這是常見的假中獎。阿嬤取消匯款。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly woman holding a phone with a gift box icon in a message, a teller handing her a desk phone to call family.
```

## F-79bf6eba｜包裹卡關要繳「通關費」　郵局人員發現收件人資料不對

- 類型：假中獎；通路：臨櫃；結果：攔下；特徵：COVER_STORY、FIRST_BENEFICIARY

> 一名男子收到通知，說有國際包裹卡在海關，要先繳通關費。對方給了一個個人帳戶。
> 他到郵局匯款時，郵局人員問他包裹是誰寄的、裡面是什麼，男子都說不出來。
> 郵局人員說明海關不會要求匯到個人帳戶，陪他查證後，男子沒有匯款。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a man at a post office counter with a parcel icon, a clerk explaining calmly.
```

## F-148cfecc｜急需用錢申辦貸款　「代辦」要求先付保證金

- 類型：假貸款；通路：臨櫃；結果：攔下；特徵：ONLINE_ONLY、COVER_STORY、FIRST_BENEFICIARY

> 一名中年男子急需用錢，在網路上找到「低利貸款代辦」。對方說要先付保證金、手續費，才能撥款。
> 他到銀行匯款時，行員問他貸款是哪一家公司、有沒有合約。他說都是透過通訊軟體聯絡。
> 行員說明正規貸款不會要求先付錢，並介紹銀行自己的貸款諮詢。男子取消匯款。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a middle-aged man at a bank desk with a teller showing a simple brochure, calm and helpful scene.
```

## F-3b0720fd｜代辦要求提供存摺和提款卡「美化帳戶」　差點成為人頭帳戶

- 類型：假貸款；通路：臨櫃；結果：攔下；特徵：COVER_STORY、ONLINE_ONLY

> 一位年輕人想辦貸款，代辦說要「美化金流」，要他把存摺、提款卡寄過去。
> 他到銀行詢問時，行員說明把帳戶交給別人使用，可能被拿去當詐騙的人頭帳戶，自己也會有法律責任。
> 年輕人決定不寄出，行員也提醒他提高警覺。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a young person at a bank holding a bank book and card, a teller shaking head gently with a caution symbol.
```

## F-ade0bcc8｜高薪工作要先提供帳戶「領薪水」　帳戶被拿去收贓款

- 類型：假求職；通路：臨櫃；結果：受害；特徵：ONLINE_ONLY、COVER_STORY、MULE_SIGNALS

> 一名大學生在網路上找到「在家工作、日領高薪」的工作，對方要他提供帳戶，說要匯薪水進去。
> 沒多久，他的帳戶有很多陌生人匯錢進來，又被要求轉出去。銀行發現異常，請他到分行說明。
> 行員說明他的帳戶已被當成收受詐騙款項的帳戶，協助他報案、凍結帳戶。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a young student at a bank looking worried at many incoming transfer arrows on a screen, teller explaining.
```

## F-c5506cfb｜自稱銀行客服說帳戶異常　要客戶把錢轉到「安全帳戶」

- 類型：假冒銀行；通路：臨櫃；結果：攔下；特徵：SAFE_ACCOUNT、COVER_STORY、URGENCY

> 一位長輩接到自稱銀行客服的電話，說他的帳戶被盜用，要他把錢轉到銀行的「安全帳戶」保護。
> 他到分行要轉帳，行員問他是誰打來的、電話號碼是多少。長輩說是銀行客服。
> 行員說明銀行不會打電話要客戶轉帳到其他帳戶，所謂安全帳戶是詐騙的說法。長輩取消轉帳。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly man at a real bank counter comparing a phone call memory bubble with the teller's explanation.
```

## F-8c8a91c4｜收到「帳戶即將停用」簡訊　點連結輸入資料被盜用

- 類型：假冒銀行；通路：手機銀行；結果：受害；特徵：COVER_STORY、URGENCY

> 一名婦人收到簡訊說她的帳戶即將停用，要點連結更新資料。她點進去，輸入了網銀帳號、密碼和驗證碼。
> 隔天她發現帳戶被轉出一筆錢，趕緊到銀行。行員協助她止付、變更密碼並報案。
> 行員提醒：銀行不會用簡訊連結要你輸入密碼或驗證碼。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a woman at a bank counter, a teller helping her secure her account, a broken chain link icon on a phone.
```

## F-15449efc｜假冒健保局說健保卡被盜用　轉接「檢察官」要求監管

- 類型：假冒機關；通路：臨櫃；結果：攔下；特徵：AUTHORITY_CLAIM、CASH_HANDOVER、COVER_STORY

> 一位阿公接到電話，說他的健保卡被盜用、在外地有醫療紀錄，接著電話被轉給「檢察官」。
> 檢察官說要他把存款領出來，交給專人保管。阿公到銀行要領錢時，行員依序問用途、誰叫他領、錢要交給誰。
> 問完後，行員發現每一項都是假檢警的典型說法，陪他打 165。阿公沒有領錢。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly man at a bank with a health card icon floating nearby, a teller checking a checklist on screen.
```

## F-b7df910e｜假冒稅務人員說有欠稅　要求今天匯款否則限制出境

- 類型：假冒機關；通路：臨櫃；結果：攔下；特徵：AUTHORITY_CLAIM、URGENCY、FIRST_BENEFICIARY

> 一名男子接到電話，說他有欠稅，今天不繳就會被限制出境，要他匯款到指定帳戶。
> 他到銀行匯款時，行員問他稅單在哪裡、是誰通知的。男子說只有電話通知，沒有紙本。
> 行員說明稅務機關會寄紙本通知，也不會要求匯到個人帳戶。男子取消匯款並撥 165 確認。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a man at a bank counter thinking, a teller pointing to an icon of a paper letter versus a phone, simple comparison.
```

## F-2e7d7ad6｜客戶說「行員一定會說你被騙」　行員改用提問讓客戶自己發現

- 類型：假冒檢警；通路：臨櫃；結果：攔下；特徵：PRE_WARNED、AUTHORITY_CLAIM、SAFE_ACCOUNT

> 一位婦人要匯一大筆錢，一開始就說：「對方說你們銀行一定會說我被騙，叫我不要理你們。」
> 行員沒有急著反駁，而是用提問：「您覺得對方為什麼要先跟您說這個呢？」婦人想了一下，開始覺得奇怪。
> 行員再讓她看一則相似案例。婦人看完後說「跟我遇到的一模一樣」，決定不匯。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a woman at a bank counter pausing thoughtfully, a teller asking a gentle question, a case story card on the counter.
```

## F-8d0048c1｜客戶堅持要辦還覺得被懷疑　行員說明例行流程後慢慢問完

- 類型：假冒檢警；通路：臨櫃；結果：攔下；特徵：AUTHORITY_CLAIM、SAFE_ACCOUNT、URGENCY

> 一位老先生要匯款，行員一開口詢問，他就不耐煩地說：「我自己的錢，為什麼要問這麼多？是不是懷疑我？」
> 行員先說明：「這是每位客戶都會走的例行流程，最近這類案件很多，不是針對您。」老先生的態度緩和下來。
> 行員把問題一項一項問完，發現他是被假檢警要求匯到監管帳戶。陪他查證後，老先生取消匯款。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an initially irritated elderly man softening as a teller explains calmly, gentle body language.
```

## F-249fe821｜長輩發現被騙後很自責　行員陪伴並協助聯絡家人

- 類型：假冒檢警；通路：臨櫃；結果：攔下；特徵：AUTHORITY_CLAIM、SECRECY_REQUEST

> 一位阿嬤在查證後發現自己差點被騙，一直說：「我怎麼這麼笨。」
> 行員沒有多說道理，只告訴她：「這不是您的錯，他們真的很專業，您願意停下來確認已經很棒了。」
> 行員問她要不要打給家人，陪她等家人來接她回家。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a teller comforting an elderly woman at a bank, offering a cup of water, warm and caring atmosphere.
```

## F-8421e476｜電話關懷時邀 165 專員加入三方通話　長輩聽完決定撤回

- 類型：假冒檢警；通路：電話；結果：攔下；特徵：AUTHORITY_CLAIM、SECRECY_REQUEST、SAFE_ACCOUNT

> 一位長輩的手機銀行轉帳被暫停，行員回撥確認。長輩說是「警察」要他配合辦案，而且很相信對方。
> 行員先把資訊問清楚，再念一則相似案例給他聽，但長輩還是半信半疑，也不想讓家人知道。
> 行員邀請 165 專員加入通話，專員說明真正的警察不會要民眾匯款。長輩聽完後決定撤回轉帳。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a three-way phone call illustration: an elderly man, a bank staff member, and a helpline officer, connected by soft lines.
```

## F-15ec0338｜客戶答應回家問家人　隔天跟兒子一起來取消

- 類型：假投資；通路：臨櫃；結果：攔下；特徵：HIGH_RETURN、TD_TERMINATION、ONLINE_ONLY

> 一位婦人要解定存投資「保證獲利」的專案，行員問完後發現多項疑點，但婦人還是想辦。
> 行員尊重她的決定，請主管覆核，並建議先回家跟家人討論，交易暫緩。
> 隔天婦人和兒子一起來，兒子查過後確認是假投資，婦人取消交易。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a woman returning to a bank with her adult son, both smiling at the teller, a calendar showing next day.
```

## F-eccdd90c｜收款人不是客戶說的孫子　行員比對戶名發現問題

- 類型：假親友借錢；通路：臨櫃；結果：攔下；特徵：PAYEE_MISMATCH、FAMILY_EMERGENCY、COVER_STORY

> 一位阿公要匯錢「給孫子繳學費」。行員在確認收款人時，發現戶名跟阿公說的孫子不一樣。
> 行員溫和地問：「這個帳戶是誰的名字呢？」阿公說孫子說用朋友的帳戶比較方便。
> 行員請阿公打孫子原本的號碼，孫子說沒有要學費。阿公取消匯款。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a teller pointing to a name mismatch icon on a screen while an elderly man looks closer, calm scene.
```

## F-95fcb3e9｜客戶帶著寫好的帳號紙條　行員注意到後放慢節奏

- 類型：假投資；通路：臨櫃；結果：攔下；特徵：NOTE_SCRIPT、HIGH_RETURN、SECRECY_REQUEST

> 一位長輩到櫃台時，手上拿著一張寫好收款帳號和金額的紙條，說是「朋友」幫他寫的。
> 行員注意到這個細節，放慢說話節奏，一項一項問：這筆錢要做什麼、是誰叫他匯、有沒有被交代不能說。
> 問到最後，長輩說是投資群組的助理要他照紙條辦。行員陪他查證，長輩決定不匯。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly man handing a small handwritten note to a teller, the teller looking at it carefully.
```

## F-5d58794c｜客戶沒聽懂行員的提醒　行員換簡單的說法再說一次

- 類型：假冒檢警；通路：臨櫃；結果：攔下；特徵：AUTHORITY_CLAIM、SAFE_ACCOUNT

> 一位八十多歲的阿嬤，行員說明「監管帳戶是詐騙用語」時，阿嬤一臉疑惑地問：「什麼意思？」
> 行員換了簡單的說法：「警察不會叫人把錢匯給他，只要有人這樣說，就要停下來。」
> 阿嬤聽懂後點頭，說要先打給兒子。行員陪她撥電話，確認後阿嬤沒有匯款。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a teller explaining with simple hand gestures to a very elderly woman who nods in understanding.
```

## F-7a113716｜轉帳時一直切到通訊軟體複製帳號　系統暫停後行員確認

- 類型：假投資；通路：手機銀行；結果：攔下；特徵：HIGH_RETURN、ON_CALL、ONLINE_ONLY

> 一名婦人用手機銀行轉帳時，收款帳號是從通訊軟體複製貼上的，在確認頁也停了很久，同時還在講電話。
> 系統依規則暫停交易，請行員回撥。行員問她轉帳時是不是有人在電話上教她操作，她說是投資老師。
> 行員說明這是常見的手法，婦人同意先不轉，並請家人陪同了解。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a woman holding a phone showing a copy-paste icon and a paused transfer, another phone call bubble.
```

## F-5864eafc｜被騙走一百五十萬　老翁事後才發現對方是假警察

- 類型：假冒檢警；通路：臨櫃；結果：受害；特徵：AUTHORITY_CLAIM、CASH_HANDOVER、TD_TERMINATION

> 一位老先生被自稱警察的人以「洗錢案」恐嚇，分三次把定存解約後交給「專人」。
> 直到家人發現存款大幅減少，才知道被騙。報案後，警方說這是常見的假檢警手法。
> 家人事後提醒：只要有人說是警察、檢察官要你交錢或匯款，一定是詐騙。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an elderly man at home with his family looking concerned at a bank book, muted colors, empathetic tone.
```

## F-152bd954｜投入退休金的婦人血本無歸　家人建議約定轉帳上限

- 類型：假投資；通路：臨櫃；結果：受害；特徵：HIGH_RETURN、ONLINE_ONLY

> 一位婦人在網路投資平台陸續投入退休金，帳面顯示大賺，但始終領不出來，最後平台關閉。
> 家人協助報案後，也到銀行詢問如何預防。行員建議設定轉帳上限、登記指定聯絡人。
> 銀行在客戶有異常大額交易時，可以通知指定聯絡人，讓家人一起關心。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: an older woman and her daughter at a bank desk filling in a trusted-contact form with a teller.
```

## F-b6a03350｜網戀半年匯出積蓄　事後才知道照片是別人的

- 類型：假交友；通路：手機銀行；結果：受害；特徵：ONLINE_ONLY、COVER_STORY

> 一名男子在網路上認識一位「女友」，半年內以各種理由匯出了大部分積蓄。
> 後來朋友幫他用圖片搜尋，發現女友的照片是從別人的社群盜用的。
> 他到銀行和警局處理時，行員提醒：沒見過面、一直要錢的網友，要特別小心。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a man looking at a phone with a profile photo icon being revealed as a mask, friend beside him, gentle tone.
```

## F-00558785｜家人登記為指定聯絡人　客戶堅持匯款時銀行通知家人

- 類型：假冒檢警；通路：臨櫃；結果：攔下；特徵：AUTHORITY_CLAIM、SAFE_ACCOUNT、URGENCY

> 一位長輩被假檢警要求匯款，行員問完、讓他看案例、建議問家人，他都堅持要辦。
> 行員請主管覆核。長輩之前登記女兒為指定聯絡人，經同意後，銀行通知了女兒。
> 女兒趕到分行陪伴，長輩才願意停下來，交易暫緩。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a daughter rushing into a bank to sit beside her elderly father, a supervisor and teller nearby.
```

## F-b17678dd｜假冒電信公司說門號被盜辦　再轉接假警察

- 類型：假冒機關；通路：手機銀行；結果：攔下；特徵：AUTHORITY_CLAIM、SAFE_ACCOUNT、MULE_SIGNALS

> 一名婦人接到自稱電信公司的電話，說她的身分被盜辦門號，接著轉接給「警察」做筆錄。
> 警察說她的帳戶涉案，要她把錢轉到監管帳戶。她用手機銀行轉帳時，因收款帳戶已被列管而被暫停。
> 行員回撥說明收款帳戶已被通報異常，婦人才意識到被騙，沒有任何損失。

插圖 prompt：

```text
Warm flat vector illustration, soft muted palette (cream, deep red accents, navy), gentle and reassuring mood, Taiwanese everyday setting, simple shapes, no text, no letters, no logos, no brand names, no real-person likeness. Scene: a woman holding a phone showing a blocked-account shield, relief on her face, warm home setting.
```
