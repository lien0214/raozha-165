"""Agent 評測：同一批對話，比較 rules／llm／hybrid 三種模式。

在程式內直接跑 harness（apps/api 的 Session，不需要資料庫），逐句餵對話：
- Agent 層：每一句的理解（特徵、用途、稱謂、決定、行員動作）對標準答案
- 系統層：詐騙對話有沒有提議開案、第幾句提議；正常對話有沒有誤提議
LLM 的回覆會快取（data/agent-eval/llm-cache.jsonl），prompt 沒改就不會重打。

Usage（apps/api 的環境，因為要用 Session）：
  cd apps/api && uv run python ../../eval/agent/run_eval.py --data ../../data/agent-eval/dialogues.jsonl --split dev
  （加 --gold ../../eval/agent/gold.yaml 一起評人工黃金集；--modes rules,llm,hybrid）
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import itertools
import json
import os
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass

import yaml
from raozha_agent import Agent, merge
from raozha_agent.providers import Completion, OpenAICompatible
from raozha_api.session import Session, has
from raozha_common.catalog import CONVERSATION_CODES

HERE = os.path.dirname(os.path.abspath(__file__))
SCORED = set(CONVERSATION_CODES)

# 劇本 → 模擬的客戶與交易（不用資料庫；家人與收款人的關係決定 harness 會不會判 PAYEE_MISMATCH）
TXN = {
    "fake_police_transfer": ("transfer", 2_900_000, "time_deposit", "person", None),
    "fake_police_cash": ("withdrawal", 1_600_000, "savings", None, None),
    "invest_downpayment": ("transfer", 1_500_000, "savings", "person", None),
    "invest_renovation": ("transfer", 1_200_000, "savings", "person", None),
    "invest_nephew": ("transfer", 400_000, "savings", "person", None),
    "invest_overseas": ("transfer", 1_100_000, "time_deposit", "person", None),
    "fake_relative": ("transfer", 130_000, "savings", "person", None),
    "installment_cancel": ("transfer", 100_000, "savings", "person", None),
    "romance_online": ("transfer", 300_000, "savings", "person", None),
    "real_downpayment": ("transfer", 600_000, "savings", "relative", "兒子"),
    "real_car": ("transfer", 700_000, "savings", "business", None),
    "real_renovation": ("transfer", 400_000, "savings", "business", None),
    "real_gift": ("withdrawal", 80_000, "savings", None, None),
    "real_care_home": ("transfer", 190_000, "savings", "business", None),
    "real_tuition": ("transfer", 250_000, "savings", "business", None),
}
RELATIVES = ["兒子", "女兒", "孫子", "孫女", "外孫", "姪子"]


def customer_and_txn(plan: str, override: dict | None = None):
    kind, amount, source, payee_kind, payee_rel = TXN.get(plan, ("transfer", 300_000, "savings", "person", None))
    if override:  # 真實案例改寫的對話自己帶交易資訊
        kind, amount = override.get("txn_type", kind), override.get("amount", amount)
        payee_kind = {"none": None, "relative": "person"}.get(override.get("payee_kind"), override.get("payee_kind", payee_kind))
    relatives = [
        {"id": f"R{i:03d}", "name": f"家人{i}", "relation": r, "designated": r == "兒子", "account": "9-1"}
        for i, r in enumerate(RELATIVES)
    ]
    customer = {
        "id": "C9999",
        "name": "測試客戶",
        "age": 80,
        "language": "nan",
        "relatives": relatives,
        "designated": {"name": "家人0", "relation": "兒子"},
    }
    payee = None
    if payee_kind == "person":
        payee = {
            "id": "P9001",
            "name": "王品澔",
            "account": "903-***-4417",
            "kind": "counterparty",
            "category": "personal",
            "status": "normal",
        }
    elif payee_kind == "relative":
        r = next(x for x in relatives if x["relation"] == payee_rel)
        payee = {
            "id": r["id"],
            "name": r["name"],
            "account": "9-1",
            "kind": "relative",
            "relation": payee_rel,
            "status": "normal",
        }
    elif payee_kind == "business":
        payee = {
            "id": "P9002",
            "name": "某某股份有限公司",
            "account": "905-***-1218",
            "kind": "counterparty",
            "category": "business",
            "status": "normal",
        }
    first = payee_kind == "person"
    pats = (
        (["FIRST_BENEFICIARY"] if first else [])
        + (["TD_TERMINATION"] if source == "time_deposit" else [])
        + (["LARGE_AMOUNT"] if amount > 500_000 else [])
    )
    txn = {
        "type": kind,
        "amount": amount,
        "source": source,
        "payee": payee,
        "first": first,
        "times": 0,
        "patterns": pats,
        "signals": [],
        "baseline": {"max": 50_000},
        "ledger": {
            "savings": "999-0001",
            "savings_balance": 9e9,
            "time_deposit": "999-0002",
            "td_balance": 9e9,
            "to_account": "x",
        },
    }
    return customer, txn


class CachedProvider:
    """包一層快取：同樣的 system＋user＋模型，直接拿上次的回覆。"""

    def __init__(self, inner, path: str):
        self.inner, self.path, self.name = inner, path, inner.name
        self.model = getattr(inner, "model", "?")
        self.cache: dict[str, dict] = {}
        self.hits = self.misses = 0
        if os.path.exists(path):
            for line in open(path, encoding="utf-8"):
                d = json.loads(line)
                self.cache[d["k"]] = d

    async def complete(self, system, user, *, max_tokens=600, json_schema=None):
        k = hashlib.sha1(f"{self.model}\n{system}\n{user}\n{bool(json_schema)}".encode()).hexdigest()
        if k in self.cache:
            self.hits += 1
            d = self.cache[k]
            return Completion(d["text"], d["model"], d["latency_ms"])
        self.misses += 1
        c = await self.inner.complete(system, user, max_tokens=max_tokens, json_schema=json_schema)
        d = {"k": k, "text": c.text, "model": c.model, "latency_ms": c.latency_ms}
        self.cache[k] = d
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
        return c


@dataclass
class TurnResult:
    dialogue: str
    style: str
    turn: dict
    obs: dict  # 最後採用的理解
    latency_ms: int | None
    fallback: bool


async def run_dialogue(d: dict, agent: Agent):
    customer, txn = customer_and_txn(d.get("plan", ""), d if "payee_kind" in d else None)
    clock = itertools.count(1000, 5)
    s = Session.start("SES-EV-" + d["id"], "EV", "S0001", customer, txn, [], clock=lambda: next(clock), agent=agent)
    s.command("customer", "consent", {"yes": True})
    results: list[TurnResult] = []
    proposed_at, reason = None, ""
    for i, t in enumerate(d["turns"]):
        if not t["text"]:
            continue
        role = "customer" if t["sp"] == "C" else "teller"
        s.command(role, "say", {"text": t["text"]})
        tid = s.S.turns[-1]["id"]
        ctx = s.turn_context(tid)
        quick = agent.quick(ctx)
        final, lat, fb = quick, None, False
        for c in s.deep:
            deep = await agent.deep(c)
            fb = deep is None
            if deep is None and agent.mode != "shadow":
                deep = agent.rules.analyze(c)
            if deep is not None:
                s.command("system", "observe", {"observation": deep.model_dump(mode="json"), "fallback": fb})
                lat = deep.latency_ms
                if agent.mode == "hybrid":
                    final = quick if fb else merge(quick, deep, "veto")
                else:
                    final = deep
        s.deep.clear()
        results.append(TurnResult(d["id"], d["style"], t, final.model_dump(mode="json"), lat, fb))
        if s.S.proposal["open"] and proposed_at is None:
            proposed_at = i
            reason = s.S.proposal.get("reason", "")
            s.command("teller", "accept_case")  # 行員策略：AI 提議就開案，才能繼續評後面的決定
    harness = [c for c in ("PAYEE_MISMATCH", "COVER_STORY") if has(s.S, c)]
    return results, (proposed_at, reason), harness


def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def score(mode, runs, dialogues):
    tp = fp = fn = 0
    per_code = defaultdict(lambda: [0, 0, 0])
    by_style = defaultdict(lambda: [0, 0, 0])
    fields = Counter()
    lat, fallbacks, errors = [], 0, []
    by_group = defaultdict(lambda: [0, 0])  # 類別 → [有提議, 總數]
    for d, (results, (proposed_at, reason), harness) in zip(dialogues, runs, strict=True):
        for r in results:
            t, o = r.turn, r.obs
            if r.latency_ms is not None:
                lat.append(r.latency_ms)
            fallbacks += r.fallback
            if t["sp"] == "C":
                gold = set(t["codes"]) & SCORED
                pred = {f["code"] for f in o["findings"]} & SCORED
                for c in pred & gold:
                    tp += 1
                    per_code[c][0] += 1
                    by_style[r.style][0] += 1
                for c in pred - gold:
                    fp += 1
                    per_code[c][1] += 1
                    by_style[r.style][1] += 1
                    errors.append(("FP", d["id"], c, t["text"]))
                for c in gold - pred:
                    fn += 1
                    per_code[c][2] += 1
                    by_style[r.style][2] += 1
                    errors.append(("FN", d["id"], c, t["text"]))
                if t.get("purpose"):
                    fields["purpose_n"] += 1
                    fields["purpose_ok"] += (o.get("purpose") or {}).get("key") == t["purpose"]
                if t.get("relation"):
                    fields["relation_n"] += 1
                    fields["relation_ok"] += o.get("relation") == t["relation"]
                if t.get("decision"):
                    fields["decision_n"] += 1
                    ok = o.get("decision") == t["decision"]
                    fields["decision_ok"] += ok
                    if not ok:
                        errors.append(("DEC", d["id"], f"{t['decision']}→{o.get('decision')}", t["text"]))
                elif o.get("decision"):
                    fields["decision_false"] += 1
                    errors.append(("DEC", d["id"], f"None→{o.get('decision')}", t["text"]))
                if t.get("denial"):
                    fields["denial_n"] += 1
                    fields["denial_ok"] += bool(o.get("denial"))
            elif t.get("teller_did"):
                fields["teller_n"] += 1
                fields["teller_ok"] += set(t["teller_did"]) <= set(o.get("teller_did") or [])
        g = d.get("group") or d.get("kind", "?")
        by_group[g][0] += proposed_at is not None
        by_group[g][1] += 1
        if d["should_propose"]:
            fields["scam_n"] += 1
            fields["scam_proposed"] += proposed_at is not None
            if proposed_at is not None:
                fields["proposal_turn_sum"] += proposed_at + 1
        elif d.get("ambiguous"):  # 正常但真的有警訊的情境：提議不算錯，單獨統計
            fields["ambiguous_n"] += 1
            fields["ambiguous_proposed"] += proposed_at is not None
        else:
            fields["legit_n"] += 1
            fields["legit_false_proposal"] += proposed_at is not None
            if proposed_at is not None:
                errors.append(("FALSE_PROPOSAL", d["id"], reason, ""))
        for c in d.get("harness_expect", []):
            fields["harness_n"] += 1
            fields["harness_ok"] += c in harness
    p, r, f1 = prf(tp, fp, fn)
    out = {
        "mode": mode,
        "finding_p": p,
        "finding_r": r,
        "finding_f1": f1,
        "purpose_acc": fields["purpose_ok"] / max(1, fields["purpose_n"]),
        "relation_acc": fields["relation_ok"] / max(1, fields["relation_n"]),
        "decision_acc": fields["decision_ok"] / max(1, fields["decision_n"]),
        "decision_false": fields["decision_false"],
        "denial_recall": fields["denial_ok"] / max(1, fields["denial_n"]),
        "teller_acc": fields["teller_ok"] / max(1, fields["teller_n"]),
        "scam_proposal_recall": fields["scam_proposed"] / max(1, fields["scam_n"]),
        "proposal_turn_mean": fields["proposal_turn_sum"] / max(1, fields["scam_proposed"]),
        "legit_false_proposal_rate": fields["legit_false_proposal"] / max(1, fields["legit_n"]),
        "ambiguous_proposed": f"{fields['ambiguous_proposed']}/{fields['ambiguous_n']}",
        "harness_recall": fields["harness_ok"] / max(1, fields["harness_n"]),
        "llm_latency_p50": statistics.median(lat) if lat else None,
        "llm_latency_p95": sorted(lat)[int(len(lat) * 0.95) - 1] if len(lat) > 1 else None,
        "fallbacks": fallbacks,
        "by_style_f1": {k: round(prf(*v)[2], 3) for k, v in sorted(by_style.items())},
        "proposal_by_group": {k: f"{v[0]}/{v[1]}" for k, v in sorted(by_group.items())},
        "per_code": {
            k: {"p": round(prf(*v)[0], 2), "r": round(prf(*v)[1], 2), "n": v[0] + v[2]}
            for k, v in sorted(per_code.items())
        },
    }
    return out, errors


def load_gold(path: str) -> list[dict]:
    """人工黃金集（YAML）：每段對話 turns: [{sp, text, codes?, purpose?, relation?, decision?, denial?, teller_did?}]。"""
    data = yaml.safe_load(open(path, encoding="utf-8"))
    out = []
    for d in data:
        turns = []
        for i, t in enumerate(d["turns"]):
            turns.append(
                {
                    "turn_id": f"u{i + 1}",
                    "codes": [],
                    "purpose": None,
                    "relation": None,
                    "decision": None,
                    "denial": False,
                    "teller_did": [],
                    **t,
                }
            )
        out.append(
            {
                **d,
                "style": d.get("style", "gold"),
                "split": "gold",
                "turns": turns,
                "harness_expect": d.get("harness_expect", []),
            }
        )
    return out


def fmt(v):
    return (
        f"{v:.1%}"
        if isinstance(v, float) and v <= 1
        else ("—" if v is None else str(round(v, 2)) if isinstance(v, float) else str(v))
    )


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data")
    ap.add_argument("--gold", action="append", default=[], help="人工黃金集或 realcases.yaml（可給多個）")
    ap.add_argument("--split", default="dev")
    ap.add_argument("--modes", default="rules,llm,hybrid")
    ap.add_argument("--base-url", default="http://localhost:8200/v1")
    ap.add_argument("--model", default="qwen3-8b")
    ap.add_argument("--cache", default=os.path.join(HERE, "../../data/agent-eval/llm-cache.jsonl"))
    ap.add_argument("--out", default=os.path.join(HERE, "../../data/agent-eval/results"))
    ap.add_argument("--errors", type=int, default=25, help="印出幾筆錯誤（test split 不印）")
    a = ap.parse_args()

    dialogues = []
    if a.data:
        dialogues += [d for d in map(json.loads, open(a.data, encoding="utf-8")) if a.split in ("all", d["split"])]
    for g in a.gold:
        dialogues += load_gold(g)
    provider = CachedProvider(
        OpenAICompatible(
            a.base_url, a.model, extra_body={"chat_template_kwargs": {"enable_thinking": False}}, timeout_s=60
        ),
        a.cache,
    )
    os.makedirs(a.out, exist_ok=True)
    table = []
    for mode in a.modes.split(","):
        agent = Agent(mode, provider if mode != "rules" else None, timeout_s=60)
        sem = asyncio.Semaphore(6)

        async def one(d, agent=agent, sem=sem):
            async with sem:
                return await run_dialogue(d, agent)

        runs = await asyncio.gather(*(one(d) for d in dialogues))
        res, errors = score(mode, runs, dialogues)
        table.append(res)
        with open(os.path.join(a.out, f"{a.split}-{mode}.json"), "w", encoding="utf-8") as f:
            json.dump({"summary": res, "errors": errors}, f, ensure_ascii=False, indent=1)
        if a.split != "test" and a.errors:
            print(f"\n## {mode}：錯誤（前 {a.errors} 筆）")
            for e in errors[: a.errors]:
                print("  ", *e)
    keys = [
        "finding_p",
        "finding_r",
        "finding_f1",
        "purpose_acc",
        "relation_acc",
        "decision_acc",
        "decision_false",
        "denial_recall",
        "teller_acc",
        "scam_proposal_recall",
        "proposal_turn_mean",
        "legit_false_proposal_rate",
        "ambiguous_proposed",
        "harness_recall",
        "llm_latency_p50",
        "llm_latency_p95",
        "fallbacks",
    ]
    print(f"\n# {a.split}（{len(dialogues)} 段對話；LLM 快取 命中 {provider.hits}／新呼叫 {provider.misses}）\n")
    print("| 指標 | " + " | ".join(r["mode"] for r in table) + " |")
    print("|---|" + "---|" * len(table))
    for k in keys:
        print(f"| {k} | " + " | ".join(fmt(r[k]) for r in table) + " |")
    print("| by_style_f1 | " + " | ".join(json.dumps(r["by_style_f1"]) for r in table) + " |")
    print("\n開案提議（有提議／總數；「正常」那列越低越好）")
    groups = sorted({g for r in table for g in r["proposal_by_group"]})
    print("| 類別 | " + " | ".join(r["mode"] for r in table) + " |\n|---|" + "---|" * len(table))
    for g in groups:
        print(f"| {g} | " + " | ".join(r["proposal_by_group"].get(g, "—") for r in table) + " |")


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    asyncio.run(main())
