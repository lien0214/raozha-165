import json

from raozha_agent.retrieval import CaseIndex, tokens


def corpus(tmp_path):
    rows = [
        {
            "id": "a1",
            "source": "165打詐儀錶板-詐騙案例",
            "url": "u1",
            "title": "假檢警要求轉入監管帳戶",
            "published_at": "2026-11-01",
            "summary": "自稱檢察官要求把存款轉到監管帳戶",
            "text": "對方自稱地檢署檢察官，說我的帳戶涉及洗錢，要我把錢轉到監管帳戶，而且不能跟家人說。" * 2,
            "patterns": ["AUTHORITY_CLAIM", "SAFE_ACCOUNT", "SECRECY_REQUEST"],
            "scam_types": ["假冒檢警"],
            "counter_intercept": False,
            "elder": True,
            "redistribute": False,
        },
        {
            "id": "n1",
            "source": "中央社CNA",
            "url": "u2",
            "title": "行員攔阻假投資",
            "published_at": "2025-08-01",
            "summary": "群組老師保證獲利，行員識破",
            "text": "一名長者加入投資群組，老師保證獲利，臨櫃匯款時行員識破，成功攔阻。" * 2,
            "patterns": ["HIGH_RETURN", "ONLINE_ONLY"],
            "scam_types": ["假投資"],
            "counter_intercept": True,
            "elder": True,
            "redistribute": False,
        },
        {
            "id": "f1",
            "source": "165全民防騙網-常見問答",
            "url": "u3",
            "title": "常見問答",
            "published_at": "2025-01-01",
            "summary": "問答",
            "text": "監管帳戶是什麼？" * 10,
            "patterns": ["SAFE_ACCOUNT"],
            "scam_types": ["其他"],
            "redistribute": False,
        },
    ]
    p = tmp_path / "articles.jsonl"
    p.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    return CaseIndex.load(str(p))


def test_tokens_bigrams():
    assert tokens("監管帳戶 LINE") == ["監管", "管帳", "帳戶", "line"]


def test_search_ranks_by_text_and_pattern_overlap(tmp_path):
    ix = corpus(tmp_path)
    assert ix.get("f1") is None  # 常見問答不當案例
    hits = ix.search("檢察官叫我把錢轉到監管帳戶", ["AUTHORITY_CLAIM", "SAFE_ACCOUNT"])
    assert hits[0]["id"] == "a1" and set(hits[0]["hit"]) == {"AUTHORITY_CLAIM", "SAFE_ACCOUNT"}
    assert all(h["id"] != "n1" for h in hits)  # 沒有共同的對話特徵就不列
    assert hits[0]["body"] and "官方案例" in hits[0]["src"]


def test_news_shows_only_summary(tmp_path):
    ix = corpus(tmp_path)
    h = ix.search("老師保證獲利", ["HIGH_RETURN"])[0]
    assert h["id"] == "n1" and h["body"] == ["群組老師保證獲利，行員識破"] and "新聞摘要" in h["src"]


def test_missing_corpus_returns_none():
    assert CaseIndex.load("/nope/articles.jsonl") is None and CaseIndex.load("") is None
