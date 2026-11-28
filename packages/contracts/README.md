# contracts

前後端共用格式的唯一來源。改格式先改這裡，再產生各語言的型別；不要在 app 裡手寫同一份型別。

```
events/      每種 event type 的 payload JSON Schema（envelope 欄位見 db/migrations/0001_init.sql 的 events 表）
openapi/     apps/api 輸出的 OpenAPI（make contracts 產生）
gen/ts/      給 apps/web 用（tsconfig 的 @contracts/* 指到這裡）
gen/py/      給 apps/api、apps/asr 用（Pydantic）
```

產生器（之後接上）：JSON Schema → TS 用 `json-schema-to-typescript`；→ Pydantic 用 `datamodel-code-generator`。產生的檔案要 commit，讓每個 app 能獨立 build。
