"""手機銀行（模擬）→ 暫停規則 → 待撥電話 → 電話服務（需要資料庫）。"""

import asyncio
import itertools
import json

import pytest
from fastapi.testclient import TestClient
from test_workflows import recv_state, savings

from raozha_api import asr as asrmod
from raozha_api import hold_rules, main
from raozha_api import hub as hubmod

codes = itertools.count(1)


@pytest.fixture
def client():
    main.hub = hubmod.Hub()
    from raozha_api import mobile

    mobile.hub = main.hub
    main.wire(main.hub)
    with TestClient(main.app) as c:
        yield c


@pytest.fixture
def code():
    return f"M{next(codes):02d}"


def recv_offer(ws) -> dict:
    """等行員端收到派單通知。"""
    while True:
        m = ws.receive_json()
        if m["type"] == "state" and m.get("offer"):
            return m["offer"]


def recv_audio(ws, seen: list | None = None) -> bytes:
    """收下一段音訊；中間的通話狀態訊息（例如逐字稿狀態）記到 seen。"""
    while True:
        m = ws.receive()
        if m.get("bytes") is not None:
            return m["bytes"]
        if seen is not None and m.get("text"):
            seen.append(json.loads(m["text"]))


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
    with (
        client.websocket_connect(f"/api/counters/{code}/ws?role=teller") as teller,
        client.websocket_connect(f"/api/mobile/{cust['id']}/ws") as phone,
    ):
        recv_state(teller)
        assert phone.receive_json()["state"] == "none"
        # 派單：閒置櫃台收到通知（舊的待撥電話排前面，略過到這一筆為止）
        while (o := recv_offer(teller))["task_id"] != task["task_id"]:
            client.post(f"/api/phone-tasks/{o['task_id']}/skip", json={"counter": code})
        assert o["amount"] == 40_000 and o["customer_name"] == cust["name"]
        assert (
            code
            in next(x for x in client.get("/api/phone-tasks?status=open").json() if x["task_id"] == task["task_id"])[
                "offered_to"
            ]
        )
        s = client.post(f"/api/phone-tasks/{task['task_id']}/accept", json={"counter": code})
        assert s.status_code == 201
        assert client.post(f"/api/phone-tasks/{task['task_id']}/accept", json={"counter": "Z9"}).status_code == 409
        # 客戶手機響鈴 → 接聽 → 雙向音訊
        ring = phone.receive_json()
        assert ring["state"] == "ringing" and ring["counter"] == code
        with client.websocket_connect(f"/api/counters/{code}/call") as line:
            assert line.receive_json()["state"] == "ringing"
            phone.send_json({"type": "answer"})
            assert phone.receive_json()["state"] == "connected"
            assert line.receive_json()["state"] == "connected"
            phone.send_bytes(b"\x01\x00" * 160)
            seen: list = []
            assert recv_audio(line, seen) == b"\x01\x00" * 160
            line.send_bytes(b"\x02\x00" * 160)
            assert recv_audio(phone) == b"\x02\x00" * 160
            # 還沒同意錄音 → 逐字稿等同意（不會把音訊送 ASR）
            assert all(x.get("asr") in ("off", "consent") for x in seen)
        while (v := recv_state(teller))["phase"] != "consent":
            pass
        assert v["channel"] == "phone"
        assert any("手機銀行暫停" in x["label"] for x in v["txn"]["signals"])
        teller.send_json({"cmd": "verbal_consent", "args": {"yes": True}})
        while recv_state(teller)["phase"] != "sop":
            pass
        teller.send_json({"cmd": "decide", "args": {"decision": "withdraw"}})
        while (v := recv_state(teller))["txn_status"] != "cancelled":
            pass
        teller.send_json({"cmd": "close", "args": v["close_draft"]})
        while (m := phone.receive_json())["state"] != "ended":  # 結案 → 掛斷
            pass
        assert m["ended_by"] == "system"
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
        while not recv_state(teller)["doubts"]:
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


def test_demo_accounts_lookup(client):
    groups = client.get("/api/mobile/demo-accounts").json()
    keys = [g["key"] for g in groups]
    assert "alert" in keys and "suspicious" in keys
    cid = client.get("/api/mobile/customers").json()[0]["id"]
    for g in groups:
        for a in g["accounts"]:
            p = client.get(f"/api/mobile/{cid}/payees/lookup", params={"account": a["account"]}).json()
            assert p["name"] == a["name"]
            if g["key"] in ("alert", "suspicious"):
                assert p["status"] == g["key"]


class PhoneASR:
    """假的 ASR：每收到一段音訊就回一句定稿。"""

    def __init__(self):
        self.q: asyncio.Queue = asyncio.Queue()

    async def send(self, data):
        if isinstance(data, bytes):
            await self.q.put(json.dumps({"type": "final", "text": "我兒子叫我匯去監管帳戶"}))
        else:
            await self.q.put(json.dumps({"type": "closed"}))

    def __aiter__(self):
        return self

    async def __anext__(self):
        return await self.q.get()

    async def close(self):
        pass


@pytest.mark.usefixtures("need_db")
def test_phone_call_audio_becomes_transcript_after_consent(client, code, monkeypatch):
    """通話 ↔ 逐字稿：同意錄音前音訊不進 ASR；同意後客戶的聲音變成逐字稿（source=phone）。"""

    async def fake_connect(url, **kw):
        return PhoneASR()

    monkeypatch.setattr(asrmod, "_connect", fake_connect)
    cust = next(calm_customers(client, min_age=65))
    mule = next(p for p in cust["payees"] if p["kind"] == "counterparty" and p["status"] == "alert")
    t = client.post(f"/api/mobile/{cust['id']}/transfers", json={"payee_id": mule["id"], "amount": 30_000}).json()
    task = next(x for x in client.get("/api/phone-tasks?status=open").json() if x["transfer_id"] == t["transfer_id"])
    with (
        client.websocket_connect(f"/api/counters/{code}/ws?role=teller") as teller,
        client.websocket_connect(f"/api/mobile/{cust['id']}/ws") as phone,
    ):
        recv_state(teller)
        phone.receive_json()
        assert client.post(f"/api/phone-tasks/{task['task_id']}/accept", json={"counter": code}).status_code == 201
        with client.websocket_connect(f"/api/counters/{code}/call") as line:
            assert phone.receive_json()["state"] == "ringing"
            phone.send_json({"type": "answer"})
            while (m := line.receive_json()).get("asr") != "consent":
                assert m["state"] in ("ringing", "connected")
            phone.send_bytes(b"\x01\x00" * 1600)  # 還沒同意：不會變成逐字稿
            recv_audio(line)
            while recv_state(teller)["phase"] != "consent":
                pass
            teller.send_json({"cmd": "verbal_consent", "args": {"yes": True}})
            seen: list = []
            while not any(x.get("asr") == "on" for x in seen):
                phone.send_bytes(b"\x01\x00" * 1600)
                recv_audio(line, seen)
            while not (v := recv_state(teller))["turns"]:
                pass
            turn = v["turns"][-1]
            assert turn["sp"] == "C" and turn["source"] == "phone" and "監管帳戶" in turn["text"]
            line.send_json({"type": "hangup"})


# ---------------------------------------------------------------- 手機銀行操作訊號（C-12）


def test_app_signals_rules_and_labels():
    c = {"id": "C1", "age": 70}
    plain = {"amount": 1000, "payee": {"id": "P1", "category": "personal"}, "patterns": []}
    assert codes_of(hold_rules.evaluate(c, plain, None, None, {"on_call": True})) == ["ON_CALL_TRANSFER"]
    # 只有貼上帳號：不單獨暫停
    assert hold_rules.evaluate(c, plain, None, None, {"pasted_account": True, "confirm_ms": 60_000}) == []
    app = {"on_call": True, "pasted_account": True, "confirm_ms": 45_000, "app_switches": 2}
    assert hold_rules.app_signal_labels(app) == [
        "轉帳時正在通話",
        "收款帳號是貼上的",
        "在確認頁停留 45 秒",
        "轉帳途中切換到其他 App 2 次",
    ]
    assert hold_rules.app_patterns(app) == ["ON_CALL", "APP_COACHED"]
    assert hold_rules.app_patterns({"pasted_account": True}) == []  # 只貼上、沒猶豫：不算


@pytest.mark.usefixtures("need_db")
def test_transfer_while_on_call_is_held_and_teller_sees_app_signals(client, code):
    cust = next(c for c in calm_customers(client) if any(p["relation"] for p in c["payees"]))
    fam = next(p for p in cust["payees"] if p["relation"])
    sig = {"on_call": True, "pasted_account": True, "confirm_ms": 40_000, "app_switches": 1, "amount_edits": 0}
    r = client.post(f"/api/mobile/{cust['id']}/transfers", json={"payee_id": fam["id"], "amount": 1500, "signals": sig})
    t = r.json()
    assert r.status_code == 201 and t["status"] == "review"  # 平常會直接入帳的小額轉家人：通話中 → 暫停
    task = next(x for x in client.get("/api/phone-tasks?status=open").json() if x["transfer_id"] == t["transfer_id"])
    assert "ON_CALL_TRANSFER" in codes_of(task["rules"])
    bad = client.post(
        f"/api/mobile/{cust['id']}/transfers",
        json={"payee_id": fam["id"], "amount": 100, "signals": {"confirm_ms": -1}},
    )
    assert bad.status_code == 422  # 只收合理範圍的彙總值
    with client.websocket_connect(f"/api/counters/{code}/ws?role=teller") as teller:
        recv_state(teller)
        assert client.post(f"/api/phone-tasks/{task['task_id']}/accept", json={"counter": code}).status_code == 201
        while (v := recv_state(teller))["phase"] != "consent":
            pass
    labels = [s["label"] for s in v["txn"]["signals"]]
    assert "手機銀行操作：轉帳時正在通話" in labels and "手機銀行操作：收款帳號是貼上的" in labels
    assert {"ON_CALL", "APP_COACHED"} <= set(v["txn"]["patterns"])


@pytest.mark.usefixtures("need_db")
def test_second_transfer_while_first_is_held_is_also_held(client):
    """E-27：第一筆被暫停後，第二筆（換成平常會直接入帳的小額轉家人）也要先暫停。"""
    cust = next(c for c in calm_customers(client, min_age=65) if any(p["relation"] for p in c["payees"]))
    mule = next(p for p in cust["payees"] if p["kind"] == "counterparty" and p["status"] == "alert")
    fam = next(p for p in cust["payees"] if p["relation"])
    first = client.post(f"/api/mobile/{cust['id']}/transfers", json={"payee_id": mule["id"], "amount": 20_000}).json()
    assert first["status"] == "review"
    second = client.post(f"/api/mobile/{cust['id']}/transfers", json={"payee_id": fam["id"], "amount": 800}).json()
    assert second["status"] == "review"
    task = next(
        x for x in client.get("/api/phone-tasks?status=open").json() if x["transfer_id"] == second["transfer_id"]
    )
    assert "PENDING_REVIEW" in codes_of(task["rules"])


def start_phone_call(client, cust, code, amount=20_000):
    mule = next(p for p in cust["payees"] if p["kind"] == "counterparty" and p["status"] == "alert")
    t = client.post(f"/api/mobile/{cust['id']}/transfers", json={"payee_id": mule["id"], "amount": amount}).json()
    task = next(x for x in client.get("/api/phone-tasks?status=open").json() if x["transfer_id"] == t["transfer_id"])
    assert client.post(f"/api/phone-tasks/{task['task_id']}/accept", json={"counter": code}).status_code == 201
    return t


@pytest.mark.usefixtures("need_db")
def test_app_drop_reconnects_into_same_call_and_teller_can_redial(client, code, monkeypatch):
    """E-35：接聽中網路斷一下，重連回來接回原本的通話。E-33：拒接後行員可以重撥。"""
    from raozha_api import calls as callsmod

    monkeypatch.setattr(callsmod, "RECONNECT_S", 5.0)
    # 通話狀態在記憶體裡、測試之間共用：挑一位現在沒有任何通話的客戶
    cust = next(c for c in calm_customers(client, min_age=65) if callsmod.calls.of_customer(c["id"]) is None)
    with client.websocket_connect(f"/api/mobile/{cust['id']}/ws") as phone:
        assert phone.receive_json()["state"] == "none"
        start_phone_call(client, cust, code)
        with client.websocket_connect(f"/api/counters/{code}/call") as line:
            assert phone.receive_json()["state"] == "ringing"
            line.receive_json()
            phone.send_json({"type": "answer"})
            assert phone.receive_json()["state"] == "connected"
            while (m := line.receive_json())["state"] != "connected":
                pass
    # App 斷線 → 行員看到「重新連線中」，通話沒有結束
    with client.websocket_connect(f"/api/counters/{code}/call") as line:
        m = line.receive_json()
        assert m["state"] == "connected" and m["reconnecting"] is True
        with client.websocket_connect(f"/api/mobile/{cust['id']}/ws") as phone2:  # 重連回來
            m2 = phone2.receive_json()
            assert m2["state"] == "connected" and m2["reconnecting"] is False
            phone2.send_bytes(b"\x05\x00" * 160)
            while (x := line.receive())["type"] != "websocket.send" or x.get("bytes") is None:
                pass
            assert x["bytes"] == b"\x05\x00" * 160  # 音訊又接通了
            phone2.send_json({"type": "decline"})  # 客戶掛斷
            while (m := phone2.receive_json())["state"] != "ended":
                pass
            line.send_json({"type": "redial"})  # 行員重撥
            while (m := phone2.receive_json())["state"] != "ringing":
                pass
            assert m["session_id"] == m2["session_id"]  # 同一個服務
            line.send_json({"type": "hangup"})
