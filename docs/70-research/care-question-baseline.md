---
id: research.care-question-baseline
title: 臨櫃關懷提問基準（銀行公會參考範本）
version: 0.1
status: draft
last_updated: 2026-11-28
source: RS-01 臨櫃作業關懷客戶提問參考範本（原文逐字核對）
audience: [product, engineering]
tags: [research, sop, baseline, care-questions]
related: [20-domain/sop-blueprint.md, 10-policy/regulatory-checklist.md, 70-research/bank-practices.md]
---

# 臨櫃關懷提問基準（銀行公會參考範本）

> 來源：`RS-01`《臨櫃作業關懷客戶提問參考範本》，[原文 PDF](sources/)，取自[金管會銀行局法規系統](https://law.banking.gov.tw/Chi/GetLawFile.ashx?FileID=0000242623)。
> ⚠️ 文件本身沒有標示發布日期，不能當成各銀行 2026 年的現行內規或門檻。各銀行會在這個範本之上自訂表單。

## 這份範本在產品裡的角色

它是 **Fixed SOP Baseline**：現在的行員本來就要問這些問題。饒炸165 的 Agent 不取代它，而是在它之上：

- 從對話中判斷這些問題**已經被回答了沒有**，答案是正常還是異常，不用行員另外勾選。
- 異常時，依客戶剛說的話建議**下一個追問**（範本只寫「3. 其他」）。
- 客戶拒答時，提供**不傷面子的說法**（範本只寫「請委婉說明」）。

## 範本內容（逐字）

### 一、詢問辦理動機與目的

| 情境 | 問題 | 記錄方式 |
|---|---|---|
| 匯款／申辦約定帳戶轉帳功能 | 1. 請問您是否認識匯款的受款人（或申請約定帳戶的受款人）？ | 是／否 |
| | 2. 請問您辦理匯款（或申請約定帳戶）的目的？ | 正常／異常 |
| | 3. 其他 | 正常／異常 |
| 無摺存入非本人個人存摺存款帳戶，經行員判斷有異常者 | 1. 請問您是否認識存入帳戶的受款人？ | 是／否 |
| | 2. 請問您辦理存入款項的目的？ | 正常／異常 |
| | 3. 其他 | 正常／異常 |
| 年長者臨櫃提領現金（含由他人領款及陪同領款），經行員判斷有異常者 | 1. 請問您提款的目的？ | 正常／異常 |
| | 2. 請問您是否認識陪同提款的人？【有陪同者時詢問】 | 是／否 |
| | 3. 其他 | 正常／異常 |

### 二、異常及拒絕回答處理方式

- □ 客戶拒絕回答
- 以上問題如有異常或客戶拒絕回答者，請**委婉說明**並請客戶簽名確認與詐騙等情形無關。
- 銀行經研判客戶顯屬遭詐騙者，請撥打「165」或 0800-777-165 警政署防範詐騙專線或逕向「110」報案。

### 三、備註

經判斷無詐騙之虞、客戶拒絕簽名者，請勾選：

- □ 銀行判斷無詐騙之虞者（得免填寫其他欄項）
- □ 客戶拒絕簽名

### 四、填表注意事項

**適用於：**
1. 申請人為個人戶。
2. 匯款／無摺存入非本人個人存摺存款帳戶／年長者臨櫃提領現金等交易金額達**新台幣 3 萬元（含）以上**者。
3. 申請約定帳戶轉帳功能者。

**免填寫：**
1. 整批匯款。
2. 匯款或申請約定轉入至與本人同戶名之帳戶。
3. 客戶週期性匯款（即以前曾匯款至相同戶名之帳戶）。

**另外：** 本表適用於交易金額達等值**新臺幣 50 萬（含）以上**之個人匯出匯款外幣案件。

## 機器可讀版本

給 Agent、Demo 與評測使用。欄位對應 [sop-blueprint](../20-domain/sop-blueprint.md)。

```yaml
baseline_id: tba-care-template
source: RS-01
version_note: 範本未標示日期；以下為原文結構，不代表任何銀行現行內規
applicability:
  customer_type: individual
  min_amount_twd: 30000          # 匯款、無摺存入他人帳戶、年長者提領現金
  fx_outward_min_amount_twd: 500000
  always_applies: [designated_account_application]
  exemptions: [batch_remittance, same_name_account, periodic_remittance_same_name]
scenarios:
  - id: remit
    trigger: 匯款或申辦約定帳戶轉帳
    questions:
      - { id: knows_payee, text: 請問您是否認識匯款的受款人？, record: yes_no }
      - { id: purpose,     text: 請問您辦理匯款的目的？,       record: normal_abnormal }
      - { id: other,       text: 其他,                         record: normal_abnormal }
  - id: cardless_deposit
    trigger: 無摺存入非本人個人帳戶，且行員判斷有異常
    questions:
      - { id: knows_payee, text: 請問您是否認識存入帳戶的受款人？, record: yes_no }
      - { id: purpose,     text: 請問您辦理存入款項的目的？,       record: normal_abnormal }
      - { id: other,       text: 其他,                             record: normal_abnormal }
  - id: elder_cash_withdrawal
    trigger: 年長者臨櫃提領現金（含他人代領、陪同領款），且行員判斷有異常
    questions:
      - { id: purpose,         text: 請問您提款的目的？,           record: normal_abnormal }
      - { id: knows_companion, text: 請問您是否認識陪同提款的人？, record: yes_no, when: has_companion }
      - { id: other,           text: 其他,                         record: normal_abnormal }
on_abnormal_or_refusal:
  - 委婉說明，請客戶簽名確認與詐騙無關
  - 顯屬遭詐騙：撥打 165 / 0800-777-165 或 110
closing_flags: [bank_judged_no_fraud, customer_refused_signature]
```

## 對照：範本 vs 饒炸165 v0.1.0 Demo

| 範本 | Demo 裡對應的地方 | 落差 |
|---|---|---|
| 認識受款人？ | 確認事項「收款人」 | Demo 有，且能因說法改變重新打開 |
| 目的？ | 確認事項「用途」 | Demo 有 |
| 認識陪同者？ | 無 | Demo 情境沒有陪同者，可考慮加一個分支 |
| 其他 | 「可以接著問」 | Demo 依對話即時產生，這是我們的增益 |
| 委婉說明 | 「避免說詐騙」提示 | 只有禁語，還沒有「怎麼委婉」的具體說法 |
| 請客戶簽名確認與詐騙無關 | 無 | Demo 沒有這一步，客戶仍要匯時可以加 |
| 撥 165／110 | 撥 165 擴音 | Demo 有 |
| 3 萬元門檻、免填條件 | 無 | 開案提議可以參考門檻與免填條件 |
