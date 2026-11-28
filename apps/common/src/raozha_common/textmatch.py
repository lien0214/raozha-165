"""原句比對：LLM 給的證據（quote）必須真的出現在逐字稿裡。

ASR 與 LLM 的標點、空白、全半形常常不同，所以比對前先正規化；
LLM 有時會把「台」寫成「臺」，或簡體字，這裡也一併處理常見的幾個。
"""

from __future__ import annotations

import re
import unicodedata

_PUNCT = re.compile(r"[\s　，。、！？；：「」『』（）()【】《》〈〉…—\-,.!?;:'\"~～]+")
_VARIANTS = str.maketrans({"臺": "台", "裏": "裡", "着": "著", "爲": "為", "妳": "你", "祢": "你"})


def norm(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "")
    t = t.translate(_VARIANTS)
    return _PUNCT.sub("", t).lower()


def contains(haystack: str, quote: str, min_len: int = 2) -> bool:
    """quote（正規化後）是否出現在 haystack 裡。太短的 quote 不算證據。"""
    q = norm(quote)
    return len(q) >= min_len and q in norm(haystack)


def find_banned(text: str, words: list[str]) -> str | None:
    t = norm(text)
    return next((w for w in words if norm(w) in t), None)
