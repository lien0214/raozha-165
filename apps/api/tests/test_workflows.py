"""服務之後的工作（需要資料庫）：交易真的入帳、後續關懷、通報草稿、SOP 回饋、8 個櫃台總覽。"""

import itertools

import pytest
from fastapi.testclient import TestClient

from raozha_api import hub as hubmod
from raozha_api import main

pytestmark = pytest.mark.usefixtures("need_db")
codes = itertools.count(1)


@pytest.fixture
def client():
    main.hub = hubmod.Hub()
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def code():
    return f"W{next(codes):02d}"


def recv_state(ws) -> dict:
    while True:
        m = ws.receive_json()
        if m["type"] == "state":
            return m["view"]
        if m["type"] == "error":
            raise AssertionError(m["msg"])


def pick(client, need_td=False) -> dict:
    for c in client.get("/api/customers").json():
        if c["age"] >= 65 and (c["has_time_deposit"] or not need_td):
            d = client.get(f"/api/customers/{c['id']}").json()
            if any(r["relation"] in ("外孫", "孫子", "兒子", "女兒") for r in d["relatives"]):
                return d
    raise AssertionError("seed 裡沒有符合的客戶")


def savings(client, cid: str) -> float:
    d = client.get(f"/api/customers/{cid}").json()
    return next(a["balance"] for a in d["accounts"] if a["type"] == "savings")


def test_counters_overview_lists_eight(client):
    rows = client.get("/api/counters").json()
    assert [r["code"] for r in rows[:8]] == [f"{i:02d}" for i in range(1, 9)]
    assert all(set(r) >= {"active", "phase", "review", "presence"} for r in rows)


def test_insufficient_funds_rejected(client, code):
    cust = pick(client)
    r = client.post(
        f"/api/counters/{code}/sessions",
        json={"customer_id": cust["id"], "txn": {"type": "withdrawal", "amount": 99_000_000}},
    )
    assert r.status_code == 422 and "insufficient" in r.json()["detail"]


def test_completed_transaction_changes_balance_and_history(client, code):
    cust = pick(client)
    payee = next(p for p in cust["payees"] if p["kind"] == "counterparty" and p["times"] == 0)
    before = savings(client, cust["id"])
    with (
        client.websocket_connect(f"/api/counters/{code}/ws?role=teller") as teller,
        client.websocket_connect(f"/api/counters/{code}/ws?role=customer") as customer,
    ):
        recv_state(customer)
        client.post(
            f"/api/counters/{code}/sessions",
            json={"customer_id": cust["id"], "txn": {"type": "transfer", "amount": 1234, "payee_id": payee["id"]}},
        )
        while recv_state(customer)["screen"] != "consent":
            pass
        customer.send_json({"cmd": "consent", "args": {"yes": False}})
        while recv_state(teller)["phase"] != "declined":
            pass
        teller.send_json({"cmd": "close", "args": {"outcome": "nc_done", "reason": "照常辦理"}})
        while (v := recv_state(teller))["phase"] != "closed":
            pass
        assert v["txn_status"] == "posted"
    assert savings(client, cust["id"]) == pytest.approx(before - 1234)
    # 下次再匯給同一人就不是「首次往來」
    again = next(p for p in client.get(f"/api/customers/{cust['id']}").json()["payees"] if p["id"] == payee["id"])
    assert again["times"] == 1
    tx = next(t for t in client.get("/api/transactions").json() if t["payee_id"] == payee["id"])
    assert tx["status"] == "posted"


def test_case_followups_reports_and_insights(client, code):
    cust = pick(client, need_td=True)
    rel = next(r for r in cust["relatives"] if r["relation"] in ("外孫", "孫子", "兒子", "女兒"))
    mule = next(p for p in cust["payees"] if p["kind"] == "counterparty" and p["status"] == "alert")
    before = savings(client, cust["id"])
    with (
        client.websocket_connect(f"/api/counters/{code}/ws?role=teller") as teller,
        client.websocket_connect(f"/api/counters/{code}/ws?role=customer") as customer,
    ):
        recv_state(customer)
        client.post(
            f"/api/counters/{code}/sessions",
            json={
                "customer_id": cust["id"],
                "txn": {"type": "transfer", "amount": 300000, "source": "time_deposit", "payee_id": mule["id"]},
            },
        )
        while recv_state(customer)["screen"] != "consent":
            pass
        customer.send_json({"cmd": "consent", "args": {"yes": True}})
        while recv_state(teller)["phase"] != "listening":
            pass
        customer.send_json({"cmd": "say", "args": {"text": f"要匯給我{rel['relation']}，他要買房子。"}})
        while not recv_state(teller)["proposal"]["open"]:
            pass
        teller.send_json({"cmd": "accept_case"})
        while recv_state(teller)["phase"] != "sop":
            pass
        teller.send_json({"cmd": "decide", "args": {"decision": "withdraw"}})
        while (v := recv_state(teller))["txn_status"] != "cancelled":
            pass
        d = v["close_draft"]
        assert "report" in d["follows"]
        teller.send_json({"cmd": "close", "args": d})
        while (v := recv_state(teller))["phase"] != "closed":
            pass
        sid = v["session_id"]
    assert savings(client, cust["id"]) == pytest.approx(before)  # 撤回：錢沒動

    # 3 天後電話關懷
    fu = next(f for f in client.get("/api/followups?status=open").json() if f["session_id"] == sid)
    r = client.post(
        f"/api/followups/{fu['followup_id']}/complete", json={"result": "reached_safe", "note": "客戶說錢還在"}
    )
    assert r.status_code == 200 and r.json()["status"] == "done"
    assert client.post(f"/api/followups/{fu['followup_id']}/complete", json={"result": "no_answer"}).status_code == 409

    # 警示帳戶通報草稿 → 主管送出
    rp = next(x for x in client.get("/api/reports?status=draft").json() if x["session_id"] == sid)
    assert mule["name"] in rp["text"] and rp["payee"]["status"] == "alert"
    r = client.post(f"/api/reports/{rp['report_id']}/submit", json={"text": rp["text"] + "\n主管已確認"})
    assert r.status_code == 200 and r.json()["status"] == "submitted"

    # SOP 回饋
    ins = client.get("/api/insights").json()
    assert any(p["code"] == "PAYEE_MISMATCH" and p["outcome"] == "withdrew" for p in ins["patterns"])
    assert ins["cases"]["opened"] >= 1
    assert any(t["status"] == "cancelled" for t in ins["transactions"])
