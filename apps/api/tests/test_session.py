"""session 狀態機與規則引擎（不需要資料庫）。"""

import itertools

import pytest

from raozha_api import rules as R
from raozha_api.session import CommandError, Session, customer_view, replay, supervisor_view, teller_view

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


@pytest.fixture(autouse=True)
def demo_cases(monkeypatch):
    """這個檔案的測試用內建的 7 則示範案例（R.CASES），不受其他測試建立 Hub 時載入的案例庫影響。"""
    monkeypatch.setattr(R, "CASE_INDEX", None)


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
    assert v["instr"]["slot"] == "purpose" and v["instr"]["title"] == "請問這筆錢要做什麼用的呢？"
    assert v["stage"] == "gather" and "level" not in v  # 不分級
    assert not any(e["type"] == "case_proposal.created" for e in s.S.events)


def test_listed_account_still_asks_everything_first():
    """收款帳戶被列管：一開始就是疑點，但還是先把資訊問完，不會一開場就叫客戶打 165。"""
    s = listening(payee={**MULE, "status": "suspicious"})
    s.S.txn["patterns"].append("MULE_SIGNALS")
    s.S.patterns["MULE_SIGNALS"] = [None]
    s.S.pattern_order.append("MULE_SIGNALS")
    v = teller_view(s.S)
    assert v["doubts"] and v["stage"] == "gather" and v["instr"]["slot"] == "purpose"
    say(s, "T：跟您確認一下匯款的原因", "C：檢察官說我表弟被起訴了，要先匯一筆錢")
    v = teller_view(s.S)
    assert v["stage"] == "gather" and v["pending_tool"] is None  # 還在問：不提議任何處置
    assert {x["id"]: x["st"] for x in v["slots"]}["purpose"] == "known"  # 照著畫面問、客戶回答了 → 打勾


def test_normal_case_asks_everything_then_decides_without_165():
    s = listening(payee=GRANDSON, source="savings", amount=20_000, first=False)
    say(
        s,
        "T：請問這筆錢要做什麼用的呢？",
        "C：給外孫繳學費。",
        "T：這件事是誰跟您說的呢？",
        "C：我自己要給的。",
        "T：有說今天一定要辦好嗎？",
        "C：下禮拜前就好。",
        "T：有人交代您不要跟家人說嗎？",
        "C：沒有啊。",
        "T：您現在手機有在通話嗎？",
        "C：沒有。",
    )
    v = teller_view(s.S)
    assert all(x["st"] == "known" for x in v["slots"]), v["slots"]
    assert v["stage"] == "decide" and "沒有發現疑點" in v["instr"]["title"]
    assert not [t for t in s.S.tools if not t.get("auto")]  # 沒有疑點：不提議任何處置（也不會叫客戶打 165）
    assert teller_view(s.S)["close_draft"]["outcome"] == "safe"


def test_payee_mismatch_needs_money_to_go_to_that_relative():
    s = listening()
    say(s, "C：我兒子叫我先匯。")  # 兒子不是收款人
    assert "PAYEE_MISMATCH" not in s.S.patterns
    say(s, "C：表弟出事了。")  # 表弟也是家人（稱謂補齊），但沒說錢是給他的
    assert "表弟" in s.S.relations and "PAYEE_MISMATCH" not in s.S.patterns


def test_payee_mismatch_from_database_relatives():
    s = listening()
    say(s, "C：要匯給我外孫，他要買房子。")
    assert "PAYEE_MISMATCH" in s.S.patterns
    detail = next(e["payload"]["detail"] for e in s.S.events if e["payload"].get("code") == "PAYEE_MISMATCH")
    assert "王品澔" in detail and "陳宥辰" in detail


def test_insist_while_gathering_shows_reassure_then_keeps_asking():
    s = listening()
    say(s, "T：請問這筆錢要做什麼用的？", "C：買房子，我還是要匯，快一點。")
    v = teller_view(s.S)
    assert v["stage"] == "gather" and "例行流程" in v["instr"]["note"]
    say(s, "T：這是每位客戶都會走的例行流程，不是針對您喔。")
    v = teller_view(s.S)
    assert "note" not in v["instr"] and v["stage"] == "gather"


def test_teller_can_correct_slots_and_skip_rest():
    s = listening()
    s.command("teller", "slot", {"slot": "purpose", "st": "known"})
    assert teller_view(s.S)["instr"]["slot"] != "purpose"
    s.command("teller", "slot", {"slot": "purpose", "st": "todo"})
    assert teller_view(s.S)["instr"]["slot"] == "purpose"
    s.command("teller", "skip_rest")
    assert teller_view(s.S)["stage"] == "decide"  # 沒有疑點


# ---------------------------------------------------------------- 有疑點之後


def opened(**kw):
    s = listening(**kw)
    say(s, "T：請問這筆錢要做什麼用的？", "C：要給外孫買房子。", "C：不能跟他講，檢察官說案子還在查。")
    return s


def gathered(**kw):
    s = opened(**kw)
    s.command("teller", "skip_rest")
    return s


def test_slots_fill_from_conversation():
    s = opened()
    v = teller_view(s.S)
    st = {x["id"]: x for x in v["slots"]}
    assert st["purpose"]["st"] == "known" and st["payee"]["st"] == "known"
    assert st["secrecy"]["st"] == "known" and st["who_told"]["st"] == "known"  # 保密、自稱檢警
    assert "PAYEE_MISMATCH" in s.S.patterns and v["stage"] == "gather"
    say(s, "T：林伯伯，檢察官是怎麼跟您聯絡的？")
    assert teller_view(s.S)["instr"]["done"] == "問對方怎麼聯絡客戶"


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
    assert teller_view(s.S)["pending_tool"] is None  # 還沒問完：先不處置
    s.command("teller", "skip_rest")
    v = teller_view(s.S)
    assert v["stage"] == "intervene" and v["instr"]["step"] == "case"
    assert v["pending_tool"]["name"] == "show_customer_case"
    s.command("teller", "approve_tool", {"tool_id": v["pending_tool"]["id"], "speak": True})
    cv = customer_view(s.S)
    assert cv["screen"] == "case" and cv["case"]["id"] == v["pending_tool"]["case_id"]
    assert any(t["name"] == "speak_to_customer" for t in s.S.tools)
    s.command("customer", "read")
    assert customer_view(s.S)["screen"] == "serving"
    assert s.S.steps["case"]["st"] == "done" and teller_view(s.S)["instr"]["step"] == "family"


def test_ladder_case_family_then_165_and_withdraw():
    """有疑點的處置由輕到重：案例 → 家人（客戶不願意可略過）→ 165；客戶不辦了就直接決定。"""
    s = gathered()
    tc = teller_view(s.S)["pending_tool"]
    assert tc["name"] == "show_customer_case"
    s.command("teller", "reject_tool", {"tool_id": tc["id"]})  # 行員略過案例
    v = teller_view(s.S)
    assert v["instr"]["step"] == "family" and v["instr"]["optional"]
    assert v["pending_tool"]["name"] == "dial_family_speaker"  # 跟 165 一樣：行員撥出，不是請客戶自己打
    s.command("teller", "step", {"step": "family", "result": "declined"})  # 客戶不想讓家人知道
    v = teller_view(s.S)
    assert v["instr"]["step"] == "call165" and v["pending_tool"]["name"] == "dial_165_speaker"
    s.command("teller", "approve_tool", {"tool_id": v["pending_tool"]["id"]})
    assert customer_view(s.S)["screen"] == "calling" and teller_view(s.S)["instr"]["mode"] == "call"
    s.command("teller", "call_result", {"result": "fraud"})
    assert s.S.steps["call165"]["st"] == "done" and teller_view(s.S)["stage"] == "decide"
    say(s, "C：那我今天先不要匯了。")
    v = teller_view(s.S)
    assert v["decision_signal"] == "withdraw" and v["instr"]["mode"] == "decide"
    s.command("teller", "decide", {"decision": "withdraw"})
    assert customer_view(s.S)["screen"] == "withdrawn"
    d = teller_view(s.S)["close_draft"]
    assert d["outcome"] == "withdrew" and "report" in d["follows"] and "不願意讓家人知道" in d["reason"]
    s.command("teller", "close", {"outcome": d["outcome"], "reason": d["reason"], "follows": d["follows"]})
    assert s.S.phase == "closed"
    types = [e["type"] for e in s.S.events]
    assert {"followup.scheduled", "report.drafted", "case_pattern.submitted", "transaction.cancelled"} <= set(types)
    assert not [e for e in s.S.events if "direction" in e["payload"]]  # 撤回：沒有任何金流


def test_family_call_like_165():
    """問家人：銀行系統帶出登記的家人 → 行員撥出（臨櫃擴音）→ 客戶螢幕顯示 → 記下結果後螢幕回到服務中。"""
    s = gathered()
    s.command("teller", "reject_tool", {"tool_id": teller_view(s.S)["pending_tool"]["id"]})
    tc = teller_view(s.S)["pending_tool"]
    assert tc["name"] == "dial_family_speaker" and "銀行系統登記的家人" in tc["why"]
    s.command("teller", "approve_tool", {"tool_id": tc["id"]})
    cv = customer_view(s.S)
    assert cv["screen"] == "family_call" and cv["relation"]
    assert "在線上" in teller_view(s.S)["instr"]["title"]
    s.command("teller", "step", {"step": "family", "result": "unreachable"})
    assert s.S.steps["family"] == {"st": "skipped", "res": "家人沒有接"}
    assert customer_view(s.S)["screen"] == "serving" and teller_view(s.S)["instr"]["step"] == "call165"
    assert not any(t["name"] == "notify_trusted_contact" for t in s.S.tools)


def test_family_denies_counts_as_doubt():
    s = gathered()
    s.command("teller", "reject_tool", {"tool_id": teller_view(s.S)["pending_tool"]["id"]})
    s.command("teller", "step", {"step": "family", "result": "denied"})
    assert s.S.denial and "家人表示不知情" in teller_view(s.S)["doubts"]


def test_withdraw_mid_conversation_goes_straight_to_decide():
    s = opened()
    say(s, "C：那我今天先不要匯了。")
    assert teller_view(s.S)["stage"] == "decide"


def phone_session():
    clock = itertools.count(1000, 5)
    s = Session.start("SES-04-abcd", "04", "S0001", CUSTOMER, txn(), [], clock=lambda: next(clock), channel="phone")
    s.command("teller", "verbal_consent", {"yes": True})
    return s


def test_phone_channel_uses_phone_tools_and_165_conference():
    s = phone_session()
    v = teller_view(s.S)
    assert v["instr"]["slot"] == "purpose"
    say(s, "T：跟您確認一下匯款的原因？", "C：要給外孫買房子。", "C：不能跟他講，檢察官說案子還在查。")
    s.command("teller", "skip_rest")
    v = teller_view(s.S)
    assert v["pending_tool"]["name"] == "read_case_aloud" and v["pending_tool"]["script"]  # 電話上：念給客戶聽
    s.command("teller", "approve_tool", {"tool_id": v["pending_tool"]["id"]})
    assert s.S.steps["case"]["st"] == "done"
    v = teller_view(s.S)
    assert v["pending_tool"]["name"] == "conference_family"  # 電話：邀家人加入通話
    s.command("teller", "step", {"step": "family", "result": "declined"})  # 提議要跟著失效
    v = teller_view(s.S)
    assert v["pending_tool"]["name"] == "conference_165" and "電話" in v["instr"]["title"]
    s.command("teller", "approve_tool", {"tool_id": v["pending_tool"]["id"]})
    started = [e for e in s.S.events if e["type"] == "call.started"][-1]
    assert started["payload"]["mode"] == "conference"
    s.command("desk", "say", {"text": "檢察官不會要民眾匯款到任何帳戶喔。"})
    assert teller_view(s.S)["turns"][-1]["who"] == "165 專員"
    s.command("desk", "call_result", {"result": "fraud"})
    assert s.S.call_result == "fraud" and teller_view(s.S)["stage"] == "decide"
    names = {t["name"] for t in s.S.tools}
    assert not names & {"show_customer_case", "show_customer_comparison", "dial_165_speaker"}


def test_insist_goes_to_supervisor_without_line_notice():
    """客戶堅持 → 主管覆核；不再提議 LINE／簡訊通知家人（家人改在處置步驟由行員撥出）。"""
    s = opened()
    say(s, "C：可是他說今天不匯帳戶會被凍結，我還是要匯。")
    assert s.S.decision_signal == "insist"
    s.command("teller", "decide", {"decision": "review"})
    assert s.S.review == "pending"
    assert not any(t["name"] == "notify_trusted_contact" for t in s.S.tools)
    s.command("supervisor", "review", {"result": "hold"})
    assert customer_view(s.S)["screen"] == "held"
    assert teller_view(s.S)["close_draft"]["outcome"] == "escalated"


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


def affect_cue(s):
    return next((c for c in teller_view(s.S)["cues"] if c["tag"] == "語氣"), None)


def test_text_fear_shows_soothing_cue_without_changing_flow():
    s = listening()
    before = teller_view(s.S)
    say(s, "T：請問這筆錢要做什麼用的？", "C：我好怕，不知道該怎麼辦。")
    c = affect_cue(s)
    assert c and "害怕" in c["text"] and c["say"] and c["src"] == "依客戶說的話"
    assert teller_view(s.S)["cues"][0]["tag"] == "語氣"  # 放最上面
    v = teller_view(s.S)
    assert v["stage"] == before["stage"] and v["doubts"] == before["doubts"]  # 不影響疑點與流程
    assert "affect" not in customer_view(s.S)  # 客戶畫面看不到


def test_audio_emotion_alone_counts_only_when_confident():
    s = listening()
    s.command("customer", "say", {"text": "好啦。", "emotion": {"label": "angry", "score": 0.93}})
    c = affect_cue(s)
    assert c and "不耐煩" in c["text"] and c["src"] == "依聲音・僅供參考"
    s2 = listening()
    s2.command("customer", "say", {"text": "好啦。", "emotion": {"label": "angry", "score": 0.4}})
    assert affect_cue(s2) is None  # 信心不夠：不算


def test_text_and_audio_agree_and_cue_fades_after_two_calm_turns():
    s = listening()
    s.command("customer", "say", {"text": "我是不是被騙了，我怎麼這麼笨。", "emotion": {"label": "sad", "score": 0.95}})
    assert affect_cue(s)["src"] == "依說的話與聲音"
    say(s, "C：要給孫子繳學費。")
    assert affect_cue(s) is not None  # 一句平靜：還在
    say(s, "C：下禮拜要繳。")
    assert affect_cue(s) is None  # 連續兩句沒有情緒：消失


def test_emotion_is_sanitized_and_replayable():
    s = listening()
    s.command("customer", "say", {"text": "蛤？什麼意思？", "emotion": {"label": "neutral", "score": 0.99, "x": "<b>"}})
    t = s.S.turns[-1]
    assert t["emotion"] == {"label": "neutral", "score": 0.99}  # 只留 label、score
    assert affect_cue(s)["text"].startswith("客戶好像沒聽懂")
    assert teller_view(replay(s.S.events)) == teller_view(s.S)


def test_teller_turns_never_get_affect():
    s = listening()
    say(s, "T：您不要怕，我們慢慢來。")
    assert affect_cue(s) is None


# ---------------------------------------------------------------- 操作錯誤與例外情境（docs/60-quality/edge-cases.md）


def test_failed_command_changes_nothing():
    """E-67：指令出錯時，狀態與 events 都不能留下一半。"""
    s = gathered()
    before_events, before_new, before_view = len(s.S.events), len(s.new), teller_view(s.S)
    with pytest.raises(CommandError):
        s.command("teller", "close", {"outcome": "safe", "reason": "x"})  # 有疑點：被擋
    assert len(s.S.events) == before_events and len(s.new) == before_new
    assert teller_view(s.S) == before_view
    with pytest.raises(CommandError):  # 執行到一半才出錯：已經 emit 的也要撤回
        s.command("teller", "decide", {"decision": "nope"})
    assert len(s.S.events) == before_events and teller_view(s.S) == before_view


def test_cannot_close_safe_with_doubts_or_during_review():
    s = gathered()
    with pytest.raises(CommandError, match="有疑點"):  # E-02
        s.command("teller", "close", {"outcome": "safe", "reason": "照常"})
    s.command("teller", "request_review")
    with pytest.raises(CommandError, match="主管覆核中"):  # E-03
        s.command("teller", "close", {"outcome": "unresolved", "reason": "x"})
    s.command("supervisor", "review", {"result": "hold"})
    s.command("teller", "close", {"outcome": "unresolved", "reason": "主管暫緩"})
    assert s.S.txn_status == "held"


def test_supervisor_view_clears_after_close():
    s = gathered()
    s.command("teller", "request_review")
    assert supervisor_view(s.S)["pending"]
    s.S.phase = "closed"  # 模擬結案後（E-58）
    assert not supervisor_view(s.S)["pending"]


def test_review_done_before_decision_follows_supervisor():
    """E-16：先請主管覆核、主管同意，行員才選「仍要辦理」→ 依主管決定入帳。"""
    s = gathered()
    s.command("teller", "request_review")
    s.command("supervisor", "review", {"result": "proceed"})
    s.command("teller", "decide", {"decision": "review"})
    assert s.S.txn_status == "posted"


def test_teller_reset_slot_sticks_until_new_answer():
    """E-06：行員把 AI 打勾的用途改回「還不知道」，同一句不能馬上又被勾回去。"""
    s = listening(payee=GRANDSON, source="savings", amount=20_000)
    say(s, "T：請問這筆錢要做什麼用的？", "C：給外孫繳學費。")
    assert s.S.slots["purpose"]["st"] == "known"
    s.command("teller", "slot", {"slot": "purpose", "st": "todo"})
    assert slot_state(s, "purpose") == "todo"
    say(s, "C：好。")  # 沒有新的用途說法
    assert slot_state(s, "purpose") == "todo"
    say(s, "T：請問這筆錢要做什麼用的？", "C：其實是要付房子頭期款。")
    assert slot_state(s, "purpose") == "known"


def slot_state(s, sid):
    return next(x["st"] for x in teller_view(s.S)["slots"] if x["id"] == sid)


def test_push_and_retract():
    s = gathered()
    s.command("teller", "push_safety")
    assert customer_view(s.S)["screen"] == "safety"
    s.command("teller", "retract_push")  # E-11：客戶一直不按看完
    assert customer_view(s.S)["screen"] == "serving"
    with pytest.raises(CommandError):
        s.command("teller", "retract_push")


def test_phone_cannot_push_screens_or_consent_from_customer_screen():
    s = phone_session()
    with pytest.raises(CommandError):  # E-10
        s.command("teller", "push_safety")
    assert customer_view(s.S)["screen"] == "standby"  # E-31
    clock = itertools.count(1000, 5)
    s2 = Session.start("SES-05-abcd", "05", "S0001", CUSTOMER, txn(), [], clock=lambda: next(clock), channel="phone")
    with pytest.raises(CommandError, match="verbal"):
        s2.command("customer", "consent", {"yes": True})


def test_phone_no_answer_keeps_mobile_transfer_held():
    """E-38：電話沒接通，不能照常完成被暫停的手機轉帳。"""
    clock = itertools.count(1000, 5)
    t = {**txn(source="savings", amount=40_000), "ref": "MT-1234"}
    s = Session.start("SES-06-abcd", "06", "S0001", CUSTOMER, t, [], clock=lambda: next(clock), channel="phone")
    d = teller_view(s.S)["close_draft"]
    assert d["outcome"] == "no_answer"
    with pytest.raises(CommandError):
        s.command("teller", "close", {"outcome": "nc_done", "reason": "x"})
    s.command("teller", "close", {"outcome": "no_answer", "reason": d["reason"]})
    assert s.S.txn_status == "held" and s.S.phase == "closed"


def test_cancel_165_when_not_connected():
    s = phone_session()
    say(s, "T：跟您確認一下匯款的原因？", "C：要給外孫買房子。", "C：不能跟他講，檢察官說案子還在查。")
    s.command("teller", "skip_rest")
    s.command("teller", "approve_tool", {"tool_id": teller_view(s.S)["pending_tool"]["id"]})  # 念案例
    s.command("teller", "step", {"step": "family", "result": "declined"})
    s.command("teller", "approve_tool", {"tool_id": teller_view(s.S)["pending_tool"]["id"]})  # 邀 165
    assert s.S.call == "calling"
    s.command("teller", "cancel_165")
    v = teller_view(s.S)
    assert s.S.call is None and s.S.steps["call165"]["st"] == "skipped" and v["stage"] == "decide"


def test_voice_emotion_is_passed_to_the_agent_only_when_confident():
    from raozha_api.session import _voice

    assert _voice({"sp": "C", "emotion": {"label": "fearful", "score": 0.9}}) == "害怕（0.90）"
    assert _voice({"sp": "C", "emotion": {"label": "fearful", "score": 0.5}}) == ""
    assert _voice({"sp": "C", "emotion": {"label": "happy", "score": 0.9}}) == ""
    assert _voice({"sp": "T", "emotion": {"label": "angry", "score": 0.9}}) == ""
