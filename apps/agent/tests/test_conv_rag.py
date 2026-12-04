from raozha_agent.conv_rag import ConvIndex, Turn, context_text, is_backchannel


def T(i, fam, group, q, c, codes=(), nxt="", out="withdraw"):
    return Turn(f"{fam}#{i}", fam, fam, "t", "dev", group, "", i, q, c, list(codes), nxt, [], out)


TURNS = [
    T(1, "a", "假冒檢警", "錢要做什麼用？", "要轉到監管帳戶保管比較安全", ["SAFE_ACCOUNT"], "對方怎麼聯絡您的？"),
    T(2, "a", "假冒檢警", "對方怎麼聯絡您的？", "檢察官打電話來說我帳戶洗錢", ["AUTHORITY_CLAIM"], "要不要打給家人？"),
    T(1, "b", "正常", "錢要做什麼用？", "要付孫子的學費", [], "好的", "insist"),
    T(1, "c", "假投資", "錢要做什麼用？", "老師說投資保證每個月賺兩成", ["GUARANTEED_RETURN"], "有見過老師嗎？"),
]


class Fake(ConvIndex):
    """不連資料庫：dense 用固定的 cosine。"""

    def __init__(self, cos):
        super().__init__(TURNS)
        self.cos = cos

    def _dense(self, text, limit=60):
        return dict(self.cos)


def test_backchannel():
    assert is_backchannel("對")
    assert is_backchannel("好啦。")
    assert is_backchannel("嗯嗯")
    assert not is_backchannel("要轉到監管帳戶")
    assert context_text("", "x") == "客戶：x"


def test_bm25_only_when_no_vectors():
    ix = ConvIndex(TURNS)
    hs = ix.search("錢要做什麼用？", "我要把錢轉去監管帳戶", ["SAFE_ACCOUNT"], k=2)
    assert hs[0]["id"] == "a#1" and hs[0]["next_q"] == "對方怎麼聯絡您的？"
    assert ix.last_mode == "bm25"


def test_one_hit_per_family_and_gate():
    ix = Fake({0: 0.9, 1: 0.88, 2: 0.6, 3: 0.75})
    hs = ix.search("", "他們叫我把錢放到安全的地方", [], k=3)
    assert [h["id"] for h in hs] == ["a#1", "c#1"]  # 同一家只取一筆；0.6 低於門檻不顯示
    assert ix.last_mode == "hybrid"


def test_codes_pull_matching_moment():
    ix = Fake({0: 0.8, 1: 0.8, 2: 0.8, 3: 0.8})
    hs = ix.search("", "那個人說會賺很多", ["GUARANTEED_RETURN"], k=1)
    assert hs[0]["group"] == "假投資"
