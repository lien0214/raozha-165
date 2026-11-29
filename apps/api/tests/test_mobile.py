"""手機銀行（模擬）→ 暫停規則 → 待撥電話 → 電話服務（需要資料庫）。"""

import itertools

import pytest
from fastapi.testclient import TestClient
from test_workflows import recv_state, savings

from raozha_api import hold_rules, main
from raozha_api import hub as hubmod

codes = itertools.count(1)


@pytest.fixture
def client():
    main.hub = hubmod.Hub()
    from raozha_api import mobile

    mobile.hub = main.hub
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def code():
    return f"M{next(codes):02d}"


def calm_customers(client, min_age=0, max_age=200):
    """沒有有效跨通路標記的客戶（資料庫會累積前面測試留下的標記）。"""
    for c in client.get("/api/customers").json():
        if min_age <= (c["age"] or 0) <= max_age and not client.get(f"/api/customers/{c['id']}/risk").json()["active"]:
            yield client.get(f"/api/customers/{c['id']}").json()


# ---------------------------------------------------------------- 規則（不需要資料庫）


def txn(**kw):
    base = {"amount": 50_000, "payee": {"id": "P0020", "name": "王小明", "category": "personal"}, "first": True}
    return {**base, "patterns": kw.pop("patterns", []), "baseline": {"max": 10_000}, **kw}


def codes_of(hits):
    return [h["code"] for h in hits]


def test_rules_each_have_basis_and_source():
    for r in hold_rules.RULES.values():
        assert r.basis and r.source and r.label


def test_rule_elder_first_large():
    old, young = {"id": "C1", "age": 72}, {"id": "C2", "age": 45}
    t = txn(patterns=["FIRST_BENEFICIARY", "LARGE_AMOUNT"])
    assert codes_of(hold_rules.evaluate(old, t, None, None)) == ["ELDER_NEW_LARGE"]
    assert hold_rules.evaluate(young, t, None, None) == []
    assert hold_rules.evaluate(old, txn(patterns=["FIRST_BENEFICIARY"]), None, None) == []


def test_rule_counter_flags():
    c = {"id": "C1", "age": 40}
    assert codes_of(hold_rules.evaluate(c, txn(amount=500, first=False), {"level": "hold"}, None)) == ["COUNTER_HOLD"]
    watch = {"level": "watch", "payee_id": "P0020"}
    assert codes_of(hold_rules.evaluate(c, txn(amount=500, first=False), watch, None)) == ["COUNTER_WATCH"]
    other = {"level": "watch", "payee_id": "P0099"}
    assert hold_rules.evaluate(c, txn(amount=500, first=False), other, None) == []
    assert codes_of(hold_rules.evaluate(c, txn(amount=30_000, first=True), other, None)) == ["COUNTER_WATCH"]


def test_rule_payee_many_ignores_self_and_business():
    c = {"id": "C1", "age": 40}
    assert hold_rules.evaluate(c, txn(), None, {"customer_ids": ["C1"]}) == []
    assert codes_of(hold_rules.evaluate(c, txn(), None, {"customer_ids": ["C1", "C7"]})) == ["PAYEE_MANY"]
    biz = txn(payee={"id": "P0001", "name": "建設", "category": "business"})
    assert hold_rules.evaluate(c, biz, None, {"customer_ids": ["C7"]}) == []


# ---------------------------------------------------------------- 端到端（需要資料庫）


@pytest.mark.usefixtures("need_db")
def test_small_transfer_to_family_posts_immediately(client):
    cust = next(c for c in calm_customers(client) if any(p["relation"] for p in c["payees"]))
    fam = next(p for p in cust["payees"] if p["relation"])
    before = savings(client, cust["id"])
    r = client.post(
        f"/api/mobile/{cust['id']}/transfers", json={"payee_id": fam["id"], "amount": 1200, "memo": "生活費"}
    )
    assert r.status_code == 201 and r.json()["status"] == "posted", r.json()
    assert savings(client, cust["id"]) == pytest.approx(before - 1200)
    home = client.get(f"/api/mobile/{cust['id']}/home").json()
    assert home["recent"][0]["amount"] == 1200 and home["recent"][0]["channel"] == "mobile"


@pytest.mark.usefixtures("need_db")
def test_alert_payee_is_held_then_phone_call_withdraws(client, code):
    cust = next(calm_customers(client, min_age=65))
    mule = next(p for p in cust["payees"] if p["kind"] == "counterparty" and p["status"] == "alert")
    before = savings(client, cust["id"])
    r = client.post(f"/api/mobile/{cust['id']}/transfers", json={"payee_id": mule["id"], "amount": 40_000})
    t = r.json()
    assert r.status_code == 201 and t["status"] == "review" and "打電話" in t["message"]
    assert savings(client, cust["id"]) == pytest.approx(before)  # 暫停：錢沒動
    task = next(x for x in client.get("/api/phone-tasks?status=open").json() if x["transfer_id"] == t["transfer_id"])
    assert "PAYEE_LISTED" in [h["code"] for h in task["rules"]]
    with client.websocket_connect(f"/api/counters/{code}/ws?role=teller") as teller:
        recv_state(teller)
        s = client.post(f"/api/phone-tasks/{task['task_id']}/start", json={"counter": code})
        assert s.status_code == 201
        assert client.post(f"/api/phone-tasks/{task['task_id']}/start", json={"counter": code}).status_code == 409
        while (v := recv_state(teller))["phase"] != "consent":
            pass
        assert v["channel"] == "phone"
        assert any("手機銀行暫停" in x["label"] for x in v["txn"]["signals"])
        teller.send_json({"cmd": "verbal_consent", "args": {"yes": True}})
        while recv_state(teller)["phase"] != "sop":
            pass
        teller.send_json({"cmd": "decide", "args": {"decision": "withdraw"}})
        while recv_state(teller)["txn_status"] != "cancelled":
            pass
    st = client.get(f"/api/mobile/{cust['id']}/transfers/{t['transfer_id']}").json()
    assert st["status"] == "cancelled" and "還在" in st["message"]
    assert savings(client, cust["id"]) == pytest.approx(before)


@pytest.mark.usefixtures("need_db")
def test_counter_withdrawal_flags_next_day_mobile_transfer(client, code):
    cust = next(c for c in calm_customers(client, min_age=65) if any(r["relation"] for r in c["relatives"]))
    payee = next(
        p for p in cust["payees"] if p["kind"] == "counterparty" and p["status"] == "normal" and p["times"] == 0
    )
    with (
        client.websocket_connect(f"/api/counters/{code}/ws?role=teller") as teller,
        client.websocket_connect(f"/api/counters/{code}/ws?role=customer") as customer,
    ):
        recv_state(customer)
        client.post(
            f"/api/counters/{code}/sessions",
            json={"customer_id": cust["id"], "txn": {"type": "transfer", "amount": 80_000, "payee_id": payee["id"]}},
        )
        while recv_state(customer)["screen"] != "consent":
            pass
        customer.send_json({"cmd": "consent", "args": {"yes": True}})
        while recv_state(teller)["phase"] != "sop":
            pass
        customer.send_json({"cmd": "say", "args": {"text": "檢察官說錢要先放到監管帳戶，不能跟家人講"}})
        while recv_state(teller)["level"] < 2:
            pass
        teller.send_json({"cmd": "decide", "args": {"decision": "withdraw"}})
        while (v := recv_state(teller))["txn_status"] != "cancelled":
            pass
        teller.send_json({"cmd": "close", "args": v["close_draft"]})
        while recv_state(teller)["phase"] != "closed":
            pass
    risk = client.get(f"/api/customers/{cust['id']}/risk").json()
    assert risk["active"] and risk["level"] == "watch" and "SAFE_ACCOUNT" in risk["reasons"]
    # 隔天改用手機銀行，轉一小筆給同一個帳戶 → 暫停
    r = client.post(f"/api/mobile/{cust['id']}/transfers", json={"payee_id": payee["id"], "amount": 5000})
    assert r.json()["status"] == "review"
    task = next(x for x in client.get("/api/phone-tasks").json() if x["transfer_id"] == r.json()["transfer_id"])
    assert "COUNTER_WATCH" in [h["code"] for h in task["rules"]] and "臨櫃關懷" in task["context"]
    # 主管解除後放行
    assert (
        client.post(f"/api/customers/{cust['id']}/risk/clear", json={"reason": "電話確認客戶安全"}).status_code == 200
    )
    assert not client.get(f"/api/customers/{cust['id']}/risk").json()["active"]


@pytest.mark.usefixtures("need_db")
def test_mobile_lookup_and_validation(client):
    cust = next(calm_customers(client))
    assert client.get(f"/api/mobile/{cust['id']}/payees/lookup?account=123").status_code == 404
    from raozha_api import repo

    p = next(x for x in cust["payees"] if x["kind"] == "counterparty")
    raw = repo.payee_account(p["id"])  # 例如 902-6090787587（有連字號）
    for typed in (raw, raw.replace("-", "")):
        r = client.get(f"/api/mobile/{cust['id']}/payees/lookup", params={"account": typed})
        assert r.status_code == 200 and r.json()["id"] == p["id"]
    assert (
        client.post(f"/api/mobile/{cust['id']}/transfers", json={"payee_id": "NOPE", "amount": 10}).status_code == 422
    )
    assert client.post(f"/api/mobile/{cust['id']}/transfers", json={"payee_id": "x", "amount": -1}).status_code == 422
    assert len(client.get("/api/hold-rules").json()) == len(hold_rules.RULES)
