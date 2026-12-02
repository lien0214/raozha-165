"""台華互譯評測：同一份題目，比較不同模型「會不會做」台語。

三個方向：
  zh2han  華語 → 台語漢字（教育部用字）      ← agent 要講台語時，先產生台語句子
  zh2lo   華語 → 台羅拼音                    ← 台語語音合成（例如 GPT-SoVITS 台語版）吃拼音
  han2zh  台語漢字 → 華語                    ← 看懂台語（語音辨識有時輸出台語用字）

後端：
  --backend openai  --base-url http://localhost:8000/v1 --model <vLLM served name>   （nano4 上的開源模型）
  --backend bedrock --model <bedrock model id>                                        （全帳號每秒 ≤ 1 次）

用法：python run_mt.py --data data/taigi-mt.jsonl --backend openai --model qwen3-32b --out results/taigi
指標：chrF（字元；sacrebleu），台羅另算「去聲調」的 chrF；SOP 句沒有標準答案，只存輸出，給人聽／給評審模型打分。
"""

import argparse
import json
import os
import re
import time
import unicodedata

SYS = {
    "zh2han": "你是臺灣台語（閩南語）翻譯。把使用者的華語句子翻成自然口語的臺灣台語，用教育部臺灣台語常用詞辭典的推薦用字（台語漢字）。只輸出翻譯，不要解釋、不要拼音。",
    "zh2lo": "你是臺灣台語（閩南語）翻譯。把使用者的華語句子翻成自然口語的臺灣台語，用教育部「臺灣閩南語羅馬字拼音方案」（台羅，含聲調符號）書寫。只輸出台羅，不要漢字、不要解釋。",
    "han2zh": "你是翻譯。把使用者的臺灣台語句子（台語漢字）翻成通順的臺灣華語。只輸出翻譯，不要解釋。",
}
SRC = {"zh2han": "zh", "zh2lo": "zh", "han2zh": "tg_han"}
REF = {"zh2han": "tg_han", "zh2lo": "tg_lo", "han2zh": "zh"}


def strip_tone(s: str) -> str:
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z ]+", " ", s.replace("-", " ")).split().__str__()


def clean(t: str) -> str:
    t = re.sub(r"<think>.*?</think>", "", t, flags=re.S).strip()
    return t.splitlines()[0].strip() if t else ""


class OpenAIBackend:
    def __init__(self, base_url, model, extra):
        from openai import OpenAI  # noqa: PLC0415

        self.c, self.model, self.extra = OpenAI(base_url=base_url, api_key="x"), model, extra

    def __call__(self, system, user):
        r = self.c.chat.completions.create(
            model=self.model,
            messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
            temperature=0,
            max_tokens=400,
            extra_body=self.extra,
        )
        return r.choices[0].message.content or ""


class BedrockBackend:
    MIN_INTERVAL = 1.1  # 主辦規定 Bedrock 每秒 ≤ 1 次

    def __init__(self, model, region):
        import boto3  # noqa: PLC0415

        self.c, self.model, self.last = boto3.client("bedrock-runtime", region_name=region), model, 0.0
        self.no_temp = False

    def __call__(self, system, user):
        wait = self.MIN_INTERVAL - (time.monotonic() - self.last)
        if wait > 0:
            time.sleep(wait)
        self.last = time.monotonic()
        cfg = {"maxTokens": 2000, **({} if self.no_temp else {"temperature": 0})}
        try:
            d = self.c.converse(
                modelId=self.model,
                system=[{"text": system}],
                messages=[{"role": "user", "content": [{"text": user}]}],
                inferenceConfig=cfg,
            )
        except Exception as e:
            if "temperature" not in str(e) or self.no_temp:
                raise
            self.no_temp = True  # 新一代 Claude 不接受 temperature：拿掉再試一次
            return self(system, user)
        return "".join(b.get("text", "") for b in d["output"]["message"]["content"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data/taigi-mt.jsonl")
    ap.add_argument("--backend", choices=["openai", "bedrock"], default="openai")
    ap.add_argument("--base-url", default="http://localhost:8000/v1")
    ap.add_argument("--model", required=True)
    ap.add_argument("--region", default="us-west-2")
    ap.add_argument("--extra-body", default="{}", help='例如 Qwen3 關思考：{"chat_template_kwargs":{"enable_thinking":false}}')
    ap.add_argument("--dirs", default="zh2han,zh2lo,han2zh")
    ap.add_argument("--limit", type=int, default=0, help="每個方向最多幾題（0＝全部）")
    ap.add_argument("--out", default="results/taigi")
    a = ap.parse_args()
    from sacrebleu.metrics import CHRF  # noqa: PLC0415

    chrf = CHRF()
    rows = [json.loads(x) for x in open(a.data, encoding="utf-8")]
    be = (
        OpenAIBackend(a.base_url, a.model, json.loads(a.extra_body))
        if a.backend == "openai"
        else BedrockBackend(a.model, a.region)
    )
    os.makedirs(a.out, exist_ok=True)
    tag = re.sub(r"[^\w.-]+", "_", a.model)
    summary = {"model": a.model, "backend": a.backend}
    with open(f"{a.out}/{tag}.jsonl", "w", encoding="utf-8") as f:
        for d in a.dirs.split(","):
            items = [r for r in rows if r.get(SRC[d]) and (r["set"] == "sop" and d != "han2zh" or r.get(REF[d]))]
            if a.limit:
                dict_items = [r for r in items if r["set"] == "dict"][: a.limit]
                items = dict_items + [r for r in items if r["set"] == "sop"]
            hyps, refs, lat, errs = [], [], [], 0
            for r in items:
                t0 = time.perf_counter()
                try:
                    out = clean(be(SYS[d], r[SRC[d]]))
                except Exception as e:  # noqa: BLE001
                    out, errs = "", errs + 1
                    print("ERR", d, r["id"], str(e)[:120])
                lat.append(time.perf_counter() - t0)
                f.write(json.dumps({"id": r["id"], "dir": d, "src": r[SRC[d]], "ref": r.get(REF[d]), "hyp": out}, ensure_ascii=False) + "\n")
                if r.get(REF[d]):
                    hyps.append(out)
                    refs.append(r[REF[d]])
            s = {"n": len(hyps), "errors": errs, "chrF": round(chrf.corpus_score(hyps, [refs]).score, 1) if hyps else None}
            if d == "zh2lo" and hyps:
                s["chrF_no_tone"] = round(chrf.corpus_score([strip_tone(h) for h in hyps], [[strip_tone(x) for x in refs]]).score, 1)
            lat.sort()
            s["latency_p50_s"] = round(lat[len(lat) // 2], 2) if lat else None
            summary[d] = s
            print(a.model, d, s, flush=True)
    json.dump(summary, open(f"{a.out}/{tag}.summary.json", "w"), ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
