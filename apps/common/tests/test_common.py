from raozha_common import catalog, sop, textmatch
from raozha_common.observation import Finding, Observation, allowed


def test_catalog_consistent():
    assert "AUTHORITY_CLAIM" in catalog.PROPOSE_ON and "URGENCY" not in catalog.PROPOSE_ON
    assert "PAYEE_MISMATCH" not in catalog.CONVERSATION_CODES  # 由 harness 比對，不給 LLM 判斷
    defs = catalog.Catalog().conversation_definitions()
    assert "SAFE_ACCOUNT" in defs and "監管帳戶" in defs


def test_textmatch_tolerates_punctuation_and_variants():
    said = "他打電話來說，錢要先放到監管帳戶 不能跟我外孫講。"
    assert textmatch.contains(said, "錢要先放到監管帳戶，不能跟我外孫講")
    assert textmatch.contains("住在臺北", "住在台北")
    assert not textmatch.contains(said, "安全帳戶")
    assert not textmatch.contains(said, "錢")  # 太短不算證據
    assert textmatch.find_banned("這很像詐騙耶", catalog.BANNED_WORDS) == "詐騙"


def test_sop_loads_and_covers_goals():
    s = sop.load()
    pats = catalog.PATTERNS
    assert s.ref == "counter-care.v3" and not s.levels  # v3 不分級
    assert s.slots[0].id == "purpose" and all(c in pats for sl in s.slots for c in sl.fills)
    assert [x.id for x in s.steps] == ["case", "family", "call165"]  # 由輕到重，165 是最後手段
    assert s.steps[1].optional  # 很多長輩會瞞著家人：可以跳過
    for st in s.steps:  # 每一步在每個通路用的工具都是那個通路允許的
        for ch, tools in st.tools.items():
            assert set(tools) <= set(catalog.CHANNELS[ch]["tools"]) and set(tools) <= set(s.tools)
    assert s.reassure and s.goal("who_told") and s.goal("call165")
    assert sop.load(version=2).ref == "counter-care.v2"  # 舊版仍可載入（重播舊服務用）
    assert sop.load(version=1).ref == "counter-care.v1"
    assert s.responses["SAFE_ACCOUNT"].asks
    assert s.tools["notify_trusted_contact"].needs_supervisor


def test_observation_roundtrip():
    o = Observation(turn_id="u3", findings=[Finding(code="SAFE_ACCOUNT", quote="監管帳戶")], by="llm")
    assert Observation.model_validate_json(o.model_dump_json()).codes() == ["SAFE_ACCOUNT"]
    assert "SAFE_ACCOUNT" in allowed()["codes"]
