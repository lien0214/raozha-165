"""session 狀態機與規則引擎（不需要資料庫）。"""

import itertools

import pytest

from raozha_api import rules as R
from raozha_api.session import CommandError, Session, customer_view, replay, teller_view

CUSTOMER = {
    "id": "C0001",
    "name": "林秀英",
    "age": 78,
    "language": "nan",
    "relatives": [
        {"id": "R0001", "name": "林志明", "relation": "兒子", "designated": True, "account": "901-1"},
        {"id": "R0002", "name": "陳宥辰", "relation": "外孫", "designated": False, "account": "902-2"},
    ],
    "designated": {"name": "林志明", "relation": "兒子"},
}
MULE = {
    "id": "P0009",
    "name": "王品澔",
    "account": "903-***-4417",
    "kind": "counterparty",
    "category": "personal",
    "status": "normal",
}
GRANDSON = {
    "id": "R0002",
    "name": "陳宥辰",
    "account": "902-***-0002",
    "kind": "relative",
    "relation": "外孫",
    "status": "normal",
}


def txn(payee=MULE, amount=800_000, source="time_deposit", first=True):
    pats = ["FIRST_BENEFICIARY", "LARGE_AMOUNT"] + (["TD_TERMINATION"] if source == "time_deposit" else [])
    return {
        "type": "transfer",
        "amount": amount,
        "source": source,
        "payee": payee,
        "first": first,
        "times": 0,
        "patterns": pats,
        "signals": [{"code": p, "label": R.PATTERNS[p][0]} for p in pats],
        "baseline": {"max": 20000},
        "ledger": {
            "savings": "999-0001",
            "savings_balance": 300_000,
            "time_deposit": "999-0002" if source == "time_deposit" else None,
            "td_balance": 1_000_000 if source == "time_deposit" else 0,
            "to_account": "903-0009",
        },
    }


def new(payee=MULE, **kw):
    clock = itertools.count(1000, 5)
    return Session.start("SES-03-abcd", "03", "S0001", CUSTOMER, txn(payee, **kw), [], clock=lambda: next(clock))


def listening(**kw):
    s = new(**kw)
    s.command("customer", "consent", {"yes": True})
    return s


def say(s, *lines):
    for line in lines:
        role, text = line.split("：", 1)
        s.command("teller" if role == "T" else "customer", "say", {"text": text})


def types(s):
    return [e["type"] for e in s.S.events]


# ---------------------------------------------------------------- 錄音同意


def test_cannot_speak_before_consent():
    s = new()
    with pytest.raises(CommandError):
        say(s, "C：要匯錢")
    assert customer_view(s.S)["screen"] == "consent"


def test_consent_declined_then_close_without_case():
    s = new()
    s.command("customer", "consent", {"yes": False})
    assert s.S.phase == "declined"
    with pytest.raises(CommandError):
        say(s, "C：要匯錢")
    draft = teller_view(s.S)["close_draft"]
    assert "未同意錄音" in draft["reason"]
    s.command("teller", "close", {"outcome": "nc_done", "reason": draft["reason"]})
    assert s.S.phase == "closed"
    assert customer_view(s.S)["screen"] == "standby"


def test_reask_consent():
    s = new()
    s.command("customer", "consent", {"yes": False})
    s.command("teller", "reask_consent")
    s.command("customer", "consent", {"yes": True})
    assert s.S.phase == "sop"


# ---------------------------------------------------------------- 不分段的引導式關懷（guided-care.md）


def test_care_starts_right_after_consent_without_proposal():
    s = listening()
    assert s.S.phase == "sop" and s.S.case_id.startswith("CARE-")  # 同意錄音就開始關懷，沒有開案關卡
    v = teller_view(s.S)
    assert v["instr"]["probe"] == "purpose" and v["instr"]["title"] == "請問這筆錢要做什麼用的呢？"
    assert v["level"] == 1  # 定存解約＋首次往來＋大額：一開始就是深入確認
    assert not any(e["type"] == "case_proposal.created" for e in s.S.events)


def test_probes_follow_the_conversation_and_go_deeper():
    s = listening(source="savings", amount=20_000)
    assert s.S.level == 1  # 測試資料：首次往來＋金額偏高
    say(s, "T：請問這筆錢要做什麼用的？")
    assert "purpose" in s.S.asked
    say(s, "C：要給外孫買房子。")  # 收款人不是外孫 → 收款人不符 → L2
    v = teller_view(s.S)
    assert v["level"] == 2 and "收款人不是客戶說的人" in v["level_reasons"]
    assert v["instr"]["probe"] == "call_family"  # 跟家人有關的證據：先請客戶打給家人


def test_level_only_goes_up_and_l1_asks_cover_story_details():
    s = listening(payee=GRANDSON, source="savings", amount=20_000)
    say(s, "T：請問這筆錢要做什麼用的？", "C：要給外孫買房子付頭期款。")
    assert "PAYEE_MISMATCH" not in s.S.patterns and s.S.level == 1  # 收款人就是外孫：不會升到介入
    say(s, "C：仲介說今天就要付，不然房子會被買走。")  # 催促（不是客戶的決定）
    v = teller_view(s.S)
    assert v["level"] == 1 and v["instr"]["mode"] == "do"
    shown = [v["instr"]["title"], *v["instr"]["asks"]]
    assert any("房子" in x for x in shown)  # 依用途追問細節（房子在哪裡）
    say(s, "C：好啦沒事。")
    assert s.S.level == 1  # 不會降


def test_payee_mismatch_from_database_relatives():
    s = listening()
    say(s, "C：要匯給我外孫，他要買房子。")
    assert "PAYEE_MISMATCH" in s.S.patterns
    detail = next(e["payload"]["detail"] for e in s.S.events if e["payload"].get("code") == "PAYEE_MISMATCH")
    assert "王品澔" in detail and "陳宥辰" in detail


def test_intervention_tools_only_from_level_2():
    s = listening(payee=GRANDSON, source="savings", amount=20_000)
    say(s, "T：我們一起打 165 問問看好嗎？")
    assert not any(t["name"] == "show_customer_case" for t in s.S.tools)
    assert s.S.level == 1


# ---------------------------------------------------------------- 有疑點之後


def opened(**kw):
    s = listening(**kw)
    say(s, "T：請問這筆錢要做什麼用的？", "C：要給外孫買房子。", "C：不能跟他講，檢察官說案子還在查。")
    return s


def test_goals_and_instructions_follow_conversation():
    s = opened()
    v = teller_view(s.S)
    goals = {g["key"]: g["st"] for g in v["goals"]}
    assert goals["purpose"] == "doubt" and goals["payee"] == "doubt"
    assert v["instr"]["probe"] == "call_family" and v["level"] == 2
    say(s, "T：林伯伯，檢察官是怎麼跟您聯絡的？")
    assert teller_view(s.S)["instr"]["done"] == "問對方怎麼聯絡客戶"
    say(s, "C：他打電話來，說錢要先放到監管帳戶。")
    goals = {g["key"]: g for g in teller_view(s.S)["goals"]}
    assert goals["purpose"]["st"] == "ok" and "監管帳戶" in goals["purpose"]["ev"]


def test_banned_word_flagged_and_cued():
    s = opened()
    say(s, "T：這個聽起來很像詐騙耶")
    v = teller_view(s.S)
    assert v["turns"][-1]["ban"]
    assert '<mark class="ban">詐騙</mark>' in v["turns"][-1]["html"]
    assert v["cues"][0]["key"] == "BANNED"


def test_case_proposal_tool_then_customer_reads():
    s = opened()
    say(s, "C：他說銀行的人會說我被騙，叫我不要理。")
    v = teller_view(s.S)
    assert v["pending_tool"]["name"] == "show_customer_case"
    s.command("teller", "approve_tool", {"tool_id": v["pending_tool"]["id"], "speak": True})
    cv = customer_view(s.S)
    assert cv["screen"] == "case" and cv["case"]["id"] == v["pending_tool"]["case_id"]
    assert any(t["name"] == "speak_to_customer" for t in s.S.tools)
    s.command("customer", "read")
    assert customer_view(s.S)["screen"] == "serving"


def test_165_call_family_and_withdraw_full_branch():
    s = opened()
    say(s, "T：真的檢察官不會要您匯款，我們一起打 165 問問看好嗎？")
    tc = teller_view(s.S)["pending_tool"]
    assert tc["name"] == "dial_165_speaker"
    s.command("teller", "approve_tool", {"tool_id": tc["id"]})
    assert customer_view(s.S)["screen"] == "calling"
    assert teller_view(s.S)["instr"]["mode"] == "call"
    s.command("teller", "call_result", {"result": "fraud"})
    say(s, "T：我們直接打給外孫問一下好嗎？", "C：他說不認識這個人，也沒有要買房子。")
    goals = {g["key"]: g["st"] for g in teller_view(s.S)["goals"]}
    assert goals["verify"] == "ok" and goals["payee"] == "ok"
    say(s, "C：那我今天先不要匯了。")
    v = teller_view(s.S)
    assert v["decision_signal"] == "withdraw" and v["instr"]["mode"] == "decide"
    s.command("teller", "decide", {"decision": "withdraw"})
    assert customer_view(s.S)["screen"] == "withdrawn"
    d = teller_view(s.S)["close_draft"]
    assert d["outcome"] == "withdrew" and "report" in d["follows"]
    s.command("teller", "close", {"outcome": d["outcome"], "reason": d["reason"], "follows": d["follows"]})
    assert s.S.phase == "closed"
    types = [e["type"] for e in s.S.events]
    assert {"followup.scheduled", "report.drafted", "case_pattern.submitted", "transaction.cancelled"} <= set(types)
    assert not [e for e in s.S.events if "direction" in e["payload"]]  # 撤回：沒有任何金流


def test_insist_supervisor_and_trusted_contact():
    s = opened()
    say(s, "C：可是他說今天不匯帳戶會被凍結，我還是要匯。")
    assert s.S.decision_signal == "insist"
    s.command("teller", "decide", {"decision": "review"})
    assert s.S.review == "pending"
    tc = teller_view(s.S)["pending_tool"]
    assert tc["name"] == "notify_trusted_contact" and "林志明" in tc["args"]
    s.command("teller", "approve_tool", {"tool_id": tc["id"]})
    assert next(t for t in s.S.tools if t["id"] == tc["id"])["status"] == "waitsup"
    s.command("supervisor", "review", {"result": "hold"})
    assert next(t for t in s.S.tools if t["id"] == tc["id"])["status"] == "ok"
    assert customer_view(s.S)["screen"] == "held"
    assert teller_view(s.S)["close_draft"]["outcome"] == "escalated"


def test_teller_override_goal_sticks_until_new_evidence():
    s = opened()
    s.command("teller", "set_goal", {"goal": "payee", "st": "ok"})
    assert s.S.goals["payee"]["st"] == "ok"
    say(s, "C：好。")  # 沒有新事實
    assert s.S.goals["payee"]["st"] == "ok"


def test_note_adds_observation_pattern():
    s = opened()
    s.command("teller", "add_note", {"text": "客戶手機持續通話中"})
    assert "ON_CALL" in s.S.patterns
    assert any(m["id"] == "K-031" and "ON_CALL" in m["hit"] for m in teller_view(s.S)["matches"])


def test_close_needs_reason_and_valid_outcome():
    s = opened()
    with pytest.raises(CommandError):
        s.command("teller", "close", {"outcome": "withdrew", "reason": "  "})
    with pytest.raises(CommandError):
        s.command("teller", "close", {"outcome": "nc_done", "reason": "x"})


def test_paused_recording_blocks_speech():
    s = opened()
    s.command("teller", "toggle_rec")
    with pytest.raises(CommandError):
        say(s, "C：要匯")
    assert not customer_view(s.S)["can_speak"]


# ---------------------------------------------------------------- 重播


def test_replay_rebuilds_identical_state():
    s = opened()
    say(s, "C：他說銀行的人會說我被騙。", "T：沒關係，這個帳戶是誰的名字？", "C：王品澔")
    s.command("teller", "add_note", {"text": "客戶帶著寫好帳號的紙條"})
    again = replay(s.S.events)
    a, b = teller_view(s.S), teller_view(again)
    assert a == b


def test_mark_escapes_html():
    out = R.mark("<script>檢察官</script>", "C")
    assert "<script>" not in out and '<mark class="risk">檢察官</mark>' in out


# ---------------------------------------------------------------- 交易真的入帳


def money_events(s):
    return [
        (e["type"], e["payload"]["account"], e["payload"]["amount"], e["payload"]["direction"])
        for e in s.S.events
        if "direction" in e["payload"]
    ]


def test_no_case_close_posts_transfer_from_time_deposit():
    s = listening()
    s.command("teller", "close", {"outcome": "safe", "reason": "照常辦理"})
    assert s.S.txn_status == "posted"
    assert money_events(s) == [
        ("time_deposit.terminated", "999-0002", 1_000_000, "out"),
        ("time_deposit.paid_out", "999-0001", 1_000_000, "in"),
        ("transfer", "999-0001", 800_000, "out"),
    ]
    t = next(e for e in s.S.events if e["type"] == "transfer")["payload"]
    assert t["counterparty_id"] == "P0009" and t["to_account"] == "903-0009"
    assert any(e["type"] == "care_check.recorded" for e in s.S.events)


def test_hold_and_supervisor_paths():
    s = listening(source="savings", amount=100_000)
    s.command("teller", "close", {"outcome": "held", "reason": "客戶想再想想"})
    assert s.S.txn_status == "held" and money_events(s) == []

    s = opened(source="savings", amount=100_000)
    s.command("teller", "decide", {"decision": "review"})
    s.command("supervisor", "review", {"result": "proceed"})
    assert s.S.txn_status == "posted"
    assert money_events(s) == [("transfer", "999-0001", 100_000, "out")]
    # 結案不會再入帳一次
    s.command("teller", "close", {"outcome": "escalated", "reason": "主管同意"})
    assert len(money_events(s)) == 1


def test_ledger_not_sent_to_screens():
    s = listening()
    assert "ledger" not in teller_view(s.S)["txn"]


def test_replay_keeps_txn_status():
    s = listening()
    s.command("teller", "close", {"outcome": "safe", "reason": "照常辦理"})
    assert replay(s.S.events).txn_status == "posted"


def test_notify_after_review_goes_back_to_supervisor():
    s = opened(source="savings", amount=100_000)
    s.command("teller", "decide", {"decision": "review"})
    s.command("supervisor", "review", {"result": "hold"})
    tc = next(t for t in s.S.tools if t["name"] == "notify_trusted_contact")
    s.command("teller", "approve_tool", {"tool_id": tc["id"]})
    assert s.S.review == "pending"
    s.command("supervisor", "review", {"result": "hold"})
    assert next(t for t in s.S.tools if t["id"] == tc["id"])["status"] == "ok"
