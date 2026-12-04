"""專案的 port 與連結：服務啟動時讀 config.yaml（沒有就讀 config-example.yaml，再沒有就用內建預設值）。

環境變數 RAOZHA_CONFIG 可指定檔案；設成空字串＝不讀檔（測試用）。
容器裡（RAOZHA_IN_DOCKER=1）用 links_docker，其他用 links。
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import yaml


def find() -> Path | None:
    given = os.environ.get("RAOZHA_CONFIG")
    if given is not None:
        if not given:
            return None
        p = Path(given)
        if not p.is_file():
            raise FileNotFoundError(f"RAOZHA_CONFIG: {p}")
        return p
    for d in (Path.cwd(), *Path.cwd().parents):
        for name in ("config.yaml", "config-example.yaml"):
            # 只認這個專案的設定檔（有範本在旁邊），不要誤讀別的專案的 config.yaml
            if (d / "config-example.yaml").is_file() and (d / name).is_file():
                return d / name
    return None


@lru_cache
def load() -> dict:
    p = find()
    if p is None:
        return {}
    d = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
    if not isinstance(d, dict) or any(not isinstance(v, dict) for v in d.values()):
        raise ValueError(f"{p}: 格式要是兩層（區塊 → 鍵: 值）")
    return d


def port(name: str, default: int) -> int:
    v = load().get("ports", {}).get(name, default)
    if isinstance(v, bool) or not isinstance(v, int) or not 0 < v < 65536:
        raise ValueError(f"config ports.{name}: {v!r} 不是有效的 port")
    return v


def link(name: str, default: str) -> str:
    section = "links_docker" if os.environ.get("RAOZHA_IN_DOCKER") == "1" else "links"
    v = load().get(section, {}).get(name)
    return str(v) if v is not None else default
