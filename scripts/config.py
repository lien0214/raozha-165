"""給 shell、Makefile 用：讀 config.yaml（不需要安裝套件；檔案固定兩層）。

python3 scripts/config.py get ports.api 8000   # 印出一個值
python3 scripts/config.py env                  # 印出 docker compose 要的變數
"""

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def path() -> Path:
    p = ROOT / "config.yaml"
    return p if p.is_file() else ROOT / "config-example.yaml"


def load() -> dict:
    out, sec = {}, None
    for line in path().read_text(encoding="utf-8").splitlines():
        if m := re.match(r"(\w+):\s*(#.*)?$", line):
            sec = out.setdefault(m[1], {})
        elif (m := re.match(r"\s+(\w+):\s*(.*?)(\s+#.*)?$", line)) and sec is not None:
            sec[m[1]] = m[2].strip().strip("\"'")
    return out


def main() -> None:
    c = load()
    if sys.argv[1] == "get":
        s, k = sys.argv[2].split(".")
        print(c.get(s, {}).get(k) or (sys.argv[3] if len(sys.argv) > 3 else ""))
    else:
        print(f"RAOZHA_CONFIG_FILE={path()}")
        for k, v in c.get("ports", {}).items():
            print(f"RAOZHA_PORT_{k.upper()}={int(v)}")


if __name__ == "__main__":
    main()
