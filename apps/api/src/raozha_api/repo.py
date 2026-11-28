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
        b = c.execute("select * from customer_baselines where user_id = %s", (customer["id"],)).fetchone() or {}
        cares = c.execute(
            "select count(*) as n from events where user_id = %s and type = 'care_check.recorded'", (customer["id"],)
        ).fetchone()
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
            "res": f"過去關懷提問紀錄 {cares['n'] if cares else 0} 筆",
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


# ---------------------------------------------------------------- events


def insert_events(session_id: str, customer_id: str, teller_id: str, events: list[dict]) -> None:
    actor_id = {"teller": teller_id, "customer": customer_id, "supervisor": SUPERVISOR_ID}
    rows = [
        (
            str(uuid.uuid4()),
            e["type"],
            customer_id,
            actor_id.get(e["actor"]),
            "counter",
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
