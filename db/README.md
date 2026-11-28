# db

PostgreSQL 16。只有 `apps/api` 連線。設計說明見 [docs/50-architecture/domain-model.md](../docs/50-architecture/domain-model.md)。

```
migrations/0001_init.sql   users、events、append-only trigger、views（dbmate 格式：migrate:up / migrate:down）
seed/names.py              名字庫（依年代分組）
seed/generate.py           模擬資料產生器（標準函式庫、固定種子 165）
seed/out/                  產生的資料，不進 git
  seed.sql                 users + events
  scenarios.json           每位客戶今天要辦的事＋標準答案（只給模擬器／評分用，不進資料庫）
```

## 使用

```bash
make up          # 起 db，dbmate 自動跑 migrations
make seed        # 產生模擬資料並灌進去
make reset       # 清掉資料卷重來
```

新增 migration：`db/migrations/000N_<name>.sql`，上下兩段都要寫。已經套用過的 migration 不要改，要改就再加一個新的。

## 沒有 Docker 時

用內嵌 PostgreSQL 驗證（需要 Python 3.12）：

```bash
uv run --python 3.12 --with pgserver python -c "
import pgserver, tempfile, pathlib
s = pgserver.get_server(tempfile.mkdtemp(), cleanup_mode='stop')
up = pathlib.Path('db/migrations/0001_init.sql').read_text().split('-- migrate:down')[0]
s.psql('begin;' + up + 'commit;'); s.psql(pathlib.Path('db/seed/out/seed.sql').read_text())
print(s.psql('select kind, count(*) from users group by 1;'))"
```

## 常用查詢

```sql
select * from account_balances where user_id = 'C0001';      -- 餘額
select * from customer_baselines where user_id = 'C0001';    -- 熟客基準
select * from counterparty_status where status <> 'normal';  -- 已列管的收款帳戶
select * from first_transfers where user_id = 'C0014';       -- 往來過的收款人
```
