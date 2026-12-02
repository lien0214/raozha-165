"""AI 語音 agent 的選句邏輯（不需要音訊、資料庫）：經典情境「假檢察官要轉到監管帳戶」整條跑完。"""

import itertools

import pytest
from test_session import CUSTOMER, MULE, txn

from raozha_api import rules as R
from raozha_api.session import Session
from raozha_api.voice_agent import LINES, Planner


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
