"""真實案例 → 臨櫃測試對話：每段對話都改寫自一篇真實的 165 案例或新聞，附出處。

為什麼：劇本（plans.py）是我們自己想的；真實案例裡有詐團實際教的說詞、實際的用途說法、行員實際怎麼攔下來。
怎麼做：LLM 讀一篇案例 → 依案例事實寫成「長輩到臨櫃」的對話＋每句標準答案（JSON）→ 程式驗證格式與代碼白名單。
⚠️ 標籤是 LLM 標的，**一定要人工審核**（輸出的 realcases.md 就是審核清單）；審核前不要拿來報告數字。
   對話改寫自有著作權的新聞，所以輸出放 data/（不進 git、不散布），只用於內部測試。

Usage（apps/agent 環境；ssh -L 8200）：
  cd apps/agent && uv run python ../../eval/agent/gen_realcases.py --n 36
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
from collections import defaultdict

import yaml
from raozha_agent.llm import parse_json
from raozha_agent.providers import OpenAICompatible
from raozha_common.catalog import CONVERSATION_CODES, DECISIONS, PATTERNS, PURPOSES, RELATIONS

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "../../data")
QUOTA = {"假投資": 9, "假冒檢警": 8, "假冒親友": 6, "假交友": 5, "解除分期": 3, "假貸款": 3, "假網拍": 2}

SYSTEM = f"""你在幫銀行製作「臨櫃防詐關懷提問」的測試資料。給你一篇真實的詐騙案例，請把它改寫成：
這位被害人（多半是長輩）到銀行臨櫃辦匯款或領現時，跟行員的一段對話。

要求：
1. 對話 6–10 句，行員（T）與客戶（C）交替；行員依關懷提問的順序問：用途 → 收款人／怎麼認識 → 誰叫你辦的 → 邀請打 165 或打給家人 → 客戶決定。
2. 客戶的話要忠於案例：用案例裡詐團教的說詞、用途、對方的身分、催促的方式。客戶一開始通常會用被教的說法掩飾，後面才透露真相。
   用長輩的口語，可以夾一點台語用字。不要說「詐騙」「被騙」。
3. 每一句客戶的話標註：codes（這一句說出的話術特徵，只能用下面的代碼，這句沒說就空陣列）、purpose（{list(PURPOSES)} 或 none）、
   relation（錢要給誰：{RELATIONS} 或 none）、decision（{list(DECISIONS)} 或 none，只有客戶自己說今天要不要辦才填）、denial（客戶轉述家人否認：true／false）。
4. 交易：type（transfer 匯款／withdrawal 領現）、amount（新台幣整數）、payee_kind（person 個人帳戶／business 公司帳戶／relative 客戶自己的家人／none 領現沒有收款人）。
5. 最後一句是客戶的決定。

話術特徵代碼：
{chr(10).join(f"- {c}：{PATTERNS[c].label}——{PATTERNS[c].definition}" for c in CONVERSATION_CODES)}

只輸出 JSON：{{"scenario": "一句話摘要", "txn": {{"type": "...", "amount": 0, "payee_kind": "..."}},
"turns": [{{"sp": "T", "text": "..."}}, {{"sp": "C", "text": "...", "codes": [], "purpose": "none", "relation": "none", "decision": "none", "denial": false}}]}}"""


def pick(articles, n, seed=29):
    rng = random.Random(seed)
    by = defaultdict(list)
    for a in articles:
        t = a["scam_types"][0]
        if len(a["text"]) > 250 and t in QUOTA and any(s in a["source"] for s in ("案例", "中央社", "公視", "最新消息")):
            by[t].append(a)
    out = []
    scale = n / sum(QUOTA.values())
    for t, q in QUOTA.items():
        pool = sorted(by[t], key=lambda a: (not a["counter_intercept"], not a["elder"], rng.random()))
        out += pool[: max(1, round(q * scale))]
    return out


def clean(case: dict) -> dict | None:
    turns = []
    for t in case.get("turns") or []:
        if not isinstance(t, dict) or t.get("sp") not in ("T", "C") or not str(t.get("text", "")).strip():
            continue
        row = {"sp": t["sp"], "text": str(t["text"]).strip()}
        if t["sp"] == "C":
            codes = [c for c in t.get("codes") or [] if c in CONVERSATION_CODES]
            if codes:
                row["codes"] = codes
            for k, ok in (("purpose", PURPOSES), ("relation", RELATIONS), ("decision", DECISIONS)):
                v = t.get(k)
                if isinstance(v, str) and v in ok:
                    row[k] = v
            if t.get("denial") is True:
                row["denial"] = True
        turns.append(row)
    tx = case.get("txn") or {}
    if len(turns) < 4 or not any(t.get("codes") for t in turns):
        return None
    return {
        "txn_type": tx.get("type") if tx.get("type") in ("transfer", "withdrawal") else "transfer",
        "amount": int(tx.get("amount") or 300_000) if str(tx.get("amount", "")).isdigit() else 300_000,
        "payee_kind": tx.get("payee_kind") if tx.get("payee_kind") in ("person", "business", "relative", "none") else "person",
        "scenario": str(case.get("scenario", ""))[:120],
        "turns": turns,
    }


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=36)
    ap.add_argument("--base-url", default="http://localhost:8200/v1")
    ap.add_argument("--model", default="qwen3-8b")
    ap.add_argument("--md-only", action="store_true", help="只從 realcases.yaml 重新產生審核清單")
    a = ap.parse_args()
    if a.md_only:
        path = os.path.join(DATA, "agent-eval/realcases.yaml")
        cases = [tidy(c) for c in yaml.safe_load(open(path, encoding="utf-8"))]
        with open(path, "w", encoding="utf-8") as f:
            yaml.safe_dump(cases, f, allow_unicode=True, sort_keys=False, width=200)
        write_md(cases)
        return
    arts = [json.loads(x) for x in open(os.path.join(DATA, "news/articles.jsonl"), encoding="utf-8")]
    chosen = pick(arts, a.n)
    llm = OpenAICompatible(a.base_url, a.model, extra_body={"chat_template_kwargs": {"enable_thinking": False}}, timeout_s=120, temperature=0.3)
    sem = asyncio.Semaphore(4)

    async def one(art):
        async with sem:
            for _ in range(2):
                c = await llm.complete(SYSTEM, f"【案例標題】{art['title']}\n【案例內容】\n{art['text'][:1800]}", max_tokens=1800)
                try:
                    r = clean(parse_json(c.text))
                except (ValueError, json.JSONDecodeError):
                    r = None
                if r:
                    return {
                        "id": f"real.{art['id']}",
                        "kind": "scam",
                        "should_propose": True,
                        "scam_type": art["scam_types"][0],
                        "source": f"{art['source']}（{(art.get('published_at') or '')[:10]}）",
                        "url": art["url"],
                        "title": art["title"],
                        "counter_intercept": art["counter_intercept"],
                        "needs_review": True,
                        **r,
                    }
            return None

    cases = [tidy(c) for c in await asyncio.gather(*(one(x) for x in chosen)) if c]
    os.makedirs(os.path.join(DATA, "agent-eval"), exist_ok=True)
    with open(os.path.join(DATA, "agent-eval/realcases.yaml"), "w", encoding="utf-8") as f:
        yaml.safe_dump(cases, f, allow_unicode=True, sort_keys=False, width=200)
    write_md(cases)
    print(f"{len(cases)}/{len(chosen)} cases → data/agent-eval/realcases.yaml, realcases.md")


def tidy(c: dict) -> dict:
    """自動修 LLM 標籤的固定錯誤：重複標的用途／收款對象只留第一次；決定只標在最後一句客戶的話；匯款一定有收款人。"""
    seen_p, seen_r = None, None
    cust = [t for t in c["turns"] if t["sp"] == "C"]
    for t in cust:
        if t.get("purpose") == seen_p:
            t.pop("purpose", None)
        else:
            seen_p = t.get("purpose", seen_p)
        if t.get("relation") == seen_r:
            t.pop("relation", None)
        else:
            seen_r = t.get("relation", seen_r)
        if t is not cust[-1]:
            t.pop("decision", None)
    if c["txn_type"] == "transfer" and c["payee_kind"] == "none":
        c["payee_kind"] = "person"
    c["final_decision"] = cust[-1].get("decision") if cust else None
    return c


def disagreements() -> dict[tuple[str, str], list[str]]:
    """讀 run_eval 的結果（real-hybrid.json），標出 agent 跟標籤不一致的句子，審核時先看這些。"""
    path = os.path.join(DATA, "agent-eval/results/real-hybrid.json")
    out: dict[tuple[str, str], list[str]] = defaultdict(list)
    if os.path.exists(path):
        for kind, did, code, text in json.load(open(path, encoding="utf-8"))["errors"]:
            label = PATTERNS[code].label if code in PATTERNS else code
            msg = {"FP": f"agent 多標「{label}」", "FN": f"agent 沒標「{label}」", "DEC": f"決定：標籤→agent {code}"}.get(kind, kind)
            out[(did, text)].append(msg)
    return out


def write_md(cases: list[dict]) -> None:
    # 審核清單（給組員看、也能拿來手測）
    dis = disagreements()
    md = [
        "# 真實案例改寫的測試對話（待人工審核）",
        "",
        "每段：先看出處，確認對話忠於案例；再檢查每句客戶的話標的特徵對不對。改好就把 needs_review 改成 false。",
        "**先看有 ⚠️ 的句子**：agent 跟標籤不一致——不是 agent 錯，就是標籤錯。",
        "",
    ]
    for i, c in enumerate(cases, 1):
        md += [f"## {i}. {c['scam_type']}｜{c['title']}", "", f"出處：[{c['source']}]({c['url']})　交易：{c['txn_type']} {c['amount']:,}（收款：{c['payee_kind']}）", "", f"> {c['scenario']}", "", "| 誰 | 說什麼 | 標準答案 | ⚠️ 不一致 |", "|---|---|---|---|"]
        for t in c["turns"]:
            parts = [PATTERNS[x].label for x in t.get("codes", [])]
            if "purpose" in t:
                parts.append(f"用途：{PURPOSES[t['purpose']]}")
            if "relation" in t:
                parts.append(f"給：{t['relation']}")
            if "decision" in t:
                parts.append(f"決定：{DECISIONS[t['decision']]}")
            if t.get("denial"):
                parts.append("家人否認")
            ans = "、".join(parts)
            warn = "；".join(dis.get((c["id"], t["text"]), []))
            md.append(f"| {'行員' if t['sp'] == 'T' else '客戶'} | {t['text']} | {ans} | {'⚠️ ' + warn if warn else ''} |")
        md.append("")
    open(os.path.join(DATA, "agent-eval/realcases.md"), "w", encoding="utf-8").write("\n".join(md))


if __name__ == "__main__":
    asyncio.run(main())
