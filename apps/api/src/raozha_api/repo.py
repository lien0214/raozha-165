"""資料庫存取（users、events 與 views）。同步 psycopg；在 async 路由裡用 asyncio.to_thread 呼叫。"""

from __future__ import annotations

import uuid
from datetime import date
from functools import lru_cache

from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from . import rules as R
from .config import settings

TODAY = date(2026, 11, 28)  # 模擬資料的「今天」（db/seed/generate.py 的 TODAY）
SUPERVISOR_ID = "S0004"


@lru_cache(maxsize=1)
def pool() -> ConnectionPool:
    return ConnectionPool(settings.database_url, min_size=1, max_size=5, kwargs={"row_factory": dict_row}, open=True)


def mask(no: str) -> str:
    return f"{no[:3]}-***-{no[-4:]}" if no and len(no) > 7 else no


def age(birth: date | None) -> int | None:
    if not birth:
        return None
    return TODAY.year - birth.year - ((TODAY.month, TODAY.day) < (birth.month, birth.day))


# ---------------------------------------------------------------- 客戶


def list_customers(q: str = "") -> list[dict]:
    sql = """
        select u.id, u.name, u.gender, u.birth_date, u.language, u.area, u.profile,
               b.max_outflow_365d, b.outflow_count_365d
        from users u left join customer_baselines b on b.user_id = u.id
        where u.kind = 'customer' and (%(q)s = '' or u.name like '%%' || %(q)s || '%%' or u.id = upper(%(q)s))
        order by u.birth_date asc nulls last, u.id
    """
    with pool().connection() as c:
        rows = c.execute(sql, {"q": q.strip()}).fetchall()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "gender": r["gender"],
            "age": age(r["birth_date"]),
            "language": r["language"],
            "area": r["area"],
            "lives_alone": r["profile"].get("lives_alone", False),
            "has_time_deposit": any(a["type"] == "time_deposit" for a in r["profile"].get("accounts", [])),
        }
        for r in rows
    ]


def get_customer(customer_id: str) -> dict | None:
    with pool().connection() as c:
        u = c.execute("select * from users where id = %s and kind = 'customer'", (customer_id,)).fetchone()
        if not u:
            return None
        rel_ids = [r["user_id"] for r in u["profile"].get("relatives", [])]
        rels = {r["id"]: r for r in c.execute("select * from users where id = any(%s)", (rel_ids,)).fetchall()}
        bal = c.execute("select account, balance from account_balances where user_id = %s", (customer_id,)).fetchall()
    balances = {b["account"]: float(b["balance"] or 0) for b in bal}
    relatives = []
    for r in u["profile"].get("relatives", []):
        ru = rels.get(r["user_id"])
        if not ru:
            continue
        acct = (ru["profile"].get("accounts") or [{}])[0]
        relatives.append(
            {
                "id": ru["id"],
                "name": ru["name"],
                "relation": r["relation"],
                "designated": bool(r.get("designated_contact")),
                "age": age(ru["birth_date"]),
                "phone": ru["phone_masked"],
                "account": mask(acct.get("no", "")),
            }
        )
    designated = next(
        ({"name": r["name"], "relation": r["relation"], "phone": r["phone"]} for r in relatives if r["designated"]),
        None,
    )
    return {
        "id": u["id"],
        "name": u["name"],
        "gender": u["gender"],
        "age": age(u["birth_date"]),
        "language": u["language"],
        "area": u["area"],
        "lives_alone": u["profile"].get("lives_alone", False),
        "digital_literacy": u["profile"].get("digital_literacy"),
        "accounts": [
            {"no": mask(a["no"]), "type": a["type"], "balance": balances.get(a["no"], 0.0)}
            for a in u["profile"].get("accounts", [])
        ],
        "relatives": relatives,
        "designated": designated,
    }


def payee_options(customer_id: str) -> list[dict]:
    """可選的收款人：客戶有帳戶的家人＋所有收款帳戶（公司與個人），附列管狀態與往來次數。"""
    sql = """
        with me as (select profile from users where id = %(c)s),
        fam as (
            select (r->>'user_id') as id, r->>'relation' as relation
            from me, jsonb_array_elements(me.profile->'relatives') r
        )
        select u.id, u.name, u.kind, u.profile, fam.relation,
               coalesce(cs.status, 'normal') as status, coalesce(ft.times, 0) as times
        from users u
        left join fam on fam.id = u.id
        left join counterparty_status cs on cs.user_id = u.id
        left join first_transfers ft on ft.user_id = %(c)s and ft.counterparty_id = u.id
        where (u.kind = 'counterparty' or fam.id is not null) and u.profile ? 'accounts'
        order by (fam.id is null), u.kind, u.id
    """
    with pool().connection() as c:
        rows = c.execute(sql, {"c": customer_id}).fetchall()
    return [
        {
            "id": r["id"],
            "name": r["name"],
            "kind": r["kind"],
            "category": r["profile"].get("category", "personal" if r["kind"] == "relative" else None),
            "relation": r["relation"],
            "account": mask(r["profile"]["accounts"][0]["no"]),
            "status": r["status"],
            "times": r["times"],
        }
        for r in rows
    ]


# ---------------------------------------------------------------- 交易評估


def assess(customer: dict, txn_in: dict) -> tuple[dict, list[dict]]:
    """交易進來時的觸發規則與唯讀查詢。回傳 (txn, lookups)。"""
    amount = float(txn_in["amount"])
    kind = txn_in.get("type", "transfer")
    source = txn_in.get("source", "savings")
    payee = None
    if kind == "transfer":
        payee = next((p for p in payee_options(customer["id"]) if p["id"] == txn_in.get("payee_id")), None)
        if payee is None:
            raise ValueError("unknown payee")
    with pool().connection() as c:
        prof = c.execute("select profile from users where id = %s", (customer["id"],)).fetchone()["profile"]
        bal = {
            r["account"]: float(r["balance"] or 0)
            for r in c.execute("select account, balance from account_balances where user_id = %s", (customer["id"],))
        }
        b = c.execute("select * from customer_baselines where user_id = %s", (customer["id"],)).fetchone() or {}
        cares = c.execute(
            "select count(*) as n from events where user_id = %s and type = 'care_check.recorded'", (customer["id"],)
        ).fetchone()
    sav = next((a["no"] for a in prof.get("accounts", []) if a["type"] == "savings"), None)
    td = next((a["no"] for a in prof.get("accounts", []) if a["type"] == "time_deposit"), None)
    if sav is None or (source == "time_deposit" and td is None):
        raise ValueError("no such account")
    available = bal.get(sav, 0.0) + (bal.get(td, 0.0) if source == "time_deposit" else 0.0)
    if amount > available:
        raise ValueError(f"insufficient funds (available {int(available)})")
    mx = float(b.get("max_outflow_365d") or 0)
    p95 = float(b.get("p95_outflow_365d") or 0)
    patterns: list[str] = []
    signals: list[dict] = []
    if (customer.get("age") or 0) >= 65 and amount >= 30_000:
        signals.append({"code": "ELDER_CARE", "label": "65 歲以上、3 萬元以上：依範本關懷提問"})
    if payee and payee["times"] == 0:
        patterns.append("FIRST_BENEFICIARY")
    if source == "time_deposit":
        patterns.append("TD_TERMINATION")
    if amount > max(3 * p95, mx, 30_000):
        patterns.append("LARGE_AMOUNT")
    if payee and payee["status"] in ("alert", "suspicious"):
        patterns.append("MULE_SIGNALS")
    signals += [{"code": p, "label": R.PATTERNS[p][0]} for p in patterns]
    txn = {
        "type": kind,
        "amount": amount,
        "source": source,
        "payee": payee,
        "first": bool(payee and payee["times"] == 0),
        "times": payee["times"] if payee else 0,
        "patterns": patterns,
        "signals": signals,
        "baseline": {"max": mx, "p95": p95, "count": int(b.get("outflow_count_365d") or 0)},
        # 入帳用（真的帳號，不給前端看）
        "ledger": {
            "savings": sav,
            "savings_balance": bal.get(sav, 0.0),
            "time_deposit": td if source == "time_deposit" else None,
            "td_balance": bal.get(td, 0.0) if source == "time_deposit" else 0.0,
            "to_account": payee and payee_account(payee["id"]),
        },
    }
    lookups = [
        {
            "name": "get_customer_baseline",
            "args": f"customer={customer['id']}, days=365",
            "res": f"近一年流出 {txn['baseline']['count']} 筆，單筆最高 NT$ {int(mx):,}",
        },
        {
            "name": "get_prior_care_cases",
            "args": f"customer={customer['id']}",
            "res": f"過去關懷提問記錄 {cares['n'] if cares else 0} 筆",
        },
    ]
    if payee:
        st = {"alert": "已列警示帳戶", "suspicious": "列為疑似人頭帳戶", "normal": "未列管"}[payee["status"]]
        lookups.append(
            {
                "name": "check_beneficiary_account",
                "args": f"account={payee['account']}",
                "res": f"{payee['name']}：{st}；{'首次往來' if payee['times'] == 0 else f'往來過 {payee["times"]} 次'}",
            }
        )
    return txn, lookups


def payee_account(user_id: str) -> str | None:
    with pool().connection() as c:
        r = c.execute("select profile from users where id = %s", (user_id,)).fetchone()
    return ((r or {}).get("profile", {}).get("accounts") or [{}])[0].get("no")


# ---------------------------------------------------------------- 服務之後的工作（views 見 db/migrations/0002）


def _rows(sql: str, args: tuple = ()) -> list[dict]:
    with pool().connection() as c:
        return c.execute(sql, args).fetchall()


def list_followups(status: str | None = None) -> list[dict]:
    return _rows(
        "select * from followups where (%s::text is null or status = %s) order by status desc, due_at",
        (status, status),
    )


def get_followup(followup_id: str) -> dict | None:
    r = _rows("select * from followups where followup_id = %s", (followup_id,))
    return r[0] if r else None


def list_reports(status: str | None = None) -> list[dict]:
    return _rows(
        "select * from report_drafts where (%s::text is null or status = %s) order by drafted_at desc",
        (status, status),
    )


def get_report(report_id: str) -> dict | None:
    r = _rows("select * from report_drafts where report_id = %s", (report_id,))
    return r[0] if r else None


def list_notifications(limit: int = 50) -> list[dict]:
    return _rows("select * from notifications order by queued_at desc limit %s", (limit,))


def list_transactions(limit: int = 50) -> list[dict]:
    return _rows("select * from counter_transactions order by started_at desc limit %s", (limit,))


def insights() -> dict:
    return {
        "patterns": _rows("select * from pattern_outcomes order by code, outcome"),
        "proposals": _rows("select * from proposal_feedback order by tool"),
        "cases": _rows(
            """select
                 count(*) filter (where type = 'case_proposal.created') as proposed,
                 count(*) filter (where type = 'case.created')          as opened,
                 count(*) filter (where type = 'case_proposal.declined') as declined
               from events where type in ('case_proposal.created', 'case.created', 'case_proposal.declined')"""
        )[0],
        "transactions": _rows(
            "select status, count(*) as n, sum(amount) as amount from counter_transactions group by status"
        ),
    }


def insert_event(type_: str, user_id: str, actor_id: str | None, session_id: str | None, payload: dict) -> None:
    """服務之外的單筆事件（例如完成電話關懷、送出通報）。"""
    with pool().connection() as c:
        c.execute(
            "insert into events (event_id, type, user_id, actor_id, channel, session_id, occurred_at, payload) "
            "values (%s, %s, %s, %s, 'system', %s, now(), %s)",
            (str(uuid.uuid4()), type_, user_id, actor_id, session_id, Jsonb(payload)),
        )


# ---------------------------------------------------------------- events


def insert_events(
    session_id: str, customer_id: str, teller_id: str, events: list[dict], channel: str = "counter"
) -> None:
    actor_id = {"teller": teller_id, "customer": customer_id, "supervisor": SUPERVISOR_ID}
    rows = [
        (
            str(uuid.uuid4()),
            e["type"],
            customer_id,
            actor_id.get(e["actor"]),
            channel,
            session_id,
            e["t"],
            Jsonb({**e["payload"], "_actor": e["actor"]}),
        )
        for e in events
    ]
    with pool().connection() as c, c.cursor() as cur:
        cur.executemany(
            "insert into events (event_id, type, user_id, actor_id, channel, session_id, occurred_at, payload) "
            "values (%s, %s, %s, %s, %s, %s, to_timestamp(%s), %s)",
            rows,
        )


def load_open_session(counter: str) -> list[dict] | None:
    """伺服器重啟後：找這個櫃台最後一個還沒結束的 session，回傳它的 events。"""
    with pool().connection() as c:
        s = c.execute(
            """select session_id from events
               where type = 'session.started' and payload->>'counter' = %s
                 and session_id not in (select session_id from events where type = 'session.closed' and session_id is not null)
               order by seq desc limit 1""",
            (counter,),
        ).fetchone()
        if not s:
            return None
        rows = c.execute(
            "select type, extract(epoch from occurred_at)::float8 as t, payload from events where session_id = %s order by seq",
            (s["session_id"],),
        ).fetchall()
    out = []
    for r in rows:
        p = dict(r["payload"])
        actor = p.pop("_actor", "system")
        out.append({"type": r["type"], "actor": actor, "t": r["t"], "payload": p})
    return out


def load_session_events(session_id: str) -> list[dict]:
    """一個服務的所有事件（逐字稿匯出、封存用）。"""
    with pool().connection() as c:
        rows = c.execute(
            "select type, extract(epoch from occurred_at)::float8 as t, payload from events where session_id = %s order by seq",
            (session_id,),
        ).fetchall()
    out = []
    for r in rows:
        p = dict(r["payload"])
        actor = p.pop("_actor", "system")
        out.append({"type": r["type"], "actor": actor, "t": r["t"], "payload": p})
    return out
