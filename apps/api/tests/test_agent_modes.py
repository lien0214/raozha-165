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
    assert teller_view(s2.S)["doubts"]  # LLM 補上的特徵也算疑點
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


def test_hybrid_waits_for_llm_before_proposing_and_retracts_negation():
    # 規則會把「警察不會叫人匯錢」當成自稱檢警；hybrid 先不提議，LLM 回來說不成立 → 撤回
    s = session(Agent("hybrid", Scripted(replies=[reply()])))
    s.command("customer", "say", {"text": "我知道警察不會叫人匯錢啦，這是我自己要的"})
    s.command("teller", "skip_rest")
    assert "AUTHORITY_CLAIM" in s.S.patterns and teller_view(s.S)["pending_tool"] is None  # 提示先出現，處置等 LLM 確認
    ctx = s.deep.pop()
    obs = asyncio.run(s.agent.deep(ctx))
    s.command("system", "observe", {"observation": obs.model_dump(mode="json")})
    assert "AUTHORITY_CLAIM" not in s.S.patterns and teller_view(s.S)["pending_tool"] is None
    assert any(e["type"] == "pattern.retracted" for e in s.S.events)
    assert "AUTHORITY_CLAIM" not in replay(s.S.events).patterns  # 撤回也能重播


def test_hybrid_llm_failure_falls_back_to_rules_and_proposes():
    s = session(Agent("hybrid", Scripted(replies=[LLMError("down")])))
    s.command("customer", "say", {"text": "他說錢要先放到監管帳戶，不能跟家人講"})
    s.command("teller", "skip_rest")
    assert teller_view(s.S)["pending_tool"] is None  # 等 LLM
    ctx = s.deep.pop()
    assert asyncio.run(s.agent.deep(ctx)) is None
    s.command(
        "system", "observe", {"observation": s.agent.rules.analyze(ctx).model_dump(mode="json"), "fallback": True}
    )
    assert teller_view(s.S)["doubts"] and teller_view(s.S)["pending_tool"]  # 退回規則 → 處置照常


def test_real_case_retrieval_replaces_demo_cases(tmp_path):
    import sys

    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[2] / "agent" / "tests"))
    from test_retrieval import corpus

    from raozha_api import rules as R
    from raozha_api.session import customer_view

    R.CASE_INDEX = corpus(tmp_path)
    try:
        s = session(Agent("rules"))
        s.command("customer", "say", {"text": "地檢署的檢察官說要把錢轉到監管帳戶，不能跟家人說"})
        m = teller_view(s.S)["matches"]
        assert m[0]["id"] == "a1" and m[0]["hit_labels"]
        s.command("teller", "show_case", {"case_id": "a1"})
        cv = customer_view(s.S)
        assert cv["screen"] == "case" and "官方案例" in cv["case"]["src"]
    finally:
        R.CASE_INDEX = None


def test_llm_evidence_is_highlighted_and_negation_not():
    s = session(
        Agent(
            "hybrid", Scripted(replies=[reply(findings=[{"code": "SAFE_ACCOUNT", "quote": "先囥佇監控帳號"}]), reply()])
        )
    )
    say_and_think(s, "customer", TAIGI)
    say_and_think(s, "customer", "我知道警察不會叫人匯錢啦")
    turns = {t["id"]: t for t in teller_view(s.S)["turns"]}
    assert (
        '<mark class="risk ai" data-tag="案例庫 2 筆">先囥佇監控帳號</mark>' in turns["u1"]["html"]
        and turns["u1"]["ai"]
    )
    assert "risk" not in turns["u2"]["html"]  # LLM 看過、沒有特徵：不再用規則標「警察」


def test_llm_confirming_a_rule_finding_records_evidence():
    s = session(
        Agent("hybrid", Scripted(replies=[reply(findings=[{"code": "SAFE_ACCOUNT", "quote": "錢要先放到監管帳戶"}])]))
    )
    say_and_think(s, "customer", "他說錢要先放到監管帳戶")
    assert any(e["type"] == "pattern.confirmed" for e in s.S.events)
    assert "錢要先放到監管帳戶" in s.S.evidence["u1"]


def test_phrased_question_shows_first_and_goes_stale():
    a = Agent(
        "hybrid", Scripted(fn=lambda sy, u: '{"ask": "外孫買的房子是在哪裡呢？"}' if "行員教練" in sy else reply())
    )
    s = session(a)
    s.command("customer", "say", {"text": "他說錢要先放到監管帳戶，不能跟家人講"})
    s.deep.clear()
    s.awaiting.clear()
    say_and_think(s, "customer", "是要給外孫買房子的")
    assert s.phrase_jobs
    ctx, goal, std = s.phrase_jobs.pop()
    text = asyncio.run(a.phrase(ctx, goal, std))
    s.command("system", "suggest", {"turn_id": ctx.turn.turn_id, "goal": goal, "text": text})
    i = teller_view(s.S)["instr"]
    if i["goal"] == goal and i["mode"] != "decide":
        assert i["asks"][0] == "外孫買的房子是在哪裡呢？" and i["suggested"] == i["asks"][0]
    # 客戶又說話了：舊建議不再採用
    s.command("customer", "say", {"text": "嗯"})
    n = len([e for e in s.S.events if e["type"] == "guidance.suggested"])
    s.command("system", "suggest", {"turn_id": ctx.turn.turn_id, "goal": goal, "text": "過時的問題呢？"})
    assert len([e for e in s.S.events if e["type"] == "guidance.suggested"]) == n
