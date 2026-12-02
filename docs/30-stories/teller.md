---
id: stories.teller
title: 行員端 User Stories（Teller Workbench）
version: 0.1
status: draft
last_updated: 2026-11-26
source: _archive/rao_zha_165_bdd_spec.v0.1.md（原 §4）
audience: [product, engineering, qa]
tags: [stories, teller]
related: [index.yaml, 20-domain/case-lifecycle.md]
---

# 行員端 User Stories（Teller Workbench）

> 敘事格式：**身為［角色］，我希望［行為］，以便［價值］。** 每個 Story 均附可測試的 BDD 情境。`P0 = MVP`；`P1 = Full Tech Prototype`。撰寫規範見 [README](README.md)。

## T-01｜開案提議與行員確認［P0］

> 2026-11-26 依 [ADR-001](../90-decisions/ADR-001-counter-first.md) 改寫：AI 先聆聽，提議開案，由行員決定是否開案。

**User Story**：身為行員，我希望 AI 在發現需要關懷的跡象時跳出開案提議並說明原因，以便我決定是否進入關懷流程。

```gherkin
Feature: 開案提議
  Scenario: AI 提議開案，行員同意
    Given 臨櫃 Session 中客戶 C001 已同意錄音
    And 本次交易 X001 是解約定存後匯款 120 萬元至首次往來帳戶
    When Agent 根據客戶資料、歷史交易、本次交易與對話產生 case_proposal
    And Policy Validation 通過
    Then 行員頁面應跳出開案提議
    And 提議應顯示原因、對應證據與資料來源
    And 頁面應明示交易為 Synthetic Data
    When 行員選擇「同意開案」
    Then 系統應建立唯一 Case ID 並記錄操作者
    And 行員頁面進入 SOP 導引

  Scenario: 行員不同意開案
    Given 行員頁面顯示開案提議
    When 行員選擇「不開案」並填寫理由
    Then 系統不應建立案件
    And 應記錄 case_proposal.declined、理由與操作者

  Scenario: AI 不得自行開案
    Given Agent 產生 case_proposal
    When 行員尚未做出決定
    Then 系統不應建立案件
    And 客戶螢幕不應顯示任何與提議相關的內容

  Scenario: 重複提議不得重複建案
    Given 同一 Session 已有 ACTIVE 案件
    When Agent 再次產生相同原因的 case_proposal
    Then 系統不應建立第二個案件
    And 應把新證據併入既有案件
```

## T-02｜檢視交易脈絡與歷史基準［P0］

**User Story**：身為行員，我希望了解交易與該客戶過去的差異，以便判斷需要查證的具體地方。

```gherkin
Feature: 交易行為摘要
  Scenario: 有足夠歷史交易
    Given C001 有至少一筆歷史交易
    When 行員開啟案件 X001
    Then 應顯示交易時間軸、常用收款人與可驗證的差異
    And 每項異常敘述應附來源欄位或計算依據
    And 系統不得把「首次匯款」寫成「確定詐騙」

  Scenario: 歷史資料不足
    Given C002 沒有足夠歷史資料
    When 行員查看風險摘要
    Then 系統應顯示「資料不足」
    And 不得捏造平均金額或既往習慣
```

## T-03｜錄音同意與開始聆聽［P0］

> 2026-11-26 依 [ADR-001](../90-decisions/ADR-001-counter-first.md) 改寫：同意由客戶在客戶螢幕確認；同意後 AI 才開始聆聽。

**User Story**：身為行員，我希望客戶在螢幕上確認錄音同意後，AI 才開始聆聽，並讓我隨時看到同意狀態，以便合法且可控地使用語音分析。

```gherkin
Feature: 錄音同意與聆聽
  Scenario: 客戶同意後開始聆聽
    Given 行員已開始臨櫃 Session
    And 客戶螢幕顯示錄音與資料使用告知
    When 客戶在螢幕上確認「同意錄音」
    Then 系統應記錄 consent.granted、告知版本與時間
    And Agent 開始接收該 Session 的轉錄
    And 行員頁面應顯示「聆聽中」

  Scenario: 客戶不同意錄音
    Given 客戶螢幕顯示錄音告知
    When 客戶選擇「不同意」
    Then 系統不得擷取音訊
    And 行員頁面應顯示「未錄音」並提供手動紀錄方式

  Scenario: 客戶中途撤回同意
    Given Session 為 LISTENING
    When 客戶口頭撤回同意且行員在頁面記錄撤回
    Then 系統應立即停止擷取音訊並記錄 consent.revoked
```

## T-04｜即時逐字稿與語者辨識［P0］

**User Story**：身為行員，我希望看到逐輪對話文字及辨識狀態，以便知道 AI 正在根據哪些內容分析。

```gherkin
Feature: 即時對話逐字稿
  Scenario: 暫定稿與最終稿區分
    Given 系統正在接收音訊
    When ASR 回傳 partial transcript
    Then UI 應以暫定樣式顯示並標示尚未確認
    When ASR 回傳 final transcript
    Then 系統應更新為最終文字並觸發分析
    And 應保留 transcript version 與時間戳

  Scenario: 語者未知或國臺語辨識不確定
    Given 轉錄服務無法可靠辨識語者或語言
    When 逐字稿到達
    Then UI 應顯示「語者未確認」或「轉錄待確認」
    And 不得自動將不確定的話歸因給客戶
```

## T-05｜即時警示與證據檢視［P0］

**User Story**：身為行員，我希望在對話中接收及時、去重、附證據的警示，以便知道當前最值得關注的疑點。

```gherkin
Feature: 證據導向的即時警示
  Scenario: 新的可疑線索出現
    Given 案件已有首次收款人及大額匯款訊號
    And 客戶在最終逐字稿中表示「今天一定要匯，不能告訴家人」
    When Agent 產生包含證據引用的警示建議
    And Policy Engine 驗證通過
    Then 系統應發布 warning.created
    And 行員工作台應顯示風險原因、來源片段及待查證事項
    And 警示不得宣稱詐騙已被確認

  Scenario: 同一線索反覆出現
    Given 相同警示已是 ACTIVE
    When 客戶再次重述相同內容
    Then 系統不得無限制增加重複警示卡
    And 應更新既有警示的證據清單或版本
```

## T-06｜動態下一問推薦［P0］

**User Story**：身為行員，我希望 Agent 依照已知／未知資訊推薦下一個查證問題，以便避免反覆詢問與過早指控。

```gherkin
Feature: 下一個查證問題
  Scenario: 針對未知的收款人關係提問
    Given 行員已確認客戶聲稱款項用於裝潢
    And 收款人實際關係仍未知
    When Agent 規劃下一步
    Then 應推薦查證收款人關係或獨立確認方式的問題
    And 應顯示「為什麼問這題」與對應的未知資訊
    And 問題應使用非指控性語氣

  Scenario: 問題已得到答案
    Given 收款人關係已由客戶回答且行員確認
    When Agent 再次規劃下一問
    Then 不應無理由地重問相同問題
```

## T-07｜行員保留最終控制權［P0］

**User Story**：身為行員，我希望可以採納、修改或拒絕 Agent 的建議，以便依現場判斷負責任地處理案件。

```gherkin
Feature: 人工審核 Agent 建議
  Scenario: 行員採用或修改提問
    Given Agent 已提出候選問題 Q001
    When 行員選擇「採用」或「修改後使用」
    Then 系統應紀錄原始提案、實際使用內容與操作者
    And 下一輪分析應以實際使用的問題為準

  Scenario: 行員拒絕警示
    Given 警示 W001 為 ACTIVE
    When 行員選擇「排除」並填寫理由
    Then W001 應轉為 DISMISSED
    And 不得刪除原始證據與判斷過程
```

## T-08｜執行安全查證工作流［P0］

**User Story**：身為行員，我希望從警示卡啟動可用的查證流程，以便把分析轉換成具體協助，而非停留在口頭警告。

```gherkin
Feature: 查證步驟啟動
  Scenario: 建立客戶端官方查證提醒
    Given 行員已查看警示與相應查證選項
    When 行員選擇「提供官方查證指引」
    Then 系統應依已核准的模板建立 customer.prompt
    And 客戶端只顯示必要、可理解的查證步驟
    And 行員端應顯示已送達／已查看／已回覆狀態

  Scenario: 需要主管覆核
    Given 案件符合 Demo Policy 的覆核條件
    When 行員要求主管覆核
    Then 系統應建立 review.requested
    And 不得由 Agent 自動標記「主管已同意」
```

## T-09｜結案與回饋［P0］

**User Story**：身為行員，我希望能以明確結果結案並補充觀察，以便支持追蹤與持續改善。

```gherkin
Feature: 案件結案
  Scenario: 完成處置並結案
    Given 案件已有對話與至少一項處置紀錄
    When 行員選擇結果及填寫必要的結案理由
    Then 系統應儲存 outcome、case.closed 與操作者
    And 案件時間軸應包含交易、警示、查證、人工決策和結果

  Scenario: 證據不足
    Given 尚無法確認交易背景
    When 行員選擇「無法判定」
    Then 系統應允許 UNRESOLVED 結果
    And 不得強迫行員標記為詐騙或安全
```

## T-13｜SOP 導引（Instruction Pipeline）［P0］

> 2026-11-26 新增，依 [ADR-001](../90-decisions/ADR-001-counter-first.md)。SOP 內容尚待發展，結構見 [sop-blueprint](../20-domain/sop-blueprint.md)。

**User Story**：身為行員，我希望開案後頁面告訴我目前在 SOP 的哪一步、這一步要確認什麼、下一步做什麼，以便我照流程處理，不用自己記。

```gherkin
Feature: SOP 導引
  Scenario: 開案後顯示第一步
    Given 行員同意開案
    When 行員頁面進入 SOP 導引
    Then 應顯示目前步驟、這一步的目標與行員指示
    And 應顯示建議提問與「為什麼問這題」
    And 應標示使用的 SOP 版本

  Scenario: AI 判斷步驟可能已完成
    Given 目前步驟的目標資訊已出現在對話中
    When Agent 更新分析
    Then 行員頁面應提示「此步驟可能已完成」與依據
    And 只有行員確認後才進入下一步

  Scenario: 建議推送內容給客戶
    Given 目前步驟有可推送的已核准內容
    When Agent 建議推送
    Then 行員頁面應顯示建議與預覽
    And 只有行員確認後內容才出現在客戶螢幕
```

## T-10｜案件交接與多人協作［P1］

**User Story**：身為行員，我希望可以將案件交接給另一位有權限的同仁，避免資訊遺失。

```gherkin
Feature: 案件交接
  Scenario: 指派案件給接手行員
    Given 案件正在 INTERVIEWING
    When 原行員指定可授權的接手人並填寫交接摘要
    Then 新行員應收到案件及已確認事實、未完成查證事項
    And 系統應保留原行員與新行員操作紀錄
```

## T-11｜人工更正逐字稿［P1］

**User Story**：身為行員，我希望可更正影響判斷的轉錄錯誤，避免模型持續基於錯誤文字推論。

```gherkin
Feature: 修正轉錄
  Scenario: 更正關鍵名詞
    Given 原始轉錄有語音辨識錯誤
    When 行員提交有原因的更正
    Then 系統應保留原文與修正版及修改者
    And 受影響的證據與警示應標示需重新評估
```

## T-12｜跨案件查詢與既往提醒［P1］

**User Story**：身為授權行員，我希望查看客戶相關的歷史關懷案件摘要，避免重複處理與忽略已確認的背景。

```gherkin
Feature: 已授權的歷史案件查詢
  Scenario: 具權限的查詢
    Given 行員對 C001 的案件具有授權
    When 行員查詢 C001 的過往關懷摘要
    Then 系統應僅返回必要欄位與可見案件
    And 應記錄查詢行為

  Scenario: 跨客戶未授權查詢
    Given 行員無權查看 C999 的案件
    When 行員以 API 直接請求 C999 資料
    Then API 應回應 403 且不得洩漏案件是否存在的敏感內容
```

## T-14｜客戶情緒與應對提示［P0］

> 2026-12-02 新增。設計與調查見 [voice-emotion-stress](../70-research/voice-emotion-stress.md)；參考客服中心的即時客服教練（Cogito、Amazon Connect Contact Lens）。

**User Story**：身為行員，我希望系統聽出長輩現在是害怕、不耐煩、難過還是聽不懂，並告訴我下一句可以怎麼說，以便我適時安撫、放慢，不讓長輩因為情緒升高而拒絕溝通。

```gherkin
Feature: 客戶情緒與應對提示
  Scenario: 客戶說出害怕的話
    Given 服務進行中且客戶已同意錄音（含語氣分析）
    When 客戶說「我很怕帳戶會被凍結」
    Then 行員的 AI 提示欄應出現「客戶聽起來很害怕」與安撫的建議說法
    And 提示應標示依據（說的話／聲音）

  Scenario: 聲音聽起來生氣、但話裡沒有明說
    Given 語音辨識回傳這句的情緒為「生氣」且信心高
    When 客戶這句話沒有對應的文字訊號
    Then 仍應出現「客戶聽起來不耐煩」的提示與建議說法
    And 提示應標示「聲音・僅供參考」

  Scenario: 情緒提示不影響流程
    Given 行員畫面出現情緒提示
    Then 「疑點」「處置步驟」「交易決定」都不得因此改變
    And 客戶的畫面不得顯示任何情緒判斷

  Scenario: 情緒過了就不再提示
    Given 先前出現過情緒提示
    When 客戶之後連續兩句都沒有情緒訊號
    Then 該提示應從 AI 提示欄消失

  Scenario: 沒有聲音（打字或沒開語音辨識）
    Given 這句話沒有聲音情緒
    Then 只依文字判斷，不得報錯
```

## T-15｜先問清楚，有疑點才處置（不分級）［P0］

> 2026-12-01 新增，取代 T-01 的開案提議與分級設計。設計見 [guided-care](../50-architecture/guided-care.md)。

**User Story**：身為行員，我希望系統先帶我把 SOP 要的資訊問完，問完才依疑點決定要不要處置，以便不會一開場就叫客戶打 165，也不會漏問。

```gherkin
Feature: 先問清楚再處置
  Scenario: 收款帳戶被列管，仍先問完
    Given 收款帳戶是疑似人頭
    When 服務開始
    Then 「現在做」應是第一項資訊（用途），不得是 165

  Scenario: 沒有疑點
    Given 資訊都問完且沒有任何疑點
    Then 應進到客戶決定，且不得出現 165 或任何處置提議

  Scenario: 有疑點，由輕到重
    Given 資訊都問完且有疑點
    Then 處置依序為：自己比對案例 → 問家人（可略過）→ 165
    And 電話通路只使用電話工具（念案例、邀家人加入通話、165 三方通話）

  Scenario: 問家人跟 165 同一種做法
    Given 處置走到「問家人」，且銀行系統有客戶登記的家人
    Then AI 應提議由行員撥出（臨櫃：櫃台電話開擴音；電話：邀家人加入通話），不是請客戶自己打
    And 不得出現 LINE／簡訊通知或「送主管核准通知」
```

## T-16｜操作錯誤與例外情境的防護［P0］

> 2026-12-02 新增。盤點見 [edge-cases](../60-quality/edge-cases.md)（71 項）。這裡列已經修正、有測試保護的項目。

**User Story**：身為行員（以及客戶、主管），我希望按錯、按太快、網路斷掉時，系統不會把錢轉出去、不會卡住、也不會留下一半的紀錄，以便我們不用擔心操作失誤造成損失。

```gherkin
Feature: 操作錯誤的防護
  Scenario: 指令執行到一半出錯（E-67）
    When 任何指令出錯
    Then 狀態與事件都要回到出錯前，不能留下一半

  Scenario: 有疑點時不能安全結案（E-02）
    Given 服務有任何疑點
    When 行員選「安全結案」或「照常完成」
    Then 系統應拒絕，結案選項也不顯示這兩個

  Scenario: 主管覆核中不能結案（E-03、E-58）
    Given 已送主管覆核、主管還沒回覆
    Then 「前往結案」「直接結案」都不能按；結案後主管畫面不再顯示待覆核

  Scenario: 主管先同意、行員後決定（E-16）
    Given 主管已覆核「依客戶意願辦理」
    When 行員選「客戶仍要辦理」
    Then 交易依主管決定入帳，不再重複送覆核

  Scenario: 行員否決 AI 的打勾（E-06）
    Given AI 依某一句把「用途」打勾
    When 行員改回「還不知道」
    Then 同一句不能再把它勾回去，要有新的客戶回答

  Scenario: 推送畫面後客戶不按看完（E-11）
    Then 行員可以按「客戶已看完／收回畫面」

  Scenario: 電話服務不能推畫面、不能從櫃台螢幕代按同意（E-10、E-31）
    Given 電話服務
    Then 推送案例／安全提醒會被拒絕；櫃台客戶螢幕維持待機，客戶端的同意指令被拒絕

  Scenario: 電話沒接通（E-38、E-33）
    Given 電話服務還在詢問錄音同意（沒接通）
    Then 行員可以先結束，結果為「未接通」，被暫停的手機轉帳維持暫停
    And 手機銀行交過來的服務不能選「照常完成」

  Scenario: App 網路斷一下（E-35）
    Given 客戶已接聽
    When App 斷線後 20 秒內重連
    Then 接回原本的通話；超過 20 秒才算客戶掛斷

  Scenario: 客戶拒接或掛斷後重撥（E-33、E-36、E-37）
    Given 通話已結束、服務還沒結案
    Then 行員可以按「重撥」，客戶的 App 再次響鈴（同一個服務）

  Scenario: 165 沒接通（E-50～52）
    Given 已邀請 165，但客戶不在通話中、席位沒人接或專員已離開
    Then 行員會收到提示，可以按「165 沒接通」取消這一步，回到客戶決定
```
