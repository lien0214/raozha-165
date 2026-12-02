"""台華互譯題目：教育部《臺灣台語常用詞辭典》例句（台語漢字／台羅／華語）＋ 我們 SOP 的固定句（只有華語）。

資料來源：g0v/moedict-data-twblg（辭典本文 CC BY-ND 3.0 TW，教育部；只拿來評測、不改寫內容，引用時要標示）。
用法：python build_set.py --out data/taigi-mt.jsonl [--n 300] [--seed 7]
"""

import argparse
import difflib
import json
import os
import random
import re
import urllib.request

URL = "https://raw.githubusercontent.com/g0v/moedict-data-twblg/master/dict-twblg.json"
SOP = os.path.join(os.path.dirname(__file__), "../../../apps/common/src/raozha_common/sops/counter-care.v3.yaml")


def dict_examples(path: str) -> list[dict]:
    if not os.path.exists(path):
        urllib.request.urlretrieve(URL, path)
    out = []
    for e in json.load(open(path, encoding="utf-8")):
        for h in e.get("heteronyms", []):
            for df in h.get("definitions", []):
                for ex in df.get("example", []):
                    m = re.match("￹(.*)￺(.*)￻(.*)", ex)
                    if not m:
                        continue
                    han, lo, zh = (x.strip() for x in m.groups())
                    # 只要完整句子（有標點）；台語跟華語太像的（例如「一家四个人。」）測不出懂不懂台語，不要
                    same = difflib.SequenceMatcher(None, han, zh).ratio()
                    if len(han) >= 6 and re.search("[。？！，]", han) and zh and same <= 0.6:
                        out.append({"tg_han": han, "tg_lo": lo, "zh": zh, "head": e.get("title", "")})
    return out


def sop_lines() -> list[str]:
    import yaml  # noqa: PLC0415

    s = yaml.safe_load(open(SOP, encoding="utf-8"))
    lines = [sl["ask"] for sl in s["slots"]] + [s["reassure"]]
    for a in s["affects"].values():
        lines += a["say"]
    return list(dict.fromkeys(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="data/taigi-mt.jsonl")
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--cache", default="data/dict-twblg.json")
    a = ap.parse_args()
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    ex = dict_examples(a.cache)
    random.Random(a.seed).shuffle(ex)
    rows = [{"id": f"D{i:04d}", "set": "dict", **x} for i, x in enumerate(ex[: a.n])]
    rows += [{"id": f"S{i:03d}", "set": "sop", "zh": z} for i, z in enumerate(sop_lines())]
    with open(a.out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(ex)} dictionary sentences → {a.n} sampled; + {len(rows) - a.n} SOP lines → {a.out}")


if __name__ == "__main__":
    main()
