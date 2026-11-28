"""harness × Agent：hybrid／llm／shadow 模式（假的 LLM，不需要資料庫）。"""

import asyncio
import itertools
import json

from raozha_agent import Agent
from raozha_agent.providers import LLMError, Scripted
from test_session import CUSTOMER, txn

from raozha_api.session import Session, replay, teller_view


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


def session(agent):
    clock = itertools.count(1000, 5)
    s = Session.start("SES-03-abcd", "03", "S0001", CUSTOMER, txn(), [], clock=lambda: next(clock), agent=agent)
    s.command("customer", "consent", {"yes": True})
    return s


def say_and_think(s, role, text):
    """模擬 hub：說話 → 取出要給 LLM 的句子 → 跑 LLM → 結果送回。"""
    s.command(role, "say", {"text": text})
    for ctx in s.deep:
        obs = asyncio.run(s.agent.deep(ctx))
        fallback = obs is None
        if fallback and s.agent.mode == "llm":
            obs = s.agent.rules.analyze(ctx)
        if obs:
            s.command("system", "observe", {"observation": obs.model_dump(mode="json"), "fallback": fallback})
    s.deep.clear()


TAIGI = "伊講錢愛先囥佇監控帳號，袂使共阮孫講"  # 規則抓不到（台語近音字）


def test_hybrid_rules_first_then_llm_adds():
    llm = Scripted(
        replies=[
            reply(
                findings=[
                    {"code": "SAFE_ACCOUNT", "quote": "先囥佇監控帳號"},
                    {"code": "SECRECY_REQUEST", "quote": "袂使共阮孫講"},
                ]
            )
        ]
    )
    s = session(Agent("hybrid", llm))
    s.command("customer", "say", {"text": TAIGI})
    assert not s.S.patterns.get("SAFE_ACCOUNT") and len(s.deep) == 1  # 規則沒抓到，等 LLM
    say_and_think(s, "customer", "嗯")  # 第二句的 LLM 沒有回覆 → 失敗 → hybrid 不影響
    s2 = session(
        Agent("hybrid", Scripted(replies=[reply(findings=[{"code": "SAFE_ACCOUNT", "quote": "先囥佇監控帳號"}])]))
    )
    say_and_think(s2, "customer", TAIGI)
    ev = next(e for e in s2.S.events if e["type"] == "pattern.detected" and e["payload"]["code"] == "SAFE_ACCOUNT")
    assert ev["payload"]["by"] == "merged" and ev["payload"]["quote"] == "先囥佇監控帳號"
    assert teller_view(s2.S)["proposal"]["open"]  # LLM 補上的特徵也會觸發開案提議
    meta = next(e for e in s2.S.events if e["type"] == "agent.observed")["payload"]
    assert meta["codes"] == ["SAFE_ACCOUNT"] and meta["model"] == "scripted"


def test_llm_mode_ignores_rule_false_positive_and_falls_back_on_failure():
    s = session(Agent("llm", Scripted(replies=[reply(relation="兒子"), LLMError("down")])))
    say_and_think(s, "customer", "我知道警察不會叫人匯錢啦，這是要給我兒子的")
    assert "AUTHORITY_CLAIM" not in s.S.patterns and s.S.relations == ["兒子"]  # 規則會誤判，LLM 不會
    say_and_think(s, "customer", "他說錢要先放到監管帳戶")  # LLM 掛了 → 退回規則
    assert "SAFE_ACCOUNT" in s.S.patterns
    assert [e["payload"]["fallback"] for e in s.S.events if e["type"] == "agent.observed"] == [False, True]


def test_shadow_mode_records_but_does_not_change_state():
    s = session(
        Agent("shadow", Scripted(replies=[reply(findings=[{"code": "SAFE_ACCOUNT", "quote": "先囥佇監控帳號"}])]))
    )
    say_and_think(s, "customer", TAIGI)
    assert "SAFE_ACCOUNT" not in s.S.patterns
    sh = next(e for e in s.S.events if e["type"] == "agent.shadow")["payload"]
    assert sh["observation"]["findings"][0]["code"] == "SAFE_ACCOUNT"


def test_late_llm_decision_does_not_override_newer_one():
    # LLM 對第 1 句的結果晚到，期間第 2 句（規則）已經表達「還是要匯」
    s = session(Agent("hybrid", Scripted(replies=[reply(decision="hold")])))
    s.command("customer", "say", {"text": "他說檢察官要我把錢放監管帳戶，不能跟家人講"})
    s.command("teller", "accept_case")
    s.command("customer", "say", {"text": "考慮一下"})
    first = s.deep[1]
    s.command("customer", "say", {"text": "我還是要匯"})
    assert s.S.decision_signal == "insist"
    obs = asyncio.run(s.agent.deep(first))
    s.command("system", "observe", {"observation": obs.model_dump(mode="json")})
    assert s.S.decision_signal == "insist"


def test_replay_reproduces_llm_results_without_llm():
    s = session(
        Agent("hybrid", Scripted(replies=[reply(findings=[{"code": "SAFE_ACCOUNT", "quote": "先囥佇監控帳號"}])]))
    )
    say_and_think(s, "customer", TAIGI)
    r = replay(s.S.events)
    assert r.patterns.keys() == s.S.patterns.keys()  # 重播不需要再打 LLM
