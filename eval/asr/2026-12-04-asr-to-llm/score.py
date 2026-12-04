"""Breeze 轉文字 → Haiku 5.5 判斷話術：跟「原文直接給 Haiku」比。"""
import asyncio, json, re, sys
from pathlib import Path
from raozha_agent.agent import load_sop
from raozha_agent.llm import LLMAnalyzer
from raozha_agent.providers import Bedrock, RateLimited
from raozha_common.observation import Turn, TurnContext
P = Path(sys.argv[1])
items = json.load(open(P / "items.json")); asr = json.load(open(P / "asrllm-asr.json"))
an = LLMAnalyzer(RateLimited(Bedrock("us.anthropic.claude-haiku-5-5"), 1.2, 600), load_sop(version=3))
norm = lambda s: re.sub(r"[\s，。？！、,.?!「」：；…]", "", s)
def cer(h, r):
    h, r = norm(h), norm(r); d = list(range(len(h) + 1))
    for i, rc in enumerate(r, 1):
        prev, d[0] = d[0], i
        for j, hc in enumerate(h, 1): prev, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prev + (rc != hc))
    return d[len(h)] / max(len(r), 1)
async def codes(teller, text):
    ctx = TurnContext(turn=Turn(turn_id="u2", sp="C", text=text), recent=[Turn(turn_id="u1", sp="T", text=teller)] if teller else [], phase="sop", txn="臨櫃匯出 NT$ 800,000，收款人首次往來")
    for _ in range(2):
        try: return set((await an.analyze(ctx)).codes())
        except Exception as e: err = e
    print("fail", err); return None
async def main():
    rows = []
    for it in items:
        key = it["id"].replace("#", "_"); g = set(it["codes"])
        r = {"id": it["id"], "kind": it["kind"], "gold": sorted(g), "text": it["text"], "pred": {}, "asr": {}, "cer": {}}
        r["pred"]["text"] = await codes(it["teller"], it["text"])
        for v in ("a", "b"):
            h = asr.get(f"{v}|{key}")
            if h is None: continue
            r["asr"][v] = h; r["cer"][v] = cer(h, it["text"]); r["pred"][v] = await codes(it["teller"], h)
        rows.append(r); print(len(rows), end=" ", flush=True)
    json.dump([{**r, "pred": {k: sorted(v) if v is not None else None for k, v in r["pred"].items()}} for r in rows], open(P / "result.json", "w"), ensure_ascii=False, indent=0)
    print()
    for cond, label in (("text", "原文 → Haiku"), ("a", "Breeze（標準聲音）→ Haiku"), ("b", "Breeze（長輩聲音）→ Haiku")):
        S = [r for r in rows if r["kind"] == "scam" and r["pred"].get(cond) is not None]
        L = [r for r in rows if r["kind"] == "legit" and r["pred"].get(cond) is not None]
        tp = sum(len(set(r["gold"]) & r["pred"][cond]) for r in S); ng = sum(len(r["gold"]) for r in S); npred = sum(len(r["pred"][cond]) for r in S)
        any_hit = sum(bool(set(r["gold"]) & r["pred"][cond]) for r in S)
        fp = sum(bool(r["pred"][cond]) for r in L)
        c = [r["cer"][cond] for r in rows if cond in r["cer"]]
        print(f"{label:28} 句子抓到≥1個正確特徵 {any_hit}/{len(S)}={any_hit/len(S):.1%}  特徵召回 {tp}/{ng}={tp/ng:.1%}  精確 {tp}/{npred}={tp/max(npred,1):.1%}  正常句誤標 {fp}/{len(L)}={fp/len(L):.1%}" + (f"  CER {sum(c)/len(c):.1%}" if c else ""))
asyncio.run(main())
