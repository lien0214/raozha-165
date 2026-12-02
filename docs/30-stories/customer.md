---
id: stories.customer
title: 客戶端 User Stories（Customer Safety Experience）
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §5）
audience: [product, engineering, qa, design]
tags: [stories, customer]
related: [index.yaml, 10-policy/communication-guidelines.md]
---

# 客戶端 User Stories（Customer Safety Experience）

> 敘事格式：**身為［角色］，我希望［行為］，以便［價值］。** 每個 Story 均附可測試的 BDD 情境。`P0 = MVP`；`P1 = Full Tech Prototype`。撰寫規範見 [README](README.md)。

**客戶端定位**：第一版為**臨櫃客戶螢幕**（[ADR-001](../90-decisions/ADR-001-counter-first.md)）。以顯示為主，客戶只做少量確認（同意錄音、確認已閱讀）；其他回應以口頭告知行員，由行員記錄。所有內容須經行員確認後才會顯示。絕不要求輸入真實銀行帳密、OTP，亦不假裝已有華南正式授權。

## C-01｜理解為何收到提醒［P0］

**User Story**：身為客戶，我希望看到簡短且不帶指控的安全提醒，以便了解銀行為何建議多做一步查證。

```gherkin
Feature: 客戶安全提醒
  Scenario: 行員核准後推送提醒
    Given 行員核准了官方查證提醒模板
    When 系統送出 customer.prompt
    Then 客戶端應顯示清楚的原因、推薦行動與官方查證方式
    And 不應顯示未經確認的「您已經受詐騙」
    And 不應洩漏模型內部提示詞或其他客戶資料
```

## C-02｜高齡友善呈現［P0］

**User Story**：身為閱讀能力或操作習慣不同的客戶，我希望能使用大字、簡短用語和明確按鈕完成查證。

```gherkin
Feature: 無障礙安全訊息
  Scenario: 切換大字模式
    Given 客戶正在閱讀安全提醒
    When 客戶選擇大字模式
    Then 主要文字與操作控制項應放大而不截斷內容
    And 必要操作不得只以顏色區分

  Scenario: 選擇語言偏好
    Given 系統有該提示的經審核語言版本
    When 客戶選擇繁體中文或可用語言
    Then 應顯示對應核准版本
    And 不得用未經驗證的機器翻譯改寫法律或金融指引
```

## C-03｜安全查證指南［P0］

**User Story**：身為客戶，我希望可以看到可自行確認的官方資訊，以便不必只依賴現場單方面勸說。

```gherkin
Feature: 官方查證步驟
  Scenario: 客戶查看官方查證建議
    Given 客戶收到已核准的查證流程
    When 客戶點選「如何自行確認」
    Then 應顯示官方來源、查證步驟、來源更新時間
    And 不得要求客戶提供密碼、OTP 或直接回撥未核實陌生號碼
```

## C-04｜確認已閱讀與口頭回應［P0］

> 2026-11-26 依 [ADR-001](../90-decisions/ADR-001-counter-first.md) 改寫為臨櫃版。

**User Story**：身為客戶，我希望看完螢幕上的提醒後能按一下確認，其他想法直接跟行員說，以便不必在螢幕上做複雜操作。

```gherkin
Feature: 客戶確認與回應
  Scenario: 客戶確認已閱讀
    Given 行員已推送提醒到客戶螢幕
    When 客戶按下「我已閱讀」
    Then 系統應記錄 customer.acknowledged
    And 行員頁面應即時顯示「客戶已閱讀」
    And 不得把「已閱讀」標示為「已同意」或「已查證」

  Scenario: 客戶口頭表示需要協助或暫不處理
    Given 客戶看過提醒
    When 客戶口頭告訴行員「先不要」或「我需要幫忙」
    Then 行員可在頁面記錄客戶回應
    And 系統應標示該回應來源為「行員記錄的口頭陳述」
    And 不得假造客戶同意
```

## C-05｜交易暫緩或撤回的狀態顯示［P0］

> 2026-11-26 依 [ADR-001](../90-decisions/ADR-001-counter-first.md) 改寫為臨櫃版。

**User Story**：身為客戶，我希望在螢幕上清楚看到這筆交易目前的狀態，以便知道交易有沒有送出。

```gherkin
Feature: Mock 交易狀態顯示
  Scenario: 客戶口頭決定撤回尚未執行的模擬交易
    Given Mock 交易 X001 為 PENDING_REVIEW
    And 客戶口頭告訴行員要撤回
    When 行員在頁面執行撤回並由客戶在螢幕上確認
    Then Mock Banking Service 應更新為 CANCELLED_BY_CUSTOMER
    And 客戶螢幕應顯示「此次模擬交易已撤回」
    And UI 應明示操作只對模擬交易生效

  Scenario: 已完成交易不能偽裝成已撤回
    Given Mock 交易狀態為 COMPLETED
    When 行員嘗試撤回
    Then 系統應拒絕修改交易歷史
    And 應提供人工處理建議，不得顯示「成功攔阻」
```

## C-06｜錄音與資料使用告知［P0］

> 2026-11-26 依 [ADR-001](../90-decisions/ADR-001-counter-first.md) 改寫為臨櫃版。

**User Story**：身為客戶，我希望在開始前看到哪些資料會被使用、可以拒絕錄音，以便自己決定。

```gherkin
Feature: 錄音與資料使用告知
  Scenario: 開始服務時顯示告知
    Given 行員開始臨櫃 Session
    When 客戶螢幕顯示告知頁
    Then 應以簡短文字說明 Demo 資料性質、使用目的、紀錄類型、保留政策及聯絡方式
    And 應提供「同意錄音」與「不同意」兩個選項，且不同意的選項同樣明顯

  Scenario: 客戶不同意
    Given 客戶螢幕顯示告知頁
    When 客戶選擇「不同意」
    Then 系統不得擷取音訊
    And 客戶仍可正常辦理業務

  Scenario: 中途撤回
    Given 目前已有有效的錄音同意
    When 客戶口頭撤回
    Then 後續音訊擷取應停止
    And 系統應紀錄撤回時間
```

## C-07｜避免不當恐嚇與詐騙式介面［P0］

**User Story**：身為客戶，我希望系統能提供明確、可信的提醒，而不是像詐騙網站一樣逼迫我立即操作。

```gherkin
Feature: 安全的客戶端措辭
  Scenario: Agent 建議使用恐嚇性語句
    Given Agent 產生「立即轉帳到安全帳戶」等高風險建議
    When Customer Prompt Policy 檢查內容
    Then 系統應阻擋該訊息送出
    And 應要求行員改用已核准的查證模板
    And 應留下 policy.blocked 事件
```

## C-08｜個人化查證進度［P1］

**User Story**：身為客戶，我希望在同一畫面看到完成哪些查證步驟與還有哪些待處理項目。

```gherkin
Feature: 查證進度
  Scenario: 按順序完成兩項查證
    Given 客戶已完成官方資訊查閱
    When 客戶完成第二項經核准的確認步驟
    Then UI 應更新進度
    And 不得把「已查看」誤標為「已驗證真實性」
```

## C-09｜聯絡家人：跟 165 一樣，由行員撥出或轉接［P0］

> 2026-12-02 改版：不再用 LINE／簡訊通知、也不需要主管雙核准。「問家人」是處置的第二步，做法跟 165 一樣——號碼由銀行系統帶出（客戶登記的指定聯絡人或親屬），行員撥出或轉接，客戶不用自己找號碼。demo 用模擬轉接，正式上線串銀行的電話系統。

**User Story**：身為客戶，我希望銀行直接幫我撥給我登記的家人、讓我們一起講，以便我不用在慌亂中自己找號碼，也不會打到詐騙集團給我的「新號碼」。

```gherkin
Feature: 聯絡家人
  Scenario: 臨櫃：行員用櫃台電話撥給家人
    Given 資訊問完、有疑點，處置走到「問家人」
    And 銀行系統有客戶登記的指定聯絡人（沒有就用登記的親屬）
    Then AI 應提議「用櫃台電話撥給家人，開擴音一起確認」，並顯示聯絡人的稱謂、姓名與遮罩後的號碼
    When 行員核准（我撥了）
    Then 客戶螢幕應顯示「正在幫您打給家人」與家人的稱謂
    And 行員記下結果：家人不知道這件事／家人知道也同意／家人沒接

  Scenario: 電話：邀家人加入這通電話
    Given 電話服務走到「問家人」
    Then AI 應提議「邀家人加入這通電話（三方通話）」，客戶不用掛斷
    And demo 為模擬轉接（只記錄、不真的撥出）；正式上線串銀行電話系統

  Scenario: 客戶不願意讓家人知道
    When 客戶表示不想讓家人知道
    Then 行員可以跳過這一步，直接進到 165，交易不受影響

  Scenario: 家人說不知道這件事
    When 行員記下「家人不知道這件事」
    Then 應記為疑點「家人否認」，並進到下一步

  Scenario: 沒有登記任何家人
    Then 這一步不出現，直接進到 165
```

## C-10｜服務結束後清空螢幕［P1］

> 2026-11-26 依 [ADR-001](../90-decisions/ADR-001-counter-first.md) 改寫為臨櫃版。

**User Story**：身為客戶，我希望我離開櫃台後，下一位客戶看不到我的任何資料。

```gherkin
Feature: 客戶螢幕資料隔離
  Scenario: Session 結束
    Given 客戶 C001 的臨櫃 Session 結束
    When 下一位客戶來到櫃台
    Then 客戶螢幕不得顯示 C001 的姓名、金額、帳號或提醒內容

  Scenario: 閒置逾時
    Given 客戶螢幕顯示案件內容
    When 超過設定的閒置時間沒有操作
    Then 螢幕應自動回到待機畫面
```

## C-11｜錄音同意告知語氣分析［P0］

> 2026-12-02 新增，配合 T-14。

**User Story**：身為客戶，我希望在同意錄音前就知道系統也會分析我說話的語氣、用途是什麼，以便我自己決定要不要同意。

```gherkin
Feature: 錄音同意的告知
  Scenario: 臨櫃螢幕
    When 客戶螢幕詢問錄音同意
    Then 告知文字應包含「也會分析說話的語氣，協助行員放慢、調整說話方式」
    And 應說明不會用來辨識身分或決定交易

  Scenario: 電話口頭告知
    When 行員念錄音告知
    Then 告知稿應包含同樣的語氣分析說明
```

## C-12｜手機銀行轉帳的操作訊號［P1］

> 2026-12-02 新增。依據：業界資料顯示「轉帳時正在通話」在詐騙中出現的比例遠高於正常交易；國內已有銀行 App 在通話中轉帳時提醒。只送「這次操作的特徵」，不送原始觸控或打字紀錄。

**User Story**：身為銀行，我希望手機銀行在轉帳時記下幾個操作訊號（是否正在講電話、帳號是不是貼上的、在確認頁停多久、中途有沒有切到別的 App），以便把可能正被人指示操作的轉帳先暫停、交給行員確認。

```gherkin
Feature: 轉帳操作訊號
  Scenario: 轉帳時正在通話
    Given 客戶在手機銀行轉帳時，手機正在通話中
    When 客戶送出轉帳
    Then 轉帳應暫停並建立待撥電話（規則：轉帳時正在通話）
    And 行員畫面的交易訊號應顯示「轉帳時正在通話」

  Scenario: 帳號是貼上的、在確認頁猶豫很久
    Given 收款帳號是一次貼上的，且客戶在確認頁停留超過 30 秒
    When 這筆轉帳因為其他規則被暫停
    Then 行員畫面應同時顯示這些操作訊號，作為疑點的佐證

  Scenario: 第一筆被暫停後又轉第二筆（E-27）
    Given 客戶有一筆轉帳正在等行員確認
    When 客戶再送一筆轉帳（就算是平常會直接入帳的小額轉家人）
    Then 這筆也要先暫停（規則：已有一筆轉帳在等行員確認）

  Scenario: 訊號只用來佐證
    Given 只有「帳號是貼上的」這一個訊號
    Then 不得單獨因此暫停轉帳

  Scenario: 不送原始紀錄
    Then App 送出的只能是彙總後的特徵（是／否、秒數、次數）
    And 不得送出原始觸控軌跡、按鍵時間序列或通話對象
```
