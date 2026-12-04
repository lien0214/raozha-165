"""AI 語音 agent 的選句邏輯（不需要音訊、資料庫）：經典情境「假檢察官要轉到監管帳戶」整條跑完。"""

import asyncio
import itertools

import pytest
from test_session import CUSTOMER, MULE, txn

from raozha_api import rules as R
from raozha_api.session import Session
from raozha_api.voice_agent import LINES, Planner, VoiceAgent, cancel_answer, meaningless, wants_withdraw


@pytest.fixture(autouse=True)
def demo_cases(monkeypatch):
    monkeypatch.setattr(R, "CASE_INDEX", None)


def phone():
    clock = itertools.count(1000, 5)
    return Session.start(
        "SES-AI-abcd", "AI1", "S0001", CUSTOMER, txn(MULE), [], clock=lambda: next(clock), channel="phone"
    )


def run(s, plan, said):
    """照 agent 的做法：先下指令、再把說的話記成行員發言、最後結案。"""
    for role, name, args in plan.cmds:
        if name != "close":
            s.command(role, name, args)
    for i in plan.lines:
        said.append(i)
        if s.S.phase in ("listening", "sop") and s.S.recording:
            s.command("teller", "say", {"text": LINES[i], "source": "phone"})
    for role, name, args in plan.cmds:
        if name == "close":
            s.command(role, name, args)


def test_classic_fake_prosecutor_ends_in_withdraw():
    s, p, said = phone(), Planner(), []
    run(s, p.opening(), said)
    run(s, p.consent_reply("好，可以"), said)
    assert s.S.phase == "sop"
    run(s, p.first_question(s.S), said)
    assert said[-1] == "ask.purpose.1"
    customer = [  # 依 AI 提問的順序：用途 → 收款人 → 期限 → 保密 → 正在通話 → 聽完案例
        "地檢署的檢察官說我的帳戶被拿去洗錢，要我把錢轉到監管帳戶",
        "收款的人我不認識，是檢察官給我的帳號",
        "他說今天下午三點以前一定要匯",
        "他說偵查不公開，不能跟我兒子講",
        "沒有，電話已經掛了",
        "好像真的跟我遇到的一樣，那我不要轉了",
        "對",
    ]
    for text in customer:
        if s.S.phase == "closed":
            break
        s.command("customer", "say", {"text": text, "source": "phone"})
        run(s, p.next(s.S, text), said)
    assert s.S.phase == "closed", said
    assert s.S.txn_status == "cancelled"
    assert "signal.safe.1" in said and "case.authority.lesson" in said and "close.summary.cancel" in said
    assert any(i.startswith("ask.purpose") for i in said)


def test_consent_declined_hands_off():
    s, p, said = phone(), Planner(), []
    run(s, p.opening(), said)
    plan = p.consent_reply("不要，我不想錄音")
    run(s, plan, said)
    assert plan.hangup and "open.record.3" in said


def test_demo_mode_asks_few_slots_then_tells_case():
    s, p, said = phone(), Planner(max_slots=2), []
    run(s, p.opening(), said)
    run(s, p.consent_reply("好"), said)
    run(s, p.first_question(s.S), said)
    for text in ["地檢署的檢察官說我的帳戶被拿去洗錢，要我把錢轉到監管帳戶", "收款的人我不認識"]:
        s.command("customer", "say", {"text": text, "source": "phone"})
        run(s, p.next(s.S, text), said)
    assert "case.authority.lesson" in said  # 問了兩項就說案例
    for text in ["真的跟我遇到的一樣，那我不要轉了", "對"]:
        s.command("customer", "say", {"text": text, "source": "phone"})
        run(s, p.next(s.S, text), said)
    assert s.S.phase == "closed" and s.S.txn_status == "cancelled"


# ---- 2026-12-04 新情境測試找到的問題


def talk(customer, max_slots=3, payee=MULE):
    clock = itertools.count(1000, 5)
    s = Session.start("SES-AI-t", "AI1", "S0001", CUSTOMER, txn(payee), [], clock=lambda: next(clock), channel="phone")
    p, said = Planner(max_slots=max_slots), []
    run(s, p.opening(), said)
    run(s, p.consent_reply("好"), said)
    run(s, p.first_question(s.S), said)
    for text in customer:
        s.command("customer", "say", {"text": text, "source": "phone"})
        plan = p.next(s.S, text)
        run(s, plan, said)
        if plan.hangup or s.S.phase == "closed":
            break
    return s, said


@pytest.mark.parametrize(
    "text,want",
    [
        ("他叫我先不要跟他爸爸說", False),
        ("他說先不要轉給別人", False),
        ("你不要取消", False),
        ("那我先不要匯好了", True),
        ("先不要今天轉", True),
        ("按呢喔…好啦我毋轉矣", True),
        ("取消好了", True),
        ("我莫寄矣", True),
    ],
)
def test_withdraw_needs_the_customers_own_action(text, want):
    assert wants_withdraw(text) is want


@pytest.mark.parametrize(
    "text,want",
    [("對", True), ("著", True), ("沒有", False), ("我就是要轉", False), ("我還是要轉", False), ("你們銀行很煩", None)],
)
def test_cancel_confirmation_does_not_guess(text, want):
    assert cancel_answer(text) is want


def test_question_is_not_consent():
    p = Planner()
    p.opening()
    plan = p.consent_reply("你是誰？")
    assert not plan.cmds and "open.ai.1" in plan.lines and p.awaiting == "consent"


@pytest.mark.parametrize("text", ["嗯", "啊？", "我不知道欸", "不用你管", "嗯…我不知道"])
def test_meaningless(text):
    assert meaningless(text)


@pytest.mark.parametrize("text", ["朋友啦", "沒有", "我兒子", "不知道他叫什麼名字，網路上認識的"])
def test_short_but_meaningful(text):
    assert not meaningless(text)


def test_no_answers_never_says_all_confirmed():
    s, said = talk(["嗯", "啊？", "不知道", "嗯", "不用你管", "我不知道欸", "嗯", "啊"])
    assert "normal.ok.1" not in said and "repair.again.1" in said and "step.handoff.busy.2" in said
    assert s.S.txn_status == "pending"  # AI 沒有放行


def test_demo_mode_does_not_claim_everything_is_confirmed():
    _, said = talk(["要付房租", "房東的帳戶", "我自己要付的"])
    assert "normal.ok.1" not in said and "close.release.1" in said


@pytest.mark.parametrize("q", ["你是真人嗎？", "你們是不是詐騙集團啊？"])
def test_identity_question_is_answered_and_asked_again(q):
    _, said = talk([q])
    assert said[-2:] == ["open.ai.1", "ask.purpose.2"]


def test_decide_prompts_do_not_repeat():
    s, said = talk(
        ["檢察官要我轉到監管帳戶", "檢察官給的帳號", "三點前", "像", "這樣喔", "沒有", "是喔", "沒有", "沒有"]
    )
    asks = [i for i in said if i.startswith("close.decide")]
    assert len(asks) == len(set(asks)) and s.S.txn_status == "pending"


def test_asking_for_a_human_hands_off():
    _, said = talk(["我要找真人"])
    assert said[-1] == "step.handoff.go.1"


def test_agent_waits_for_understanding(monkeypatch):
    """hybrid：LLM 還沒回來就不選句；客戶接著又說，兩句一起回應。"""
    from types import SimpleNamespace as NS

    class Hub:
        counters = {"AI1": NS(session=NS(S=None, awaiting={"u1"}, ai_teller=False))}

    async def go():
        a = VoiceAgent(Hub(), None, NS(code="AI1", state="connected"), None)
        s = Hub.counters["AI1"].session
        s.S = NS()
        got = []
        a.plan = NS(next=lambda S, t: got.append(t) or NS(lines=[], cmds=[], hangup=False))
        t1 = asyncio.create_task(a.customer_turn("他說"))
        await asyncio.sleep(0.5)
        assert got == []
        t2 = asyncio.create_task(a.customer_turn("要今天轉"))
        await asyncio.sleep(0.5)
        s.awaiting.clear()
        await asyncio.gather(t1, t2)
        assert got == ["他說，要今天轉"]

    asyncio.run(go())
