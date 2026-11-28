"""模擬資料產生器的單元測試（不需要資料庫）。

執行：make test-seed
"""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import generate as G  # noqa: E402


@pytest.fixture(scope="module")
def gen():
    g = G.Gen()
    g.run()
    return g


def age(u):
    b = u.birth_date
    return G.TODAY.year - b.year - ((G.TODAY.month, G.TODAY.day) < (b.month, b.day))


def customers(g):
    return [u for u in g.users.values() if u.kind == "customer"]


def scenario_of(g):
    return {s["customer_id"]: s for s in g.scenarios}


# ---------------------------------------------------------------- 人數與組成


def test_population(gen):
    kinds = {k: sum(u.kind == k for u in gen.users.values()) for k in ("customer", "staff", "counterparty")}
    assert kinds == {"customer": 100, "staff": 4, "counterparty": 33}
    segs = [s["segment"] for s in gen.scenarios]
    assert {k: segs.count(k) for k in set(segs)} == {"elder_normal": 55, "elder_scam": 15, "elder_lookalike": 5, "under65": 25}


def test_segment_ages(gen):
    sc = scenario_of(gen)
    for u in customers(gen):
        if sc[u.id]["segment"] == "under65":
            assert age(u) < 65, u.id
        else:
            assert age(u) >= 65, u.id


def test_names_unique(gen):
    names = [u.name for u in gen.users.values()]
    assert len(names) == len(set(names))


def test_ids_prefix_match_kind(gen):
    prefix = {"customer": "C", "relative": "R", "counterparty": "P", "staff": "S"}
    for u in gen.users.values():
        assert u.id[0] == prefix[u.kind], u.id


def test_deterministic():
    a, b = G.Gen(), G.Gen()
    a.run()
    b.run()
    assert [(u.id, u.name, u.birth_date) for u in a.users.values()] == [(u.id, u.name, u.birth_date) for u in b.users.values()]
    assert len(a.events) == len(b.events)
    assert a.scenarios == b.scenarios


# ---------------------------------------------------------------- 家人關係


def test_relatives_link_both_ways(gen):
    for c in customers(gen):
        for rel in c.profile.get("relatives", []):
            r = gen.users[rel["user_id"]]
            assert r.kind == "relative"
            assert {"user_id": c.id, "relation": rel["relation"]} in r.profile["relation_to"]


def test_children_take_father_surname(gen):
    for c in customers(gen):
        if c.gender != "M":
            continue
        for rel in c.profile.get("relatives", []):
            if rel["relation"] in ("兒子", "女兒", "孫子", "孫女"):
                assert gen.users[rel["user_id"]].name[0] == c.name[0], (c.id, rel)


def test_relatives_younger_than_elder(gen):
    for c in customers(gen):
        for rel in c.profile.get("relatives", []):
            assert gen.users[rel["user_id"]].birth_date > c.birth_date


# ---------------------------------------------------------------- 情境與標準答案隔離

HIDDEN_WORDS = ("詐", "人頭", "mule", "coached", "假投資", "假檢警")


def test_request_never_contains_hidden_truth(gen):
    for s in gen.scenarios:
        text = json.dumps(s["request"], ensure_ascii=False)
        for w in HIDDEN_WORDS:
            assert w not in text, (s["customer_id"], w)


def test_db_payload_never_contains_hidden_truth(gen):
    """seed.sql 進資料庫的東西（users.profile、events.payload）不能洩漏答案。"""
    for u in gen.users.values():
        assert "mule" not in json.dumps(u.profile, ensure_ascii=False)
    for e in gen.events:
        text = json.dumps(e.payload, ensure_ascii=False)
        assert "mule" not in text and "coached" not in text


def test_scam_payee_is_mule_and_lookalike_payee_is_not(gen):
    for s in gen.scenarios:
        cp = s["request"].get("counterparty_id")
        if s["segment"] == "elder_scam" and cp:
            assert gen.hidden_counterparties.get(cp) == "mule"
        if s["segment"] == "elder_lookalike" and cp:
            assert cp not in gen.hidden_counterparties


def test_downpayment_story_contradiction(gen):
    """詐騙版：收款人戶名 ≠ 說的家人，且家人是成年人；真實版：收款人就是家人。"""
    for s in gen.scenarios:
        if s["scenario_type"] == "invest_downpayment":
            rel = gen.users[s["hidden"]["claimed_relative_id"]]
            assert rel.birth_date.year <= 2000
            assert s["request"]["to_name"] != rel.name
        if s["scenario_type"] == "real_downpayment":
            payee = gen.users[s["request"]["counterparty_id"]]
            assert payee.kind == "relative"
            assert s["request"]["to_name"] == payee.name


def test_scam_amount_far_above_baseline(gen):
    """詐騙金額要明顯高於這個人過去 12 個月最大一筆流出（觸發規則才有意義）。"""
    sc = scenario_of(gen)
    max_out = {}
    for e in gen.events:
        if e.payload.get("direction") == "out":
            max_out[e.user_id] = max(max_out.get(e.user_id, 0), e.payload["amount"])
    for cid, s in sc.items():
        if s["segment"] == "elder_scam":
            assert s["request"]["amount"] >= 3 * max_out.get(cid, 0), cid


# ---------------------------------------------------------------- 事件


def test_events_in_window_and_well_formed(gen):
    for e in gen.events:
        if e.type != "account.opened":
            assert e.occurred_at.date() < G.TODAY
        if "direction" in e.payload:
            assert e.payload["direction"] in ("in", "out")
            assert e.payload["amount"] > 0
            assert "account" in e.payload


def test_no_negative_balance(gen):
    bal = {}
    for e in sorted(gen.events, key=lambda e: e.occurred_at):
        p = e.payload
        if "direction" in p:
            k = (e.user_id, p["account"])
            bal[k] = bal.get(k, 0) + (p["amount"] if p["direction"] == "in" else -p["amount"])
    assert min(bal.values()) >= 0


def test_counter_events_have_teller(gen):
    staff = {u.id for u in gen.users.values() if u.kind == "staff"}
    for e in gen.events:
        if e.channel == "counter" and e.type in ("withdrawal", "transfer", "care_check.recorded"):
            assert e.actor_id in staff, e


def test_flagged_counterparties(gen):
    flagged = [e for e in gen.events if e.type == "account.flagged"]
    assert len(flagged) == 10
    assert {e.payload["status"] for e in flagged} == {"alert", "suspicious"}


def test_seed_sql_escapes_quotes(tmp_path, monkeypatch, gen):
    monkeypatch.setattr(G, "OUT", tmp_path)
    monkeypatch.setattr(G, "SEED_SQL", tmp_path / "seed.sql")
    monkeypatch.setattr(G, "SCENARIOS", tmp_path / "scenarios.json")
    monkeypatch.setattr(G, "REPO", tmp_path)
    gen.users["S0001"].profile["note"] = "O'Brien"
    gen.write()
    sql = (tmp_path / "seed.sql").read_text()
    assert "O''Brien" in sql
    assert sql.startswith("-- 由 db/seed/generate.py 產生")
    assert "truncate events, users" in sql
    del gen.users["S0001"].profile["note"]
