"""API 整合測試：模擬資料庫＋WebSocket，行員與客戶兩個連線走完一次服務。"""

import itertools
import json

import pytest
from fastapi.testclient import TestClient

from raozha_api import hub as hubmod
from raozha_api import main

pytestmark = pytest.mark.usefixtures("need_db")
codes = itertools.count(1)


@pytest.fixture
def client():
    main.hub = hubmod.Hub()  # 每個測試一個乾淨的 hub（等於重開伺服器）
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def code():
    return f"T{next(codes):02d}"


def elder_with_td(client) -> dict:
    """找一位 65 歲以上、有定存、有家人的客戶。"""
    for c in client.get("/api/customers").json():
        if c["age"] >= 65 and c["has_time_deposit"]:
            d = client.get(f"/api/customers/{c['id']}").json()
            if any(r["relation"] in ("外孫", "孫子", "兒子", "女兒") for r in d["relatives"]):
                return d
    raise AssertionError("seed 裡沒有符合的客戶")


def recv_state(ws) -> dict:
    while True:
        m = ws.receive_json()
        if m["type"] == "state":
            return m
        if m["type"] == "error":
            raise AssertionError(m["msg"])


def test_customers_list_and_detail(client):
    rows = client.get("/api/customers").json()
    assert len(rows) == 100
    assert rows[0]["age"] >= rows[-1]["age"]  # 年長的排前面
    d = client.get(f"/api/customers/{rows[0]['id']}").json()
    assert d["accounts"] and all("***" in a["no"] for a in d["accounts"])
    assert any(p["kind"] == "counterparty" for p in d["payees"])
    assert client.get("/api/customers/NOPE").status_code == 404


def test_meta(client):
    m = client.get("/api/meta").json()
    assert "客戶已提供合理說明" in m["decline_reasons"]


def test_start_assess_signals(client, code):
    cust = elder_with_td(client)
    mule = next(p for p in cust["payees"] if p["kind"] == "counterparty" and p["status"] == "alert")
    r = client.post(
        f"/api/counters/{code}/sessions",
        json={
            "customer_id": cust["id"],
            "txn": {"type": "transfer", "amount": 800000, "source": "time_deposit", "payee_id": mule["id"]},
        },
    )
    assert r.status_code == 201
    v = client.get(f"/api/counters/{code}").json()["teller"]
    codes_ = {s["code"] for s in v["txn"]["signals"]}
    assert {"ELDER_CARE", "FIRST_BENEFICIARY", "TD_TERMINATION", "LARGE_AMOUNT", "MULE_SIGNALS"} <= codes_
    assert [t["name"] for t in v["tools"]] == [
        "get_customer_baseline",
        "get_prior_care_cases",
        "check_beneficiary_account",
    ]
    # 同一櫃台不能同時開兩個
    r2 = client.post(
        f"/api/counters/{code}/sessions",
        json={"customer_id": cust["id"], "txn": {"type": "withdrawal", "amount": 1000}},
    )
    assert r2.status_code == 409


def test_bad_payee_rejected(client, code):
    cust = elder_with_td(client)
    r = client.post(
        f"/api/counters/{code}/sessions",
        json={"customer_id": cust["id"], "txn": {"type": "transfer", "amount": 5000, "payee_id": "NOPE"}},
    )
    assert r.status_code == 422


def test_two_sockets_full_flow_and_restart(client, code):
    cust = elder_with_td(client)
    rel = next(r for r in cust["relatives"] if r["relation"] in ("外孫", "孫子", "兒子", "女兒"))
    mule = next(p for p in cust["payees"] if p["kind"] == "counterparty" and p["category"] == "personal")
    with (
        client.websocket_connect(f"/api/counters/{code}/ws?role=teller") as teller,
        client.websocket_connect(f"/api/counters/{code}/ws?role=customer") as customer,
    ):
        assert recv_state(customer)["view"]["screen"] == "standby"
        client.post(
            f"/api/counters/{code}/sessions",
            json={
                "customer_id": cust["id"],
                "txn": {"type": "transfer", "amount": 600000, "source": "time_deposit", "payee_id": mule["id"]},
            },
        )
        # 客戶螢幕先問錄音同意，客戶自己按
        while recv_state(customer)["view"]["screen"] != "consent":
            pass
        customer.send_json({"cmd": "consent", "args": {"yes": True}})
        while recv_state(teller)["view"]["phase"] != "listening":
            pass
        # 客戶說要給家人買房 → 收款人不是那位家人 → AI 提議開案
        customer.send_json({"cmd": "say", "args": {"text": f"要匯給我{rel['relation']}，他要買房子。"}})
        while not (v := recv_state(teller)["view"])["proposal"]["open"]:
            pass
        assert any(p["code"] == "PAYEE_MISMATCH" for p in v["patterns"])
        teller.send_json({"cmd": "accept_case"})
        while (v := recv_state(teller)["view"])["phase"] != "sop":
            pass
        assert v["case_id"]
        # 行員說「詐騙」→ 提醒；不合法的指令 → error
        teller.send_json({"cmd": "say", "args": {"text": "這很像詐騙耶"}})
        while not (v := recv_state(teller)["view"])["turns"] or not v["turns"][-1]["ban"]:
            pass
        teller.send_json({"cmd": "decide", "args": {"decision": "nope"}})
        assert teller.receive_json()["type"] == "error"
        session_id = v["session_id"]
        n_events = len(v["events"])

    # 伺服器重開：從資料庫的 events 重播，狀態一樣
    main.hub = hubmod.Hub()
    again = client.get(f"/api/counters/{code}").json()["teller"]
    assert again["session_id"] == session_id
    assert len(again["events"]) == n_events
    assert again["turns"][-1]["ban"] is True

    # 繼續：客戶決定不匯 → 撤回 → 結案
    with client.websocket_connect(f"/api/counters/{code}/ws?role=teller") as teller:
        recv_state(teller)
        with client.websocket_connect(f"/api/counters/{code}/ws?role=customer") as customer:
            recv_state(customer)
            customer.send_json({"cmd": "say", "args": {"text": "那我今天先不要匯了"}})
            while (v := recv_state(teller)["view"])["instr"]["mode"] != "decide":
                pass
            teller.send_json({"cmd": "decide", "args": {"decision": "withdraw"}})
            while recv_state(customer)["view"]["screen"] != "withdrawn":
                pass
            d = recv_state(teller)["view"]["close_draft"]
            teller.send_json({"cmd": "close", "args": d})
            while (v := recv_state(teller)["view"])["phase"] != "closed":
                pass
            assert v["outcome"] == "withdrew"
    # 結束後可以開下一位
    r = client.post(
        f"/api/counters/{code}/sessions",
        json={"customer_id": cust["id"], "txn": {"type": "withdrawal", "amount": 5000}},
    )
    assert r.status_code == 201


def test_ws_rejects_unknown_role_and_foreign_origin(client, code):
    from starlette.websockets import WebSocketDisconnect

    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(f"/api/counters/{code}/ws?role=hacker") as ws:
            ws.receive_json()
    with pytest.raises(WebSocketDisconnect):
        with client.websocket_connect(
            f"/api/counters/{code}/ws?role=teller", headers={"origin": "https://evil.example"}
        ) as ws:
            ws.receive_json()


def test_events_persisted_with_actors(client, code):
    import psycopg

    from raozha_api.config import settings

    cust = elder_with_td(client)
    client.post(
        f"/api/counters/{code}/sessions",
        json={"customer_id": cust["id"], "txn": {"type": "withdrawal", "amount": 50000}},
    )
    with client.websocket_connect(f"/api/counters/{code}/ws?role=customer") as customer:
        recv_state(customer)
        customer.send_json({"cmd": "consent", "args": {"yes": False}})
        recv_state(customer)
    sid = client.get(f"/api/counters/{code}").json()["teller"]["session_id"]
    with psycopg.connect(settings.database_url) as c:
        rows = c.execute(
            "select type, actor_id, payload from events where session_id = %s order by seq", (sid,)
        ).fetchall()
    assert rows[0][0] == "session.started" and rows[0][1] == "S0001"
    declined = next(r for r in rows if r[0] == "consent.declined")
    assert declined[1] == cust["id"] and declined[2]["_actor"] == "customer"
    assert json.dumps(rows[0][2]).count("mule") == 0  # 標準答案不會進 events
