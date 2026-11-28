-- 饒炸165 通知指定聯絡人（v0.3）：notification.queued → notification.sent / notification.failed（每個管道一筆）
-- 一樣只加 view。

-- migrate:up

create view notifications as
select
    q.payload ->> 'notification_id'                 as notification_id,
    q.session_id,
    q.user_id,
    u.name                                          as customer_name,
    q.payload -> 'to'                               as to_contact,
    q.payload ->> 'text'                            as text,
    q.occurred_at                                   as queued_at,
    coalesce((
        select jsonb_agg(jsonb_build_object(
                   'channel', s.payload ->> 'channel',
                   'status',  case s.type when 'notification.sent' then 'sent' else 'failed' end,
                   'error',   s.payload ->> 'error',
                   'at',      s.occurred_at) order by s.seq)
        from events s
        where s.type in ('notification.sent', 'notification.failed')
          and s.payload ->> 'notification_id' = q.payload ->> 'notification_id'
    ), '[]'::jsonb)                                 as deliveries
from events q
join users u on u.id = q.user_id
where q.type = 'notification.queued';

-- migrate:down

drop view if exists notifications;
