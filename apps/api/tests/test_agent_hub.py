"""hub：LLM 在背景分析，結果回來後推送給行員（假的 LLM，需要資料庫）。"""

import json

import pytest
from fastapi.testclient import TestClient
from raozha_agent import Agent
from raozha_agent.providers import Scripted

from raozha_api import hub as hubmod
from raozha_api import main

pytestmark = pytest.mark.usefixtures("need_db")


def reply(**kw):
    base = {
        "findings": [],
        "purpose": None,
        "relation": None,
        "denial": False,
        "wants_165": False,
        "decision": None,
        "teller_did": [],
    }
    return json.dumps({**base, **kw}, ensure_ascii=False)


def test_llm_result_arrives_later_and_is_broadcast():
    llm = Scripted(
        fn=lambda s, u: (
            reply(findings=[{"code": "SAFE_ACCOUNT", "quote": "先囥佇監控帳號"}]) if "監控" in u else reply()
        ),
        delay_s=0.2,
    )
    main.hub = hubmod.Hub(Agent("hybrid", llm))
    with TestClient(main.app) as client:
        cust = next(c for c in client.get("/api/customers").json() if c["age"] >= 65)
        client.post(
            "/api/counters/H1/sessions", json={"customer_id": cust["id"], "txn": {"type": "withdrawal", "amount": 1000}}
        )
        with client.websocket_connect("/api/counters/H1/ws?role=teller") as teller:
            with client.websocket_connect("/api/counters/H1/ws?role=customer") as c:
                c.send_json({"cmd": "consent", "args": {"yes": True}})
                c.send_json({"cmd": "say", "args": {"text": "伊講錢愛先囥佇監控帳號"}})
                seen_turn_without_pattern = False
                while True:
                    m = teller.receive_json()
                    if m["type"] != "state":
                        continue
                    v = m["view"]
                    if v.get("turns") and not v["patterns"]:
                        seen_turn_without_pattern = True  # 逐字稿先到，LLM 結果還沒到
                    if any(p["code"] == "SAFE_ACCOUNT" for p in v.get("patterns", [])):
                        break
    assert seen_turn_without_pattern
    assert any(e["type"] == "agent.observed" for e in v["events"])
