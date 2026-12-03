"""RAG 檢索：分段、種類、RRF 融合（不需要資料庫與向量服務：向量排名用假的）。"""

from raozha_agent.rag import RagIndex, chunk, kind_of
from raozha_agent.retrieval import Doc


def doc(i, title, text, patterns, source="165打詐儀錶板-詐騙案例"):
    return Doc(
        id=i,
        title=title,
        source=source,
        date="",
        url="",
        summary=text[:40],
        text=text,
        patterns=patterns,
        scam_types=["假冒檢警"],
        counter_intercept=False,
        elder=True,
        redistribute=False,
    )


def test_chunk_keeps_title_and_splits_long_text():
    d = doc("a", "標題", "第一段" * 60 + "\n" + "第二段" * 60, ["SAFE_ACCOUNT"])
    parts = chunk(d, size=100)
    assert parts[0].startswith("標題。") and len(parts) > 2 and all(len(p) <= 150 for p in parts)


def test_kind_of():
    assert kind_of(doc("a", "t", "x", [], source="虛構示範案例")) == "fictional"
    assert kind_of(doc("a", "t", "x", [], source="金管會-新聞稿")) == "official"
    assert kind_of(doc("a", "t", "x", [], source="中央社CNA")) == "news"


def test_vector_rank_lifts_semantic_match(monkeypatch):
    words = doc("w", "監管帳戶", "監管帳戶 監管帳戶 文字很像但不相關" * 3, ["SAFE_ACCOUNT"])
    meaning = doc("m", "把錢移到指定地方保護", "對方說戶頭有問題，叫我把錢移到他們指定的地方保護" * 2, ["SAFE_ACCOUNT"])
    ix = RagIndex([words, meaning], db_url="", embedder=None)
    q = "監管帳戶 叫我把錢移到指定的地方保護"
    monkeypatch.setattr(ix, "_vector_ranks", lambda query, limit=40: {"m": 0, "w": 1})
    top = ix.search(q, ["SAFE_ACCOUNT"], k=2)
    assert ix.last_mode == "hybrid" and top[0]["id"] == "m"


def test_falls_back_to_bm25_without_vectors():
    ix = RagIndex([doc("a", "監管帳戶", "監管帳戶" * 20, ["SAFE_ACCOUNT"])], db_url="", embedder=None)
    assert ix.search("監管帳戶", ["SAFE_ACCOUNT"])[0]["id"] == "a" and ix.last_mode == "bm25"
