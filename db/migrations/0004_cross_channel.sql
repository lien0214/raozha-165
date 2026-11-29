-- 饒炸165 跨通路接力（v0.4）：臨櫃結案的風險標記、手機銀行轉帳暫停、待撥電話。
-- 設計見 docs/50-architecture/cross-channel.md、bank-app.md。一樣只加 view。
--
-- 事件：
--   risk.flagged            臨櫃結案（撤回／暫緩／主管暫緩）時產生：level、reasons、payee_id、expires_at
--   risk.cleared            主管解除
--   channel.transfer.requested  手機銀行送出轉帳：transfer_id、amount、payee_id
--   channel.transfer.held       暫停：transfer_id、rules
--   phone_task.created          暫停後的待撥電話：task_id、transfer_id
--   phone_task.started          行員開始電話服務：task_id、phone_session_id
--   transaction.posted / cancelled / held（電話服務結果，payload.ref = transfer_id）

-- migrate:up

create view customer_risk as
select distinct on (f.user_id)
    f.user_id,
    f.payload ->> 'level'                        as level,
    f.payload -> 'reasons'                       as reasons,
    f.payload ->> 'payee_id'                     as payee_id,
    (f.payload ->> 'expires_at')::timestamptz    as expires_at,
    f.session_id                                 as source_session,
    f.occurred_at                                as flagged_at
from events f
where f.type = 'risk.flagged'
  and (f.payload ->> 'expires_at')::timestamptz > now()
  and not exists (
      select 1 from events c
      where c.type = 'risk.cleared' and c.user_id = f.user_id and c.seq > f.seq
  )
order by f.user_id, f.seq desc;

-- 個人收款帳戶在 7 天內被幾位不同客戶轉帳或要求轉帳（臨櫃與手機都算；公司行號不算）
create view payee_watch as
with hits as (
    select e.user_id, e.payload ->> 'counterparty_id' as payee_id, e.occurred_at
    from events e
    where e.type = 'transfer' and e.payload ? 'counterparty_id'
    union all
    select e.user_id, e.payload -> 'txn' -> 'payee' ->> 'id', e.occurred_at
    from events e
    where e.type = 'session.started' and e.payload -> 'txn' -> 'payee' ? 'id'
    union all
    select e.user_id, e.payload ->> 'payee_id', e.occurred_at
    from events e
    where e.type = 'channel.transfer.requested'
)
select
    h.payee_id,
    count(distinct h.user_id) as customers_7d,
    array_agg(distinct h.user_id) as customer_ids,
    max(h.occurred_at)        as last_at
from hits h
join users u on u.id = h.payee_id
where h.occurred_at > now() - interval '7 days'
  and coalesce(u.profile ->> 'category', 'personal') <> 'business'
group by h.payee_id;

create view mobile_transfers as
select
    r.payload ->> 'transfer_id'                  as transfer_id,
    r.user_id,
    (r.payload ->> 'amount')::numeric            as amount,
    r.payload ->> 'payee_id'                     as payee_id,
    r.payload ->> 'payee_name'                   as payee_name,
    r.occurred_at                                as requested_at,
    case
        when p.seq is not null then 'posted'
        when d.seq is not null then replace(d.type, 'transaction.', '')
        when h.seq is not null then 'review'      -- 等銀行打電話確認
        else 'pending'
    end                                          as status,
    h.payload -> 'rules'                         as rules,
    coalesce(d.occurred_at, p.occurred_at)       as decided_at
from events r
left join lateral (
    select * from events h where h.type = 'channel.transfer.held'
      and h.payload ->> 'transfer_id' = r.payload ->> 'transfer_id' order by h.seq desc limit 1
) h on true
left join lateral (
    select * from events p where p.type = 'transfer' and p.payload ->> 'ref' = r.payload ->> 'transfer_id'
    order by p.seq desc limit 1
) p on true
left join lateral (
    select * from events d where d.type in ('transaction.cancelled', 'transaction.held', 'transaction.posted')
      and d.payload ->> 'ref' = r.payload ->> 'transfer_id' order by d.seq desc limit 1
) d on true
where r.type = 'channel.transfer.requested';

create view phone_tasks as
select
    t.payload ->> 'task_id'                      as task_id,
    t.user_id,
    u.name                                       as customer_name,
    u.phone_masked                               as phone,
    t.payload ->> 'transfer_id'                  as transfer_id,
    t.payload -> 'rules'                         as rules,
    t.payload ->> 'context'                      as context,
    t.occurred_at                                as created_at,
    s.payload ->> 'phone_session_id'             as phone_session_id,
    case when s.seq is null then 'open' else 'started' end as status
from events t
join users u on u.id = t.user_id
left join lateral (
    select * from events s where s.type = 'phone_task.started'
      and s.payload ->> 'task_id' = t.payload ->> 'task_id' order by s.seq desc limit 1
) s on true
where t.type = 'phone_task.created';

-- migrate:down

drop view if exists phone_tasks;
drop view if exists mobile_transfers;
drop view if exists payee_watch;
drop view if exists customer_risk;
