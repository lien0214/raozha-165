"""Agent 門面：harness 只跟這裡打交道。

模式（RAOZHA_AGENT_MODE）：
  rules   只用規則（預設；沒有 LLM 也能跑，測試也用這個）
  hybrid  規則先給即時結果，LLM 晚一點補上規則沒抓到的（聯集）
  llm     只用 LLM（規則只負責禁用語與行員動作這類必須寫死的防線）；LLM 失敗就退回規則
  shadow  規則照常運作；LLM 也跑，但結果只記錄（agent.shadow event），用來並排比較
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from raozha_common.config import link
from raozha_common.observation import Finding, Observation, TurnContext
from raozha_common.sop import SOP
from raozha_common.sop import load as load_sop

from .conv_rag import ConvIndex
from .llm import LLMAnalyzer
from .phrasing import Phraser
from .providers import Anthropic, Bedrock, LLMError, OpenAICompatible, Provider, RateLimited
from .rag import load_index
from .retrieval import CaseIndex
from .rules import RuleAnalyzer

log = logging.getLogger("raozha.agent")
Mode = Literal["rules", "hybrid", "llm", "shadow"]


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RAOZHA_AGENT_", env_file=".env", extra="ignore")

    mode: Mode = "rules"
    provider: Literal["none", "openai", "anthropic", "bedrock"] = "none"
    base_url: str = link("llm", "http://localhost:8200/v1")  # openai 相容（開發：ryan5080 vLLM 經 SSH tunnel）
    model: str = "qwen3-8b"
    api_key: SecretStr = SecretStr("")
    region: str = "us-west-2"  # 黑客松環境只開 us-east-1／us-west-2
    min_interval_s: float = 1.1  # 送出請求的最小間隔（全系統共用）；Bedrock 規範每秒少於 1 個
    max_wait_s: float = 8.0  # 排隊超過就放棄、退回規則
    timeout_s: float = 6.0  # hybrid 的開案提議要等 LLM；實測 p95 約 1.5 秒，卡住最多等 6 秒就退回規則
    extra_body: str = '{"chat_template_kwargs": {"enable_thinking": false}}'  # Qwen3 關閉思考；其他模型設成 {}
    sop_version: int = 3  # 要跟 api（rules.SOP）同一版，改寫提問才找得到目前的 slot／step
    news_path: str = ""  # 相似案例檢索的新聞語料（data/news/articles.jsonl）；RAG 資料庫沒資料時才用
    rag_db_url: str = link(
        "rag_database", ""
    )  # RAG 資料庫（Postgres＋pgvector 的 case_docs／case_chunks）；空字串＝不用
    embed_url: str = link("embed", "")  # 向量服務（apps/embed）；連不上就只用 BM25
    rag_kinds: str = "official,news,fictional"  # 要檢索的種類；錄影片、上雲端時用 fictional


def make_provider(s: AgentSettings) -> Provider | None:
    """理解與改寫共用這一個 provider，所以也共用同一個限速器（RateLimited）。"""
    p: Provider | None = None
    if s.provider == "openai":
        p = OpenAICompatible(
            s.base_url, s.model, s.api_key.get_secret_value(), s.timeout_s, json.loads(s.extra_body or "{}")
        )
    elif s.provider == "anthropic":
        p = Anthropic(s.api_key.get_secret_value(), s.model, s.timeout_s)
    elif s.provider == "bedrock":
        p = Bedrock(s.model, s.region)
    return RateLimited(p, s.min_interval_s, s.max_wait_s) if p else None


def merge(quick: Observation, deep: Observation, strategy: Literal["veto", "union"] = "veto") -> Observation:
    """合併規則（quick）與 LLM（deep）。

    veto（預設）：話術特徵以 LLM 為準——規則抓到、LLM 不認同的（例如否定句）不算；
                  用途、稱謂、家人否認取聯集（規則先、LLM 補）；決定以 LLM 為準。
    union：特徵也取聯集（召回高、誤報也高；評測比較用）。
    """
    by_code: dict[str, Finding] = {} if strategy == "veto" else {f.code: f for f in quick.findings}
    for f in deep.findings:
        by_code[f.code] = f
    return Observation(
        turn_id=quick.turn_id,
        findings=list(by_code.values()),
        purpose=quick.purpose or deep.purpose,
        relation=(deep.relation if strategy == "veto" else quick.relation or deep.relation),
        denial=quick.denial or deep.denial,
        wants_165=quick.wants_165 or deep.wants_165,
        decision=deep.decision or quick.decision,
        affect=deep.affect or quick.affect,
        teller_did=sorted(set(quick.teller_did) | set(deep.teller_did)),
        banned=quick.banned,
        by="merged",
        model=deep.model,
        latency_ms=deep.latency_ms,
        dropped=deep.dropped,
    )


class Agent:
    def __init__(
        self, mode: Mode = "rules", provider: Provider | None = None, sop: SOP | None = None, timeout_s: float = 15.0
    ):
        self.sop = sop or load_sop()
        self.rules = RuleAnalyzer()
        self.llm = LLMAnalyzer(provider, self.sop) if provider else None
        self.phraser = Phraser(provider, self.sop) if provider else None
        self.mode: Mode = mode if (self.llm or mode == "rules") else "rules"
        if mode != self.mode:
            log.warning("agent mode %s needs an LLM provider; using rules", mode)
        self.timeout_s = timeout_s
        self.cases: CaseIndex | None = None  # 相似案例檢索（有語料才有）
        self.convs: ConvIndex | None = None  # 對話 RAG：每句話找過去示範對話裡最像的一刻

    @classmethod
    def from_settings(cls, s: AgentSettings | None = None) -> Agent:
        s = s or AgentSettings()
        a = cls(s.mode, make_provider(s), load_sop(version=s.sop_version), s.timeout_s)
        a.cases = load_index(s.rag_db_url, s.embed_url, s.news_path, [k for k in s.rag_kinds.split(",") if k])
        a.convs = ConvIndex.from_db(s.rag_db_url, s.embed_url) if s.rag_db_url else None
        log.info("conv index: %s turns", len(a.convs.turns) if a.convs else 0)
        log.info(
            "case index: %s",
            f"{len(a.cases.docs)} docs ({a.cases.docs[0].source if a.cases else ''})" if a.cases else "none",
        )
        return a

    # 規則：同步、即時；rules／hybrid／shadow 都先用它
    def quick(self, ctx: TurnContext) -> Observation:
        obs = self.rules.analyze(ctx)
        if self.mode == "llm" and ctx.turn.sp == "C":
            # llm 模式：客戶說的話交給 LLM；規則只留禁用語、行員動作這類寫死的防線
            return Observation(turn_id=obs.turn_id, by="rules")
        return obs

    @property
    def wants_deep(self) -> bool:
        return self.mode in ("hybrid", "llm", "shadow") and self.llm is not None

    async def deep(self, ctx: TurnContext) -> Observation | None:
        """LLM 理解；逾時或失敗回 None。"""
        if not self.llm:
            return None
        try:
            return await asyncio.wait_for(self.llm.analyze(ctx), self.timeout_s)
        except (LLMError, TimeoutError) as e:
            log.warning("LLM analyze failed for %s: %s", ctx.turn.turn_id, e)
            return None
        except Exception:  # noqa: BLE001 — LLM 的輸出不可信：任何意外都退回規則，不能讓 harness 卡在「等 LLM」
            log.exception("LLM analyze crashed for %s", ctx.turn.turn_id)
            return None

    async def phrase(self, ctx: TurnContext, goal: str, standard: list[str]) -> str | None:
        """改寫下一句提問；失敗或不合格回 None（行員仍看得到標準問法）。"""
        if not self.phraser or self.mode == "shadow":
            return None
        try:
            return await asyncio.wait_for(self.phraser.suggest(ctx, goal, standard), self.timeout_s)
        except (LLMError, TimeoutError) as e:
            log.warning("phrase failed for %s: %s", ctx.turn.turn_id, e)
            return None
        except Exception:  # noqa: BLE001
            log.exception("phrase crashed for %s", ctx.turn.turn_id)
            return None
