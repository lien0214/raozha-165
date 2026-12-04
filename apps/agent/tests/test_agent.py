import asyncio
import json

from raozha_common.observation import Turn, TurnContext

from raozha_agent import Agent, merge
from raozha_agent.llm import parse_json, verify
from raozha_agent.providers import LLMError, Scripted
from raozha_agent.rules import RuleAnalyzer


def ctx(text, sp="C", turn_id="u2", **kw):
    return TurnContext(turn=Turn(turn_id=turn_id, sp=sp, text=text), **kw)


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------- 規則


def test_rules_customer_and_teller():
    o = RuleAnalyzer().analyze(ctx("要給外孫買房子，他說不能跟家人講，錢先放監管帳戶"))
    assert {"SECRECY_REQUEST", "SAFE_ACCOUNT"} <= set(o.codes())
    assert o.purpose.key == "housing" and o.relation == "外孫"
    t = RuleAnalyzer().analyze(ctx("請問這筆錢要做什麼用的？這很像詐騙", sp="T"))
    assert t.teller_did == ["askPurpose"] and t.banned and not t.findings


def test_rules_known_false_positive_on_negation():
    # 規則的已知極限：否定句也會命中（LLM 要解決的問題之一）
    assert "AUTHORITY_CLAIM" in RuleAnalyzer().analyze(ctx("我知道警察不會叫人匯錢啦")).codes()


# ---------------------------------------------------------------- 驗證


def test_verify_drops_hallucinated_quotes_unknown_codes_and_teller_findings():
    c = ctx("他說錢要先放到監管帳戶，不能跟我外孫講")
    o = verify(
        c,
        {
            "findings": [
                {"code": "SAFE_ACCOUNT", "quote": "錢要先放到監管帳戶"},
                {"code": "SECRECY_REQUEST", "quote": "不准告訴任何人"},  # 原句沒有
                {"code": "MADE_UP", "quote": "監管帳戶"},
            ],
            "purpose": {"key": "nope", "quote": ""},
            "relation": "外孫",
            "decision": "maybe",
            "teller_did": ["askPurpose"],
        },
    )
    assert o.codes() == ["SAFE_ACCOUNT"] and o.relation == "外孫" and o.decision is None
    assert o.teller_did == []  # 客戶說的話不會有行員動作
    assert len(o.dropped) == 4
    t = verify(
        ctx("所以是監管帳戶嗎？", sp="T"),
        {"findings": [{"code": "SAFE_ACCOUNT", "quote": "監管帳戶"}], "teller_did": ["askPayee", "x"]},
    )
    assert not t.findings and t.teller_did == ["askPayee"]


def test_parse_json_tolerates_think_and_fences():
    assert parse_json('<think>嗯</think>```json\n{"findings": []}\n```') == {"findings": []}


# ---------------------------------------------------------------- Agent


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


def test_hybrid_llm_adds_what_rules_missed():
    # 台語近音字：「監控帳號」規則抓不到，LLM 依上下文抓到，quote 照原文
    text = "伊講錢愛先囥佇監控帳號，袂使共阮孫講"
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
    a = Agent("hybrid", llm)
    c = ctx(text)
    q = a.quick(c)
    d = run(a.deep(c))
    m = merge(q, d)
    assert q.codes() == [] and set(m.codes()) == {"SAFE_ACCOUNT", "SECRECY_REQUEST"} and m.by == "merged"


def test_llm_mode_quick_keeps_only_hard_guards():
    a = Agent("llm", Scripted(replies=[reply()]))
    assert a.quick(ctx("錢先放監管帳戶")).findings == []
    assert a.quick(ctx("這是詐騙", sp="T")).banned


def test_deep_failure_and_timeout_return_none():
    assert run(Agent("hybrid", Scripted(replies=[LLMError("down")])).deep(ctx("x"))) is None
    assert run(Agent("hybrid", Scripted(replies=["not json"])).deep(ctx("x"))) is None
    slow = Agent("hybrid", Scripted(replies=[reply()], delay_s=1), timeout_s=0.05)
    assert run(slow.deep(ctx("x"))) is None


def test_no_provider_falls_back_to_rules_mode():
    assert Agent("hybrid", None).mode == "rules" and not Agent("hybrid", None).wants_deep


def test_runtime_guards_denial_and_bank_requirement():
    o = verify(
        ctx("我打原本的號碼，他說他沒換電話，也沒有要借錢"),
        {"findings": [{"code": "NEW_PHONE", "quote": "沒換電話"}], "denial": True},
    )
    assert o.denial and not o.findings and "denial turn" in o.dropped[0]
    o = verify(ctx("他叫我電話不要掛，照他說的按"), {"findings": [{"code": "PRE_WARNED", "quote": "照他說的按"}]})
    assert not o.findings
    o = verify(ctx("他說銀行的人會問，叫我說是買房"), {"findings": [{"code": "PRE_WARNED", "quote": "叫我說是買房"}]})
    assert o.codes() == ["PRE_WARNED"]


def test_phrase_validation_and_fallback():
    from raozha_agent.phrasing import valid

    banned = ["詐騙"]
    assert valid("外孫買的房子是在哪裡呢？", banned)
    assert not valid("這是詐騙喔，您要小心？", banned)
    assert not valid("可以給我您的網銀密碼嗎？", banned)
    assert not valid("好的。", banned)
    a = Agent("hybrid", Scripted(replies=['{"ask": "外孫買的房子是在哪裡呢？"}', '{"ask": "這是詐騙嗎？"}']))
    c = ctx("要給外孫買房子")
    assert run(a.phrase(c, "purpose", ["請問這筆錢要做什麼用的？"])) == "外孫買的房子是在哪裡呢？"
    assert run(a.phrase(c, "purpose", [])) is None  # 有禁用語 → 不顯示
    assert run(Agent("rules").phrase(c, "purpose", [])) is None


def test_deep_never_raises_on_garbage():
    for bad in ['{"findings": "x", "relation": ["a"]}', "[1, 2]", '{"findings": [null]}']:
        assert run(Agent("hybrid", Scripted(replies=[bad])).deep(ctx("錢放監管帳戶"))) is not False  # 不會丟例外


def test_voice_emotion_goes_into_the_prompt():
    from raozha_agent.llm import user_prompt

    ctx = TurnContext(turn=Turn(turn_id="u1", sp="C", text="我要匯款"), voice="害怕（0.85）")
    assert "【這句的聲音】聽起來害怕（0.85）" in user_prompt(ctx)
    assert "聲音" not in user_prompt(TurnContext(turn=Turn(turn_id="u1", sp="C", text="我要匯款")))
