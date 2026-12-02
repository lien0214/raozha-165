"""語音 agent 句庫（voice bank）：讀 bank_v1/*.yaml、展開 slot 變化句、檢查規則、匯出給 TTS。

設計見 docs/50-architecture/voice-bank.md。

    python -m raozha_common.voice.bank check            # 檢查＋各類句數
    python -m raozha_common.voice.bank export out.json  # 匯出 [[id, zh], ...]（給 TTS 批次合成）
"""

from __future__ import annotations

import itertools
import json
import re
import sys
from dataclasses import dataclass, field
from importlib import resources

import yaml

from raozha_common import sop as sopmod

MAX_CHARS = 40  # 長輩一次聽不了太多（不算標點與空白）


@dataclass(frozen=True)
class Line:
    id: str
    cat: str
    zh: str
    meta: dict = field(default_factory=dict, hash=False, compare=False)


def _expand(cat: str, raw: dict, values: dict) -> list[Line]:
    zh = raw["zh"]
    keys = re.findall(r"\{(\w+)\}", zh)
    if not keys:
        meta = {k: v for k, v in raw.items() if k not in ("id", "zh")}
        return [Line(raw["id"], cat, zh, meta)]
    only = raw.get("only", {})
    pools = [only.get(k, values[k]) for k in keys]
    out = []
    for combo in itertools.product(*pools):
        filled = dict(zip(keys, combo, strict=True))
        text = zh.format(**filled)
        out.append(Line(f"{raw['id']}@{'+'.join(combo)}", cat, text, {"template": raw["id"], **filled}))
    return out


def load(version: int = 1) -> list[Line]:
    root = resources.files("raozha_common.voice").joinpath(f"bank_v{version}")
    lines: list[Line] = []
    for f in sorted(root.iterdir(), key=lambda p: p.name):
        if not f.name.endswith(".yaml"):
            continue
        doc = yaml.safe_load(f.read_text(encoding="utf-8"))
        for raw in doc["lines"]:
            lines.extend(_expand(doc["cat"], raw, doc.get("values", {})))
    return lines


def problems(lines: list[Line]) -> list[str]:
    banned = sopmod.load("counter-care", 3).banned
    out, seen = [], set()
    for ln in lines:
        if ln.id in seen:
            out.append(f"{ln.id}: id 重複")
        seen.add(ln.id)
        n = len(re.sub(r"[\s，。？！、「」：；…,.?!]", "", ln.zh))
        if n > MAX_CHARS:
            out.append(f"{ln.id}: {n} 字，超過 {MAX_CHARS}")
        for w in banned:
            if w in ln.zh:
                out.append(f"{ln.id}: 含禁用語「{w}」")
        if re.search(r"[0-9]", ln.zh):
            out.append(f"{ln.id}: 有阿拉伯數字（TTS 念法不穩，請寫成國字，例如 一六五）")
    return out


def main(argv: list[str]) -> int:
    lines = load()
    if argv[:1] == ["export"]:
        # 給 TTS 的文字：有 tts 欄位就用它（例如「一 六 五」，避免念成「一百六十五」）
        rows = [[ln.id, ln.meta.get("tts", ln.zh)] for ln in lines]
        json.dump(rows, open(argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=0)
        print(f"{len(lines)} 句 → {argv[1]}")
        return 0
    counts: dict[str, int] = {}
    for ln in lines:
        counts[ln.cat] = counts.get(ln.cat, 0) + 1
    for c, n in counts.items():
        print(f"{c:10s} {n}")
    print(f"{'total':10s} {len(lines)}")
    bad = problems(lines)
    for p in bad:
        print("  ✗", p)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
