"""饒炸165 共用函式庫（apps/api、apps/agent、eval 都會用到）。

- catalog：話術特徵、用途、稱謂、客戶決定、行員動作的目錄（唯一正本）
- observation：Agent（理解）與 harness（流程）之間交換的資料格式
- textmatch：原句比對（LLM 給的證據必須真的出現在逐字稿）
- sop：SOP 圖的格式與載入
"""
