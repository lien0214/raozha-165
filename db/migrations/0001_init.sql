-- 饒炸165 基本資料 schema（lightweight v0.1）
-- 只有兩張表：users（人）與 events（發生過的事，只新增不修改）。
-- 帳戶餘額、熟客基準、收款帳戶狀態、案件狀態都從 events 推導，見下方 views。
-- 全部是模擬資料；詐騙情境的標準答案不進資料庫（見 db/seed/out/scenarios.json）。
-- 目標：PostgreSQL 16；由 dbmate 執行（每個 migration 自動包在 transaction 裡）

-- migrate:up

create table users (
    id            text primary key,                       -- 'C0001' 客戶、'R0001' 家人、'P0001' 收款人、'S0001' 行員
    kind          text not null check (kind in ('customer', 'relative', 'counterparty', 'staff')),
    name          text not null,
    gender        text check (gender in ('M', 'F', 'N')),
    birth_date    date,
    language      text check (language in ('zh', 'nan', 'hak', 'en')),  -- 常用語言；nan = 台語
    phone_masked  text,
    area          text,                                    -- 只到縣市區
    profile       jsonb not null default '{}'::jsonb,      -- 依 kind 而異，見 docs/50-architecture/domain-model.md
    synthetic     boolean not null default true check (synthetic),     -- 本專案不放真實個資
    created_at    timestamptz not null default now()
);

create index users_kind_idx on users (kind);
-- 用帳號找人（收款帳戶查詢、比對戶名）
create index users_accounts_idx on users using gin ((profile -> 'accounts') jsonb_path_ops);

create table events (
    seq             bigserial primary key,                 -- 全域順序，重播用
    event_id        uuid not null unique,                  -- 去重用
    type            text not null,                         -- 'transfer'、'session.started'…，見文件
    user_id         text references users (id),            -- 這件事是關於誰
    actor_id        text references users (id),            -- 誰做的；null = 系統或 AI
    channel         text check (channel in ('counter', 'atm', 'netbank', 'mobile', 'phone', 'system')),
    session_id      text,                                  -- 同一次臨櫃服務的事件歸成一組
    occurred_at     timestamptz not null,
    recorded_at     timestamptz not null default now(),
    payload         jsonb not null default '{}'::jsonb,
    schema_version  int not null default 1
);

create index events_user_time_idx on events (user_id, occurred_at);
create index events_type_idx on events (type);
create index events_session_idx on events (session_id) where session_id is not null;

-- events 只能新增：擋掉 update / delete
create function events_append_only() returns trigger language plpgsql as $$
begin
    raise exception 'events is append-only (% not allowed)', tg_op;
end $$;

create trigger events_no_update before update or delete on events
    for each row execute function events_append_only();

-- ---------------------------------------------------------------
-- Views：從 events 推導的狀態
-- 金流事件的 payload 慣例：{"account": "<帳號>", "amount": <正數>, "direction": "in" | "out", ...}
-- ---------------------------------------------------------------

-- 每個帳戶目前餘額
create view account_balances as
select
    user_id,
    payload ->> 'account' as account,
    sum(case payload ->> 'direction'
            when 'in'  then (payload ->> 'amount')::numeric
            when 'out' then -(payload ->> 'amount')::numeric
        end) as balance,
    max(occurred_at) as last_activity_at
from events
where payload ? 'direction'
group by user_id, payload ->> 'account';

-- 熟客基準：近 365 天的流出習慣（相對於最新一筆事件的時間，避免依賴 now()）
create view customer_baselines as
with ref as (select max(occurred_at) as t from events),
outflow as (
    select e.user_id, e.type, e.channel, (e.payload ->> 'amount')::numeric as amount, e.occurred_at
    from events e, ref
    where e.payload ->> 'direction' = 'out'
      and e.type in ('withdrawal', 'transfer', 'bill_payment')
      and e.occurred_at >= ref.t - interval '365 days'
)
select
    user_id,
    count(*)                                                    as outflow_count_365d,
    max(amount)                                                 as max_outflow_365d,
    round(percentile_cont(0.95) within group (order by amount)::numeric) as p95_outflow_365d,
    count(*) filter (where type = 'transfer')                   as transfer_count_365d,
    count(*) filter (where channel = 'counter')                 as counter_visits_365d,
    max(occurred_at)                                            as last_outflow_at
from outflow
group by user_id;

-- 收款帳戶目前狀態（最新一筆 account.flagged / account.unflagged 為準）
create view counterparty_status as
select distinct on (u.id)
    u.id as user_id,
    u.name,
    u.profile -> 'accounts' -> 0 ->> 'no'        as account,
    u.profile -> 'accounts' -> 0 ->> 'bank_code' as bank_code,
    coalesce(e.payload ->> 'status', 'normal')   as status,
    e.payload ->> 'source'                       as source,
    e.occurred_at                                as status_since
from users u
left join events e
    on e.user_id = u.id and e.type in ('account.flagged', 'account.unflagged')
where u.kind = 'counterparty'
order by u.id, e.occurred_at desc nulls last;

-- 客戶與第一次往來的收款人（判斷「首次往來」用）
create view first_transfers as
select
    user_id,
    payload ->> 'counterparty_id' as counterparty_id,
    min(occurred_at)              as first_at,
    count(*)                      as times
from events
where type = 'transfer' and payload ? 'counterparty_id'
group by user_id, payload ->> 'counterparty_id';

-- migrate:down

drop view if exists first_transfers;
drop view if exists counterparty_status;
drop view if exists customer_baselines;
drop view if exists account_balances;
drop table if exists events;
drop function if exists events_append_only();
drop table if exists users;
