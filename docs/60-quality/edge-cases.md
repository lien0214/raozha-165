---
id: quality.edge-cases
title: 操作錯誤與例外情境（Edge cases）盤點
version: 0.1
status: draft
last_updated: 2026-12-02
source: 2026-12-02 讀程式碼盤點（branch feat/bank-app，commit 0cb5acc）；部分情境用 Session 直接跑過確認
audience: [engineering, qa]
tags: [edge-case, qa, robustness, state-machine]
related: [30-stories/teller.md, 30-stories/customer.md, 30-stories/platform.md, 30-stories/admin.md, 50-architecture/guided-care.md, 50-architecture/bank-app.md]
---

# 操作錯誤與例外情境盤點

不能假設行員、客戶、主管、165 專員都照流程操作。這份文件列出「做錯、做太快、順序不對、中途離開」時，**現在的程式實際會怎樣**。

- 「現在的行為」只寫讀程式碼或實際跑過看到的結果，附 `檔案:行號`。
- 狀態：**已處理**＝程式已經擋住或處理得合理；**部分**＝有處理但有缺口；**未處理**＝沒有處理；**不確定**＝沒辦法驗證。
- 風險：**高**＝會讓錢轉出去、繞過主管，或流程卡死沒有出口；**中**＝紀錄錯誤、要靠行員自己記得、流程繞路；**低**＝體驗不好、只在示範環境有影響。
- 路徑縮寫：`session.py`、`hub.py`、`calls.py`、`dispatch.py`、`mobile.py`、`asr.py`、`hold_rules.py` 都在 `apps/api/src/raozha_api/`；`TellerApp.tsx` 在 `apps/web/app/teller/`；`api.ts`、`call.ts`（web）在 `apps/web/lib/`；App 端在 `apps/bank-app/src/`。
- 標「實測」的項目是用 `Session` 直接跑過（不經資料庫），不是只讀程式碼。

## 行員操作

| 編號 | 情境 | 現在的行為 | 風險 | 建議處理 |
|---|---|---|---|---|
| E-01 | 連按兩次同一個按鈕（決定交易、核准提議、送覆核、推送、處置步驟） | **已處理**。第二次會被狀態檢查擋下：`teller_decide` 要 `not S.decision`（session.py:966）、核准／拒絕要 `status == "pending"`（session.py:889、917）、送覆核要 `not S.review`（session.py:987）、推送要客戶沒在看（session.py:936）、步驟要還沒做過（session.py:868）。畫面會跳一個「無法執行：…」的 toast（api.ts:101） | 低 | 第二次被擋時不要跳錯誤 toast，靜靜忽略就好 |
| E-02 | 還沒決定交易就按「直接結案」，選「安全結案」 | **未處理**（實測）。`teller_close` 只看結案結果：`safe` 會直接 `_settle("posted")`，交易入帳（session.py:1039-1041）。有疑點（例如收款帳戶是警示帳戶）也一樣入帳，而且 `_flag_risk` 不會留 72 小時標記（session.py:1059-1061）。結案草稿有疑點時預設是「無法判定」（session.py:1583-1585），但行員可以改。「直接結案」按鈕在服務中一直都在（TellerApp.tsx:1598） | 高 | `teller_close`：`doubts(S)` 不是空的時候，不能選 `safe`／`nc_done`，或要求寫理由、送主管覆核 |
| E-03 | 已經送主管覆核，主管還沒回就結案 | **未處理**（實測）。決定「仍要辦理」後畫面就出現「前往結案」（TellerApp.tsx:547-556）。這時交易還是 `pending`，結案選 `safe` 就入帳，等於繞過主管（session.py:1039-1041）。結案之後主管再按覆核會被 `session closed` 擋下（session.py:453-454），通知家人的請求也不會再送 | 高 | `teller_close`：`S.review == "pending"` 時不能結案；畫面的「前往結案」在覆核回來前先停用 |
| E-04 | 165 三方通話中就結案 | **部分**。允許結案，結案後會掛斷通話（hub.py:134-135 → calls.py:175-179）。結案結果可以選 `safe` 讓交易入帳（實測），165 的結果沒有記到 | 中 | 通話中（`S.call == "calling"`）結案先跳確認，或要求先記下 165 的結果 |
| E-05 | 行員按錯交易決定（例如本來要「暫緩」卻按到「撤回」） | **未處理**（實測）。`teller_decide` 只能按一次（session.py:966），撤回／暫緩會立刻 `_settle`（session.py:968-972），沒有改回的指令 | 中 | 決定前跳確認；或在結案前提供「改正決定」（只在交易還沒入帳時），並記錄改正的人和理由 |
| E-06 | 行員對 AI 打勾的「用途」「收款人」按「改回還不知道」 | **未處理**（實測）。`slot.reset` 之後馬上 `_react` → `_fill_slots`，只要 `S.purposes` 或 `_said_recipient` 還在，就立刻又打勾（session.py:853-854、741-744）。行員的修正沒有作用 | 中 | `slot.reset` 記下「行員否決的依據 turn_id」；`_fill_slots` 不再用同一句打勾，要有新的客戶回答才行 |
| E-07 | 行員誤按「已知道」，客戶之後說出矛盾的內容 | **部分**（實測）。這一項不會再打開（session.py:734-735），但新的疑點特徵還是會記（例如之後說「警察叫我轉到監管帳戶」會加上 `AUTHORITY_CLAIM`、`SAFE_ACCOUNT`）。用途類別改變會記「說法前後不一致」（session.py:613-614） | 低 | 行員標記的項目在客戶說法改變時顯示「客戶說法有變，要不要重問」 |
| E-08 | 一開始就按「資訊夠了」，什麼都沒問 | **未處理**（照設計允許）。剩下的項目全部記成不適用（session.py:856-863）。如果交易條件本身沒有疑點，就直接到「沒有發現疑點：依客戶意願辦理」（session.py:1264-1266、1278-1281） | 中 | 一題都沒問就按的話跳確認；結案理由自動寫上「行員略過 N 項資訊」 |
| E-09 | 行員拒絕「邀 165」的提議（按錯，或想晚一點再做） | **未處理**（實測）。`_propose` 只要同名工具出現過就不再提議（session.py:476-478），處置步驟也記成略過（session.py:770-771）。畫面沒有手動邀 165 的按鈕 | 中 | 處置步驟可以「改回未做」；提供手動「邀 165 加入」（電話）／「撥 165」（臨櫃） |
| E-10 | 電話服務時按「推送安全提醒給客戶」或推送案例 | **未處理**。`teller_push_safety`、`teller_show_case` 都沒有檢查通路（session.py:922-937）；按鈕在電話服務時也在（TellerApp.tsx:1591-1592）。推送後 `push.state = "sent"`，「現在做」卡在「等客戶看完畫面」（TellerApp.tsx:543），`_react` 也不再提議任何處置（session.py:782-783）。電話客戶沒有螢幕，只有櫃台客戶螢幕剛好開著才按得掉 | 高 | 這兩個指令加上 `_need(S.channel == "counter")`；電話服務時隱藏按鈕 |
| E-11 | 臨櫃推送畫面後，客戶一直不按「我看完了」，或客戶螢幕斷線 | **未處理**。只有 `customer_read` 能把推送結束（session.py:519-523），行員沒有收回推送的指令；推送期間不提議處置（session.py:782-783） | 中 | 新增 `teller_retract_push`（行員確認客戶看完／口頭說明過）；客戶螢幕斷線時提示行員 |
| E-12 | 行員說了禁用語「詐騙」 | **已處理**（只提醒）。記 `guidance.banned_word`、跳提醒、提示欄出現（session.py:596-598、1342-1344）。客戶畫面沒有逐字稿，不會看到 | 低 | 維持現狀 |
| E-13 | 行員頁面重新整理 | **已處理**。重新連線就收到完整畫面（hub.py:188-192；api.ts:104-106）；行員端通話連線斷了不會掛斷電話（calls.py:230）。結案表單打到一半的內容會不見（只在前端 state） | 低 | 結案表單草稿存在 localStorage |
| E-14 | 同一個櫃台開了兩個行員分頁 | **未處理**。兩個分頁都能下指令（hub.py:33），有 lock 所以不會壞掉狀態。電話服務時兩個分頁都會連 `/call` 送麥克風（calls.py:212-213、226），客戶會聽到兩路聲音，ASR 行員聲道也混在一起 | 中 | 一個櫃台只接受一條行員通話連線，第二條拒絕或接管；畫面顯示「另一個分頁正在使用」 |
| E-15 | 網路斷線時按按鈕 | **未處理**。`send` 只在連線是 OPEN 時送，否則直接丟掉，沒有提示（api.ts:116-118） | 低 | 斷線時停用按鈕或顯示「未送出」 |
| E-16 | 先按「請求主管覆核」，主管同意後，行員才選「客戶仍要辦理」 | **未處理**（實測）。因為 `S.review` 已經有值，不會再送覆核（session.py:974-976）。主管的同意發生在決定之前，所以沒有 `_settle`（session.py:1002-1006）。結案草稿是 `escalated`，交易被暫緩（session.py:1039-1040），跟主管的「依客戶意願辦理」相反，畫面卻顯示「主管同意依客戶意願辦理」 | 中 | `teller_decide("review")` 時，如果之前的覆核不是針對這個決定，就重新送覆核；或依 `review_result` 直接處理交易 |
| E-17 | 暫停錄音後忘了恢復 | **部分**。暫停後說的話不記、ASR 不送、錄音不存（session.py:533；asr.py:96-99）。行員畫面有錄音狀態，但沒有逾時提醒 | 低 | 暫停超過 N 分鐘提醒行員 |
| E-18 | 畫面上的「改為開案」／不開案原因 | **未處理**（目前不會出現）。前端送 `accept_case`、`decline_case`（TellerApp.tsx:295、1139），後端已經沒有這兩個指令，會回「unknown command」（session.py:450-452）。v3 同意後直接開案，所以按鈕通常不會出現 | 低 | 刪掉前端舊的按鈕 |
| E-19 | 臨櫃客戶螢幕沒開，服務停在「等待客戶同意」 | **未處理**。同意階段的畫面沒有結束或取消的按鈕（TellerApp.tsx:1533-1573），API 其實允許結案（session.py:1030-1037） | 中 | 同意階段也提供「取消服務」 |

## 客戶操作

| 編號 | 情境 | 現在的行為 | 風險 | 建議處理 |
|---|---|---|---|---|
| E-20 | 客戶連按「同意」 | **已處理**。第二次 `not asking consent`（session.py:495） | 低 | 維持現狀 |
| E-21 | 客戶誤按「不同意」 | **已處理**。行員可以「重新詢問客戶」（session.py:826-828；TellerApp.tsx:913） | 低 | 維持現狀 |
| E-22 | 客戶中途撤回錄音同意 | **未處理**。沒有 `consent.revoked`，行員只能暫停錄音（session.py:830-832）；恢復錄音不用重新同意。T-03「客戶中途撤回同意」的 scenario 沒有實作 | 中 | 新增 `teller_revoke_consent`：記 `consent.revoked`、停 ASR，之後只能用 `reask_consent` 再開 |
| E-23 | 客戶先說「一定要匯」，後來改口「不匯了」 | **已處理**（實測）。`decision.detected` 會更新成最新的說法（session.py:645-654），晚到的 LLM 結果不會蓋掉後來的話 | 低 | 維持現狀 |
| E-24 | 行員已經按了決定，客戶才改變心意 | **未處理**。決定只能按一次（session.py:966）。撤回之後客戶又要辦，只能結案再開一次服務 | 中 | 同 E-05：交易還沒入帳前可以改正決定 |
| E-25 | 客戶答非所問 | **部分**。行員照畫面發問後，客戶的下一句就被當成答案打勾（session.py:745-749）。右欄會顯示客戶原話，行員可以改回（但見 E-06）。已列在 guided-care.md「反省」第 1 點 | 中 | LLM 模式回答「這句話回答了哪一項」；規則模式只在答句包含相關特徵時才打勾 |
| E-26 | 客戶說否定句（「我知道警察不會叫人匯錢」） | **部分**。規則模式會算成自稱檢警；只有 hybrid 模式會用 LLM 撤回（session.py:677-684）。demo 預設是規則模式 | 中 | 規則加否定詞判斷；或疑點只在 LLM 確認後才顯示 |
| E-27 | 手機銀行：第一筆被暫停後，客戶（被詐團指示）再轉第二筆 | **未處理**。`submit_transfer` 不看有沒有暫停中的轉帳（mobile.py:145-197）；`hold_rules.evaluate` 也沒有這條規則（hold_rules.py:85-117）。第二筆沒中規則（例如換一個沒列管的帳戶、金額沒有比平常高很多）就直接轉出 | 高 | 新增規則 `PENDING_REVIEW`：同一位客戶有 `mobile_transfers.status = 'review'` 或進行中的電話服務 → 一律暫停 |
| E-28 | 第二筆也被暫停 | **未處理**。會再開一張待撥電話（mobile.py:166-179）。客戶在通話中時先不派，通話一結束就派給別的櫃台（dispatch.py:39）。電話服務只處理自己那一筆（session.py:1081），另一筆停在 review，要再打一通 | 中 | 同一位客戶的待撥電話合併成一張；電話服務的決定套用到這位客戶所有暫停中的轉帳 |
| E-29 | 客戶連按「確認轉帳」 | **部分**。按鈕在送出時停用（Transfer.tsx:67-70；ui.tsx:57），但後端沒有冪等鍵（mobile.py:152），手很快或網路重送時可能變成兩筆 | 低 | App 帶 `client_request_id`，後端同一個 id 只建一筆 |
| E-30 | App 送的操作訊號被改掉或不送（例如 `on_call` 永遠送 false） | **未處理**（示範環境）。訊號完全由 App 自己報（mobile.py:272-293），`ON_CALL_TRANSFER` 只看 `on_call`（hold_rules.py:88）。手機銀行 API 也沒有身分驗證，任何人都能替任一位客戶送轉帳 | 低 | 正式版要有登入與裝置綁定；訊號只當佐證，不當作放行的依據 |
| E-31 | 電話服務時，同一個櫃台的客戶螢幕（/customer）也開著 | **未處理**。`customer_consent` 不檢查通路（session.py:494-499），客戶螢幕在電話服務時也會顯示錄音同意（session.py:1701-1702）。實測：電話服務可以由客戶螢幕按同意，跳過行員念告知 | 中 | `customer_consent`、`customer_say`、`customer_read` 加 `_need(S.channel == "counter")`；電話服務時客戶螢幕顯示待機 |
| E-32 | 客戶端送來奇怪的情緒資料 | **已處理**。只留 `label`（最多 20 字）和 `score`（session.py:337-345），信心低於 0.7 不算（session.py:707-709） | 低 | 維持現狀 |

## 電話與通話

| 編號 | 情境 | 現在的行為 | 風險 | 建議處理 |
|---|---|---|---|---|
| E-33 | 客戶拒接 | **未處理**。App 送 `decline` → `end(call, "customer")`（calls.py:202-203），只有 toast「客戶掛斷了」（calls.py:171-173）。電話服務停在「等待同意」。只有接單時會響鈴一次（mobile.py:349），沒有重撥 | 高 | 新增 `teller_redial`（呼叫 `calls.ring`）；未接通時提供「暫緩交易＋排回撥」的結案 |
| E-34 | 客戶沒接（App 沒開、手機放著） | **未處理**。一直響、沒有逾時（calls.py:140-148）；App 之後打開還是會看到響鈴（calls.py:188） | 中 | 響鈴 45 秒沒接就自動結束，提示行員「未接通」 |
| E-35 | 接聽後 App 被關掉、或手機網路斷一下 | **未處理**。App 的連線一斷就 `end(call, "customer")`（calls.py:204-208）。App 1.5 秒後重連（call.ts:55-57），但通話已經結束，不會接回來 | 高 | `app_ws` 斷線後保留 20 秒「重新連線中」，同一位客戶重連就接回原通話 |
| E-36 | 行員按錯「掛斷」 | **未處理**。立刻結束通話（calls.py:227-228），沒有確認、不能重撥 | 中 | 掛斷前確認；同 E-33 提供重撥 |
| E-37 | 客戶問到一半掛斷 | **未處理**。電話服務還開著，只有 toast（calls.py:171-173）。guided-care.md「反省」第 5 點 | 中 | 通話結束時寫一個 session 事件 `call.ended`；「現在做」改成「客戶掛斷：暫緩交易＋排回撥」 |
| E-38 | 沒接通的電話服務要怎麼結束 | **未處理**（實測）。同意階段的畫面沒有結案按鈕（E-19）。行員只能按「客戶不同意」（紀錄是錯的），才看到結案選項（TellerApp.tsx:905-910）。這時沒有開案，可選的結果是 `nc_done`／`nc_hold`／`nc_sup`；選 `nc_done`（交易照常完成）會把被暫停的手機銀行轉帳**直接轉出**（session.py:1039-1041、1081） | 高 | 手機銀行交過來的服務（`txn.ref` 有值）沒接通時不能選 `nc_done`；新增「未接通」結果，交易維持暫停並排回撥 |
| E-39 | 通話中暫停錄音 | **已處理**。聲音照常轉送，ASR 不送、不存（asr.py:96-99；calls.py:376-380）。小問題：通話列顯示的是「問過客戶後，按同意才開始」（TellerApp.tsx 的 `ASR_LABEL.consent`），不是「錄音已暫停」 | 低 | 加一個 `paused` 狀態 |
| E-40 | 通話中 ASR 斷線 | **已處理**。通話照常，每 3 秒重試，第一次會提示行員（calls.py:391-403） | 低 | 維持現狀 |
| E-41 | 客戶不給 App 麥克風權限 | **部分**。App 顯示要去設定打開（call.ts:73-78），不送 `answer`，繼續響 | 低 | 響鈴逾時（E-34）一起處理 |
| E-42 | 通話中 api 重啟 | **未處理**。服務會從 events 還原（hub.py:50-60），但通話只在記憶體裡（calls.py:10），重啟後就沒了。待撥電話已經是 started，不會再派；也沒有重撥 | 中 | 同 E-33 提供重撥；服務還原時如果是電話通路，提示「通話已中斷」 |
| E-43 | 同一位客戶在兩支手機登入 | **部分**。只有接聽的那支能說話（calls.py:196），但另一支按掛斷也會結束通話（calls.py:202-203） | 低 | 只接受接聽那支手機的掛斷 |

## 派單

| 編號 | 情境 | 現在的行為 | 風險 | 建議處理 |
|---|---|---|---|---|
| E-44 | 兩個櫃台同時按「接單」 | **已處理**。`dispatcher.lock` 讓接單一次一個，第二個看到狀態不是 open 就回 409（mobile.py:361-362、328-329）；畫面顯示「沒接到」 | 低 | 維持現狀 |
| E-45 | 行員正在服務中還去接單 | **已處理**。服務中不顯示派單卡（TellerApp.tsx:1606）；硬送也會被 `hub.start` 擋下回 409（hub.py:95-96） | 低 | 維持現狀 |
| E-46 | 每個櫃台都按「略過」 | **未處理**。略過只對自己隱藏（dispatch.py:59-61），單一直開著，沒有逾時、沒有通知主管 | 中 | 待撥超過 N 分鐘或全部櫃台都略過時，通知主管 |
| E-47 | 接單時開服務成功，但寫 `phone_task.started` 失敗 | **未處理**。單還是 open，會再派給別的櫃台（mobile.py:340-348） | 低 | 兩筆寫進同一個 transaction，或先寫 started 再開服務 |
| E-48 | 客戶掛斷了但服務還沒結案，這位客戶還有另一張待撥電話 | **未處理**。派單只看「有沒有在通話」（dispatch.py:39），不看「有沒有開著的服務」，所以另一張會派給別的櫃台，兩位行員同時處理同一位客戶 | 中 | `offer_for` 也檢查這位客戶有沒有還沒結案的服務 |
| E-49 | 櫃台沒有行員在線 | **已處理**。沒有行員連線就不派（dispatch.py:29-30） | 低 | 維持現狀 |

## 165 席位

| 編號 | 情境 | 現在的行為 | 風險 | 建議處理 |
|---|---|---|---|---|
| E-50 | 行員按「邀 165 加入」時，客戶其實已經掛斷 | **未處理**。服務照樣寫 `call.started`（session.py:905-908），但 `invite_desk` 看到通話沒接通就直接 return（calls.py:236-238）。行員畫面顯示「165 專員在線上」（session.py:1271-1275），席位根本沒收到邀請 | 中 | `invite_desk` 回傳成功與否；失敗就寫 `call.cancelled`，「現在做」回到上一步 |
| E-51 | 165 席位一直沒人接 | **未處理**。一直是 inviting，沒有逾時、不能取消邀請（calls.py:239）。行員只能自己記一個 165 的結果（session.py:949-952），但其實沒有人說明 | 中 | 新增 `teller_cancel_165`；邀請 N 分鐘沒人接就提示 |
| E-52 | 165 專員加入後離開，還沒記結果 | **部分**。回到兩方通話（calls.py:297-307），行員可以自己記結果。但不能再邀一次：席位只有 `desk == "inviting"` 才能加入（calls.py:260），提議也不會再出現（E-09） | 中 | 專員離開但沒有結果時，允許行員再邀一次 |
| E-53 | 通話結束後專員才記結果 | **已處理**（可以接受）。只要服務的 `S.call` 還是 calling 就收（calls.py:264-266；session.py:958-961） | 低 | 維持現狀 |
| E-54 | 沒有加入這通的席位送出結果 | **未處理**。`result` 只看 counter 代號，不檢查這個席位是不是加入的那一個（calls.py:264），任何席位都能替任一個櫃台記結果 | 中 | `result` 只接受 `call.desk_ws is ws`，或曾經加入過的席位 |
| E-55 | 兩個席位同時按接聽 | **已處理**。第一個加入後 desk 變 joined，第二個不成功（calls.py:260）；但第二個席位沒有收到「已被接走」的回覆 | 低 | 回一個 `taken` 訊息 |
| E-56 | 結果記了兩次（席位和行員都記） | **已處理**。第二次是 `no call`（session.py:959），席位會收到錯誤（calls.py:267-268） | 低 | 錯誤文字改成「已經記過結果」 |
| E-57 | 席位頁面斷線 | **已處理**。自動當作離開（calls.py:270-273） | 低 | 維持現狀 |

## 主管

| 編號 | 情境 | 現在的行為 | 風險 | 建議處理 |
|---|---|---|---|---|
| E-58 | 行員結案後，主管才按覆核 | **未處理**（實測）。指令被 `session closed` 擋下（session.py:453-454），但主管畫面還是顯示待覆核（`supervisor_view` 只看 `S.review`，session.py:1718-1720）。等著主管核准的「通知指定聯絡人」永遠不會送出（session.py:998-1001） | 中 | `supervisor_view` 在 closed 時回 `pending: False`；配合 E-03 不讓行員在覆核中結案 |
| E-59 | 主管連按覆核 | **已處理**。第二次 `no review pending`（session.py:996） | 低 | 維持現狀 |
| E-60 | 主管核准「依客戶意願辦理」，但交易沒有帳務資料 | **未處理**（少見）。`_post` 丟 `no ledger`（session.py:1087-1089），但這時 `review.decided` 已經套用到記憶體裡的狀態；hub 丟掉新 events、不寫資料庫（hub.py:120-124），兩邊不一致 | 低 | 見 E-67 |
| E-61 | 解除跨通路風險標記 | **部分**。要寫理由（mobile.py:398-415），但沒有檢查是不是主管 | 低 | 正式版加角色檢查（A-07） |

## 系統故障

| 編號 | 情境 | 現在的行為 | 風險 | 建議處理 |
|---|---|---|---|---|
| E-62 | LLM 失敗 | **已處理**。退回規則，hybrid 也會解除「等 LLM」（hub.py:166-171） | 低 | 維持現狀 |
| E-63 | LLM 排隊太久（S-12） | **已處理**。超過 8 秒就放棄（apps/agent/src/raozha_agent/providers.py:185；agent.py:43） | 低 | 維持現狀 |
| E-64 | LLM 結果晚到（客戶已經說了新的話、或服務已經結案） | **已處理**。服務換人就丟（hub.py:173-174）；結案後被擋（session.py:453）；晚到的決定不蓋掉後來的（session.py:645-654）；過時的改寫提問不顯示（session.py:698-700） | 低 | 維持現狀 |
| E-65 | 臨櫃麥克風的 ASR 連不上 | **已處理**。瀏覽器收到「語音辨識服務沒有連線」（asr.py:122-123），行員和客戶都還能打字 | 低 | 維持現狀 |
| E-66 | api 重啟（沒有通話） | **已處理**。從 events 還原進行中的服務（hub.py:50-60；測試 `test_two_sockets_full_flow_and_restart`）。還在等的 LLM 工作會不見，不影響流程 | 低 | 維持現狀 |
| E-67 | 指令執行到一半出錯 | **未處理**。`emit` 每產生一個 event 就先改狀態（session.py:401-406）。`CommandError` 時 hub 丟掉新 events（hub.py:120-124），但記憶體裡的狀態已經改了；其他例外（例如 `StopIteration`）連丟都沒丟，events 會跟著下一個指令寫進資料庫 | 中 | `Session.command` 先在狀態的複本上執行，成功才換掉；或出錯時用 `replay` 重建狀態 |
| E-68 | 寫資料庫失敗 | **未處理**。狀態已經改了，events 沒寫進去（hub.py:128-132），例外會讓 WebSocket 斷掉。重啟之後狀態會倒退 | 中 | 寫入失敗就用資料庫裡的 events 重建這個櫃台的 session，並通知行員 |
| E-69 | 很久沒有動作（行員離開、客戶沉默） | **未處理**。服務、響鈴、165 邀請都沒有逾時；客戶沉默不會提示 | 低 | 只做提示，不自動結案（避免把交易誤放行） |
| E-70 | WebSocket 斷線重連（S-06） | **已處理**。重連後收到完整畫面（hub.py:188-192），不需要 last_sequence | 低 | 維持現狀 |
| E-71 | 服務結束後，ASR 的最後一句才回來 | **不確定**。`pump` 結束時最多等 10 秒（asr.py:101），定稿是用櫃台代號送指令（asr.py:83-92），不是用 session id。理論上可能送進同一個櫃台的下一個服務，但要在 10 秒內開新服務而且已經同意錄音；沒有實測 | 低 | 指令帶 session id，不符就丟 |

## 統計

共 71 項：高 7、中 28、低 36。

- 高：E-02、E-03、E-10、E-27、E-33、E-35、E-38
- 狀態：已處理 23、部分 10、未處理 37、不確定 1

## 最該先修的 10 項

依「風險 × 發生機率」排序。手機與網路斷線、長輩不接電話、行員按錯，在現場都很常見。

### 1. 沒接通的電話服務會把暫停的轉帳放行（E-38、E-33）

- 修法：`session.py` `teller_close`：`S.txn.get("ref")` 有值（手機銀行交過來的）而且沒有開案時，不接受 `nc_done`。新增結果 `unreached`（未接通）：交易維持 `held`，並排回撥。`TellerApp.tsx` 的 `VConsent` 加「客戶沒接／拒接」按鈕，不必先記「客戶不同意」。
- 加到 C-05 或 bank-app 相關 story：

```gherkin
Scenario: 客戶沒接電話，轉帳不能被放行
  Given 手機銀行轉帳被暫停，行員接單後客戶拒接
  When 行員結束這個電話服務
  Then 不得出現「交易照常完成」
  And 轉帳應維持暫停，並排定回撥
```

### 2. 有疑點時「直接結案」選安全結案會入帳（E-02）

- 修法：`session.py` `teller_close`：`doubts(S)` 不是空的時候，`outcome in ("safe", "nc_done")` 回 `CommandError("有疑點，不能安全結案")`；或改成一定要送主管覆核。`_flag_risk` 在有疑點時一律留 watch 標記。
- 加到 T-09：

```gherkin
Scenario: 有疑點不能直接安全結案
  Given 收款帳戶是警示帳戶，且客戶尚未決定
  When 行員選「安全結案」
  Then 系統應拒絕，並請行員選擇其他結果或送主管覆核
  And 交易不得入帳
```

### 3. 主管覆核中就能結案、繞過主管（E-03、E-58）

- 修法：`session.py` `teller_close` 加 `_need(S.review != "pending", "waiting for supervisor")`；`supervisor_view` 在 `S.phase == "closed"` 時回 `{"pending": False}`；`TellerApp.tsx` 覆核中停用「前往結案」。
- 加到 A-02：

```gherkin
Scenario: 主管覆核中不能結案
  Given 客戶仍要辦理，已送主管覆核
  When 主管尚未回覆
  Then 行員不得結案，交易不得入帳
```

### 4. App 網路斷一下，通話就永遠結束（E-35）

- 修法：`calls.py` `app_ws` 的 `finally`：不要立刻 `end`，把 call 標成 `reconnecting` 並等 20 秒；同一位客戶的 App 在這段時間重連，`app_ws` 開頭就把 `call.app` 換成新的連線、接回原通話。逾時才 `end(call, "network")`。
- 加到 bank-app 相關 story（電話通路）：

```gherkin
Scenario: 客戶手機短暫斷線
  Given 行員與客戶正在通話
  When 客戶 App 斷線 5 秒後重新連上
  Then 通話應接回，不需要重撥
  And 行員畫面在斷線期間顯示「客戶重新連線中」
```

### 5. 電話服務按「推送給客戶」會卡住（E-10）

- 修法：`session.py` `teller_push_safety`、`teller_show_case`、`teller_approve_tool`（`show_customer_case`／`show_customer_comparison`）加 `_need(S.channel == "counter")`；`TellerApp.tsx` 電話服務時隱藏「推送安全提醒給客戶」與案例推送。
- 加到 T-15：

```gherkin
Scenario: 電話服務不能推送到客戶螢幕
  Given 這是電話服務
  Then 行員畫面不得出現「推送給客戶」的按鈕
  And 後端收到推送指令應拒絕
```

### 6. 第一筆被暫停後，第二筆可能直接轉出（E-27、E-28）

- 修法：`hold_rules.py` `evaluate` 新增規則 `PENDING_REVIEW`：`mobile.submit_transfer` 先查這位客戶有沒有 `mobile_transfers.status = 'review'`（或進行中的電話服務），有就一律暫停，並且不再開新的待撥電話，併入原本那張。
- 加到 C-12：

```gherkin
Scenario: 已有轉帳在等確認時又轉一筆
  Given 客戶有一筆手機銀行轉帳正在等行員確認
  When 客戶再送出一筆轉帳給另一個帳戶
  Then 第二筆也應暫停
  And 不應建立第二張待撥電話，而是併入原本的那張
```

### 7. 拒接、掛斷、按錯掛斷之後沒辦法重撥（E-33、E-36、E-37、E-42）

- 修法：`session.py` 新增 `teller_redial`（電話通路、服務還沒結案）；`hub.command` 看到這個事件就呼叫 `calls.ring(code, …)`。`calls.end` 時寫一個 session 事件 `call.ended`（by），`instr` 看到客戶掛斷就把「現在做」改成「客戶掛斷：重撥，或暫緩交易＋排回撥」。
- 加到 guided-care 對應 story（T-15）：

```gherkin
Scenario: 客戶問到一半掛斷
  Given 電話服務進行中
  When 客戶掛斷
  Then 「現在做」應顯示「重撥」與「暫緩交易並排回撥」
  And 行員按「重撥」後客戶 App 應再次響鈴
```

### 8. 推送畫面後客戶不按「看完了」就卡住（E-11）

- 修法：`session.py` 新增 `teller_retract_push`：`push.state == "sent"` 時可以呼叫，記 `customer.prompt.retracted`（附「行員已口頭說明」），`apply` 把 `push.state` 改成 `retracted`，之後 `_react` 照常提議。
- 加到 T-08：

```gherkin
Scenario: 客戶沒有按「我看完了」
  Given 案例已推送到客戶螢幕
  When 行員確認客戶已看過並按「收回畫面」
  Then 客戶螢幕回到服務中
  And 行員可以繼續下一個處置步驟
```

### 9. 「改回還不知道」沒有作用（E-06）

- 修法：`session.py` `teller_slot(st="todo")` 的 `slot.reset` 帶上當時的依據 `turn_id`；`apply` 記在 `S.slot_veto[slot]`。`_fill_slots` 打勾前，排除 veto 的那一句以及更早的句子，只用之後新的客戶回答。
- 加到 T-15：

```gherkin
Scenario: 行員否決 AI 對某一項的判斷
  Given AI 依客戶說的「買房」把用途打勾
  When 行員按「改回還不知道」
  Then 用途應維持「還不知道」
  And 只有客戶之後的新回答才可以再打勾
```

### 10. 165 邀請失敗或沒人接，畫面卻顯示「專員在線上」（E-50、E-51、E-52）

- 修法：`calls.py` `invite_desk` 回傳成功與否；失敗時 hub 送 `teller_cancel_165`（新指令：`S.call == "calling"` 時記 `call.cancelled`，`apply` 把 `S.call` 清掉、`conference_165` 的 tool 改成可以再提議）。行員畫面在 `mode == "call"` 時多一個「取消邀請」。專員離開但沒有結果時，`desk` 狀態回到可以再邀。
- 加到 bank-app 相關 story（165 三方通話）：

```gherkin
Scenario: 165 席位沒有人接
  Given 行員已邀請 165 加入通話
  When 2 分鐘內沒有席位接聽
  Then 行員畫面應提示「165 尚未加入」並可取消邀請
  And 不得顯示「165 專員在線上」
```

## 沒有涵蓋的部分

- Twilio 真實電話（`telephony.py`）只看了入口，沒有逐項盤點。
- 前端在極端網路（封包延遲、亂序）下的表現沒有實測，只讀了重連邏輯。
- 權限（誰可以下哪個指令）在示範環境裡完全沒有檢查（任何人連上 WebSocket 都能用 teller／supervisor 角色），這是已知的示範限制，只在 E-30、E-54、E-61 提到。


## 修正紀錄（2026-12-02）

以下項目已修正，並有測試保護（`apps/api/tests/test_session.py`「操作錯誤與例外情境」、`test_mobile.py`）。對應的 BDD 情境在 [T-16](../30-stories/teller.md) 與 [C-12](../30-stories/customer.md)。

| 編號 | 修正 |
|---|---|
| E-67 | `Session.command`：出錯就換回原本的狀態、丟掉這次的事件 |
| E-02 | `teller_close`：有疑點不能選 `safe`／`nc_done`；結案畫面也不顯示 |
| E-03、E-58 | `teller_close`：覆核中不能結案；結案按鈕停用；`supervisor_view` 結案後不再待覆核 |
| E-16 | `teller_decide("review")`：主管已覆核就照主管決定處理交易 |
| E-06 | `slot.reset` 記下被否決的依據句；`_fill_slots` 不再用同一句打勾 |
| E-10、E-31 | 電話服務：推畫面指令拒絕、按鈕隱藏；客戶端同意／看完指令拒絕；櫃台螢幕待機 |
| E-11 | 新指令 `teller_retract_push`（「客戶已看完／收回畫面」） |
| E-38、E-33 | 新結果 `no_answer`（未接通，交易暫緩）；同意階段可直接結束；手機銀行暫停的轉帳不能 `nc_done` |
| E-27、E-28 | 新暫停規則 `PENDING_REVIEW`：還有暫停中的轉帳，後面的轉帳一律先暫停 |
| E-35 | `calls.app_ws`：接聽中斷線等 20 秒重連，接回原通話 |
| E-33、E-36、E-37、E-42 | `calls.redial` ＋ 行員通話列「重撥」 |
| E-50～52 | `invite_desk` 客戶不在通話中就提示；新指令 `teller_cancel_165` |
| E-18 | 刪掉前端舊的「改為開案」「不開案」 |

其餘「未處理」項目維持原狀，依風險排入後續。
