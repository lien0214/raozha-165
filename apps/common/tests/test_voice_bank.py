from raozha_common.voice import bank


def test_bank_loads_and_passes_rules():
    lines = bank.load()
    assert len(lines) >= 400
    assert bank.problems(lines) == []


def test_slotfill_expands_each_value():
    ids = {ln.id for ln in bank.load()}
    assert "slot.family.dial@兒子" in ids and "slot.txn.cancelled@提款" not in ids
