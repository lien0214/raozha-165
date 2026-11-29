"""schema 整合測試：在 compose 的 Postgres 開一個臨時資料庫，套用 migration，跑完刪掉。

需要：make up（db 在 localhost:5432）
執行：make test-db
"""

import json
import os
import uuid
from pathlib import Path

import psycopg
import pytest

ADMIN_URL = os.environ.get("RAOZHA_TEST_ADMIN_URL", "postgresql://raozha:raozha-dev@localhost:5432/postgres")
MIGRATIONS = sorted((Path(__file__).resolve().parents[1] / "migrations").glob("*.sql"))


def up_sql(path: Path) -> str:
    return path.read_text().split("-- migrate:down")[0]


def down_sql(path: Path) -> str:
    return path.read_text().split("-- migrate:down")[1]


@pytest.fixture(scope="module")
def dburl():
    name = f"raozha_test_{uuid.uuid4().hex[:8]}"
    try:
        admin = psycopg.connect(ADMIN_URL, autocommit=True, connect_timeout=3)
    except psycopg.OperationalError as e:
        pytest.skip(f"Postgres 沒開（先 make up）：{e}")
    admin.execute(f"create database {name}")
    url = ADMIN_URL.rsplit("/", 1)[0] + "/" + name
    with psycopg.connect(url) as c:
        for m in MIGRATIONS:
            c.execute(up_sql(m))
    yield url
    admin.execute(f"drop database {name} with (force)")
    admin.close()


@pytest.fixture
def db(dburl):
    """每個測試一個 transaction，結束 rollback，測試之間互不影響。"""
    with psycopg.connect(dburl) as c:
        c.execute("begin")
        yield c
        c.rollback()


def user(db, id, kind="customer", **profile):
    db.execute("insert into users (id, kind, name, profile) values (%s, %s, %s, %s)", (id, kind, f"測試{id}", json.dumps(profile)))


def event(db, type, user_id, at, **payload):
    db.execute(
        "insert into events (event_id, type, user_id, occurred_at, payload) values (%s, %s, %s, %s, %s) returning seq",
        (str(uuid.uuid4()), type, user_id, at, json.dumps(payload)),
    )


def one(db, sql, *args):
    return db.execute(sql, args).fetchone()


# ---------------------------------------------------------------- 約束


def test_events_append_only(db):
    user(db, "C1")
    event(db, "deposit", "C1", "2026-01-01", account="A", amount=100, direction="in")
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
        db.execute("update events set type = 'x'")


def test_events_no_delete(db):
    user(db, "C1")
    event(db, "deposit", "C1", "2026-01-01", account="A", amount=100, direction="in")
    with pytest.raises(psycopg.errors.RaiseException, match="append-only"):
        db.execute("delete from events")


def test_users_must_be_synthetic(db):
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("insert into users (id, kind, name, synthetic) values ('X', 'customer', 'x', false)")


@pytest.mark.parametrize(
    "kind,gender,language",
    [
        ("alien", None, None),  # kind 不在清單
        ("customer", "X", None),  # gender 不在清單
        ("customer", None, "fr"),  # language 不在清單
    ],
)
def test_users_enums(db, kind, gender, language):
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute("insert into users (id, kind, name, gender, language) values ('X', %s, 'x', %s, %s)", (kind, gender, language))


def test_event_channel_enum(db):
    user(db, "C1")
    with pytest.raises(psycopg.errors.CheckViolation):
        db.execute(
            "insert into events (event_id, type, user_id, channel, occurred_at) values (%s, 't', 'C1', 'fax', now())", (str(uuid.uuid4()),)
        )


def test_event_id_dedupe(db):
    user(db, "C1")
    eid = str(uuid.uuid4())
    db.execute("insert into events (event_id, type, user_id, occurred_at) values (%s, 't', 'C1', now())", (eid,))
    with pytest.raises(psycopg.errors.UniqueViolation):
        db.execute("insert into events (event_id, type, user_id, occurred_at) values (%s, 't', 'C1', now())", (eid,))


def test_event_user_fk(db):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        event(db, "deposit", "NOPE", "2026-01-01")


# ---------------------------------------------------------------- views


def test_account_balances(db):
    user(db, "C1")
    event(db, "balance.carried_forward", "C1", "2026-01-01", account="A", amount=1000, direction="in")
    event(db, "withdrawal", "C1", "2026-01-02", account="A", amount=300, direction="out")
    event(db, "deposit", "C1", "2026-01-03", account="B", amount=50, direction="in")
    event(db, "session.started", "C1", "2026-01-04")  # 非金流事件不影響餘額
    rows = dict(db.execute("select account, balance from account_balances where user_id='C1'").fetchall())
    assert rows == {"A": 700, "B": 50}


def test_customer_baselines(db):
    user(db, "C1")
    for i, amt in enumerate([1000, 2000, 3000, 4000, 100000]):
        event(db, "withdrawal", "C1", f"2026-03-0{i + 1}", account="A", amount=amt, direction="out")
    event(db, "withdrawal", "C1", "2024-01-01", account="A", amount=999999, direction="out")  # 超過 365 天，不算
    n, mx, transfers = one(
        db, "select outflow_count_365d, max_outflow_365d, transfer_count_365d from customer_baselines where user_id='C1'"
    )
    assert (n, mx, transfers) == (5, 100000, 0)


def test_counterparty_status_latest_flag_wins(db):
    user(db, "P1", "counterparty", accounts=[{"no": "901-1", "bank_code": "901"}])
    user(db, "P2", "counterparty", accounts=[{"no": "902-1", "bank_code": "902"}])
    event(db, "account.flagged", "P1", "2026-01-01", status="suspicious")
    event(db, "account.flagged", "P1", "2026-02-01", status="alert", source="165")
    rows = {r[0]: r[1:] for r in db.execute("select user_id, status, account, source from counterparty_status").fetchall()}
    assert rows["P1"] == ("alert", "901-1", "165")
    assert rows["P2"] == ("normal", "902-1", None)


def test_counterparty_unflag(db):
    user(db, "P1", "counterparty", accounts=[{"no": "901-1"}])
    event(db, "account.flagged", "P1", "2026-01-01", status="alert")
    db.execute(
        "insert into events (event_id, type, user_id, occurred_at, payload) values (%s, 'account.unflagged', 'P1', '2026-03-01', '{\"status\":\"normal\"}')",
        (str(uuid.uuid4()),),
    )
    assert one(db, "select status from counterparty_status where user_id='P1'")[0] == "normal"


def test_first_transfers(db):
    user(db, "C1")
    user(db, "P1", "counterparty")
    event(db, "transfer", "C1", "2026-05-01", account="A", amount=10, direction="out", counterparty_id="P1")
    event(db, "transfer", "C1", "2026-03-01", account="A", amount=10, direction="out", counterparty_id="P1")
    first_at, times = one(db, "select first_at::date::text, times from first_transfers where user_id='C1' and counterparty_id='P1'")
    assert (first_at, times) == ("2026-03-01", 2)


# ---------------------------------------------------------------- 0002：服務之後的工作


def sev(db, type, user_id, session, at, **payload):
    db.execute(
        "insert into events (event_id, type, user_id, session_id, occurred_at, payload) values (%s, %s, %s, %s, %s, %s)",
        (str(uuid.uuid4()), type, user_id, session, at, json.dumps(payload)),
    )


def test_counter_transactions_latest_status(db):
    user(db, "C1")
    sev(db, "session.started", "C1", "S1", "2026-11-28 10:00+08", counter="03", txn={"type": "transfer", "amount": 500})
    assert one(db, "select status from counter_transactions where session_id = 'S1'")[0] == "pending"
    sev(db, "transaction.held", "C1", "S1", "2026-11-28 10:05+08", by="teller")
    sev(db, "transaction.posted", "C1", "S1", "2026-11-28 10:09+08", by="supervisor")
    assert one(db, "select status, decided_by from counter_transactions where session_id = 'S1'") == ("posted", "supervisor")


def test_followups_open_then_done(db):
    user(db, "C1")
    sev(db, "followup.scheduled", "C1", "S1", "2026-11-28 10:00+08", followup_id="FU-S1", due_at="2026-12-01T02:00:00+00:00")
    assert one(db, "select status from followups")[0] == "open"
    sev(db, "followup.completed", "C1", "S1", "2026-12-01 10:00+08", followup_id="FU-S1", result="no_answer")
    assert one(db, "select status, result from followups") == ("done", "no_answer")


def test_report_drafts_and_feedback(db):
    user(db, "C1")
    sev(db, "report.drafted", "C1", "S1", "2026-11-28 10:00+08", report_id="R1", amount=1000, text="草稿", payee={})
    sev(db, "report.submitted", "C1", "S1", "2026-11-28 10:30+08", report_id="R1", text="定稿")
    assert one(db, "select status from report_drafts")[0] == "submitted"
    sev(db, "case_pattern.submitted", "C1", "S1", "2026-11-28 10:00+08", patterns=["SECRECY", "SAFE_ACCOUNT"], outcome="withdrew")
    assert one(db, "select count(*) from pattern_outcomes where outcome = 'withdrew'")[0] == 2
    sev(db, "tool.proposed", "C1", "S1", "2026-11-28 10:00+08", id="tc4", name="dial_165_speaker")
    sev(db, "tool.rejected", "C1", "S1", "2026-11-28 10:01+08", tool_id="tc4")
    assert one(db, "select proposed, approved, rejected from proposal_feedback") == (1, 0, 1)


# ---------------------------------------------------------------- migration down


def test_migration_down_then_up(dburl):
    with psycopg.connect(dburl, autocommit=True) as c:
        for m in reversed(MIGRATIONS):
            c.execute(down_sql(m))
        assert one(c, "select count(*) from information_schema.tables where table_schema='public'")[0] == 0
        for m in MIGRATIONS:
            c.execute(up_sql(m))
        # views：0001 有 4 個、0002 有 5 個、0003 有 1 個、0004 有 4 個
        assert one(c, "select count(*) from information_schema.views where table_schema='public'")[0] == 14
