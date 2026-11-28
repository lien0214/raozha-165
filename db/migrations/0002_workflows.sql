-- 饒炸165 臨櫃服務之後的工作（v0.2）
-- 仍然只有 users + events 兩張表；這裡只加 views，把 events 整理成可以查詢的狀態。
--   交易：臨櫃交易的最後狀態（入帳／撤回／暫緩）。真的入帳時另外寫金流事件（transfer、withdrawal…），
--         所以 account_balances、customer_baselines、first_transfers 會跟著變。
--   後續關懷：followup.scheduled → followup.completed
--   警示帳戶通報草稿：report.drafted → report.submitted
--   SOP 回饋：case_pattern.submitted，加上 AI 提議被採用／拒絕的比例

-- migrate:up

-- 每次臨櫃服務的交易結果（最新一筆 transaction.* 為準）
create view counter_transactions as
select distinct on (s.session_id)
    s.session_id,
    s.user_id,
    s.payload ->> 'counter'                         as counter,
    s.payload -> 'txn' ->> 'type'                   as type,
    (s.payload -> 'txn' ->> 'amount')::numeric      as amount,
    s.payload -> 'txn' ->> 'source'                 as source,
    s.payload -> 'txn' -> 'payee' ->> 'id'          as payee_id,
    s.payload -> 'txn' -> 'payee' ->> 'name'        as payee_name,
    s.occurred_at                                   as started_at,
    coalesce(replace(t.type, 'transaction.', ''), 'pending') as status,
    t.payload ->> 'by'                              as decided_by,
    t.occurred_at                                   as status_at
from events s
left join events t
    on t.session_id = s.session_id and t.type in ('transaction.posted', 'transaction.cancelled', 'transaction.held')
where s.type = 'session.started'
order by s.session_id, t.seq desc nulls last;

-- 後續電話關懷
create view followups as
select
    f.payload ->> 'followup_id'                      as followup_id,
    f.session_id,
    f.user_id,
    u.name                                           as customer_name,
    u.phone_masked                                   as phone,
    f.payload ->> 'case_id'                          as case_id,
    f.payload ->> 'reason'                           as reason,
    (f.payload ->> 'due_at')::timestamptz            as due_at,
    f.occurred_at                                    as scheduled_at,
    case when c.seq is null then 'open' else 'done' end as status,
    c.payload ->> 'result'                           as result,
    c.payload ->> 'note'                             as note,
    c.actor_id                                       as completed_by,
    c.occurred_at                                    as completed_at
from events f
join users u on u.id = f.user_id
left join lateral (
    select * from events c
    where c.type = 'followup.completed' and c.payload ->> 'followup_id' = f.payload ->> 'followup_id'
    order by c.seq desc limit 1
) c on true
where f.type = 'followup.scheduled';

-- 警示帳戶通報草稿
create view report_drafts as
select
    r.payload ->> 'report_id'                        as report_id,
    r.session_id,
    r.user_id,
    r.payload ->> 'case_id'                          as case_id,
    r.payload -> 'payee'                             as payee,
    (r.payload ->> 'amount')::numeric                as amount,
    r.payload -> 'patterns'                          as patterns,
    r.payload ->> 'text'                             as text,
    r.occurred_at                                    as drafted_at,
    case when s.seq is null then 'draft' else 'submitted' end as status,
    s.actor_id                                       as submitted_by,
    s.occurred_at                                    as submitted_at
from events r
left join lateral (
    select * from events s
    where s.type = 'report.submitted' and s.payload ->> 'report_id' = r.payload ->> 'report_id'
    order by s.seq desc limit 1
) s on true
where r.type = 'report.drafted';

-- SOP 回饋：每個話術特徵出現在哪些案件、案件最後怎麼結束
create view pattern_outcomes as
select
    code,
    payload ->> 'outcome'  as outcome,
    count(*)               as cases
from events, jsonb_array_elements_text(payload -> 'patterns') as code
where type = 'case_pattern.submitted'
group by code, payload ->> 'outcome';

-- SOP 回饋：AI 的每種提議被行員採用或拒絕的次數
create view proposal_feedback as
select
    p.payload ->> 'name'                                        as tool,
    count(*)                                                    as proposed,
    count(*) filter (where r.type in ('tool.approved', 'tool.waiting_supervisor')) as approved,
    count(*) filter (where r.type = 'tool.rejected')            as rejected
from events p
left join lateral (
    select type from events r
    where r.session_id = p.session_id
      and r.type in ('tool.approved', 'tool.rejected', 'tool.waiting_supervisor')
      and r.payload ->> 'tool_id' = p.payload ->> 'id'
    order by r.seq limit 1
) r on true
where p.type = 'tool.proposed'
group by p.payload ->> 'name';

-- migrate:down

drop view if exists proposal_feedback;
drop view if exists pattern_outcomes;
drop view if exists report_drafts;
drop view if exists followups;
drop view if exists counter_transactions;
