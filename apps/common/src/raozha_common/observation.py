"""Agent（理解）與 harness（流程）之間交換的資料。

分工（見 docs/50-architecture/agent-design.md）：
- Agent 只回答「這句話說了什麼」：話術特徵（附原句）、用途、提到的稱謂、家人否認、客戶的決定、行員做了哪個動作。
- harness（apps/api 的 session 引擎）負責要對照資料的推論（例如收款人不是客戶說的家人）、決定流程與提議。
規則引擎與 LLM 輸出同一種 Observation，所以可以互換、並排比較、合併。
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .catalog import CONVERSATION_CODES, DECISIONS, PURPOSES, RELATIONS, TELLER_ACTIONS

Speaker = Literal["T", "C"]  # 行員、客戶


class Turn(BaseModel):
    turn_id: str
    sp: Speaker
    text: str


class TurnContext(BaseModel):
    """呼叫 Agent 時給的輸入：新的一句＋精簡的狀態（不是整段逐字稿）。"""

    turn: Turn
    recent: list[Turn] = Field(default_factory=list)  # 這句之前的最近幾句（不含這句）
    phase: str = "listening"  # listening | sop
    known_patterns: list[str] = Field(default_factory=list)
    purposes: list[str] = Field(default_factory=list)  # 已知用途（標籤）
    relations: list[str] = Field(default_factory=list)
    txn: str = ""  # 交易摘要，例如「臨櫃匯出 80 萬，從定存解約，收款人首次往來」
    voice: str = ""  # 這句的聲音情緒（emotion2vec+），例如「害怕（0.82）」；只當參考
    goal: str | None = None  # 目前 SOP 節點（purpose / payee / verify / decision）


class Finding(BaseModel):
    code: str
    quote: str  # 必須是這句話裡真的有的片段


class Purpose(BaseModel):
    key: str
    label: str
    quote: str = ""


class Observation(BaseModel):
    turn_id: str
    findings: list[Finding] = Field(default_factory=list)
    purpose: Purpose | None = None
    relation: str | None = None
    denial: bool = False  # 客戶轉述家人否認（不認識收款人、沒有要錢、沒換號碼）
    wants_165: bool = False  # 客戶說不會打 165／手機不會用
    decision: Literal["withdraw", "hold", "insist"] | None = None
    affect: Literal["fear", "irritated", "sad", "confused"] | None = None  # 客戶這句話透露的情緒（文字）
    teller_did: list[str] = Field(default_factory=list)
    banned: bool = False  # 行員說了禁用語
    by: Literal["rules", "llm", "merged"] = "rules"
    model: str | None = None
    latency_ms: int | None = None
    dropped: list[str] = Field(default_factory=list)  # 驗證時丟掉的項目（記錄用）

    def codes(self) -> list[str]:
        return [f.code for f in self.findings]


def allowed() -> dict[str, list[str]]:
    """LLM 輸出可以用的值（驗證用，也放進 prompt）。"""
    return {
        "codes": list(CONVERSATION_CODES),
        "purposes": list(PURPOSES),
        "relations": list(RELATIONS),
        "decisions": list(DECISIONS),
        "teller_actions": list(TELLER_ACTIONS),
    }
