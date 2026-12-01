"""SOP 圖：版本化的資料（YAML），harness 與 Agent 都讀同一份。

每個 session 在 session.started 記下 sop 版本，重播時用同一版（見 agent-design.md〈SOP 迭代迴圈〉）。
"""

from __future__ import annotations

from functools import cache
from importlib import resources

import yaml
from pydantic import BaseModel, Field, model_validator

from .catalog import PATTERNS


class Goal(BaseModel):
    key: str
    label: str
    description: str
    ask: str


class Cue(BaseModel):
    cls: str
    tag: str
    text: str


class Response(BaseModel):
    cue: Cue
    asks: list[str] = Field(default_factory=list)


class Probe(BaseModel):
    id: str
    level: int
    goal: str
    ask: str
    seeks: list[str] = Field(default_factory=list)
    purposes: list[str] = Field(default_factory=list)
    detect: str = ""


class Slot(BaseModel):
    """前半段要問清楚的一項資訊。客戶說出來（或行員問了、客戶回答了）就算知道了。"""

    id: str
    label: str
    ask: str
    description: str = ""
    fills: list[str] = Field(default_factory=list)  # 出現這些特徵就算知道了
    purposes: list[str] = Field(default_factory=list)  # 只在客戶說了這些用途時才問
    txn: list[str] = Field(default_factory=list)  # 只在這些交易類型問（transfer／withdrawal）
    detect: str = ""  # 行員怎麼說算問過（輔助；跟著畫面提示問也算）
    ask_phone: str = ""  # 電話上的問法（不同時才寫）


class Step(BaseModel):
    """後半段（有疑點時）的處置，依序由輕到重；每一步依通路用不同的工具。"""

    id: str
    label: str
    description: str = ""
    ask: dict[str, str] = Field(default_factory=dict)  # 通路 → 給行員的提示
    tools: dict[str, list[str]] = Field(default_factory=dict)  # 通路 → 這一步的工具
    optional: bool = False  # 可以跳過（例如客戶不想讓家人知道）


class Affect(BaseModel):
    """客戶的情緒狀態 → 給行員的應對提示（不影響流程）。"""

    label: str
    cue: str
    say: list[str] = Field(default_factory=list)


class Tool(BaseModel):
    title: str
    button: str
    needs_supervisor: bool = False


class SOP(BaseModel):
    id: str
    version: int
    title: str
    banned: list[str]
    style: str
    goals: list[Goal]
    responses: dict[str, Response]
    tools: dict[str, Tool]
    levels: dict[int, str] = Field(default_factory=dict)  # v2 以前（分級）；v3 不再分級
    probes: list[Probe] = Field(default_factory=list)  # v2 以前
    slots: list[Slot] = Field(default_factory=list)  # v3：前半段要問清楚的資訊
    steps: list[Step] = Field(default_factory=list)  # v3：有疑點時的處置（由輕到重）
    reassure: str = ""  # v3：客戶中途堅持要辦時，行員可以怎麼說
    affects: dict[str, Affect] = Field(default_factory=dict)  # v3：客戶情緒 → 應對提示

    @model_validator(mode="after")
    def _known_codes(self) -> SOP:
        bad = [c for c in self.responses if c not in PATTERNS and c != "BANNED"]
        if bad:
            raise ValueError(f"unknown pattern codes in SOP: {bad}")
        return self

    @property
    def ref(self) -> str:
        return f"{self.id}.v{self.version}"

    def goal(self, key: str) -> Goal | None:
        """給 LLM 改寫提問用：goal、slot、step 都可以。"""
        g = next((g for g in self.goals if g.key == key), None)
        if g:
            return g
        sl = next((x for x in self.slots if x.id == key), None)
        if sl:
            return Goal(key=sl.id, label=sl.label, description=sl.description or sl.label, ask=sl.ask)
        st = next((x for x in self.steps if x.id == key), None)
        if st:
            return Goal(
                key=st.id, label=st.label, description=st.description or st.label, ask=next(iter(st.ask.values()), "")
            )
        return None


@cache
def load(sop_id: str = "counter-care", version: int = 3) -> SOP:
    text = resources.files("raozha_common.sops").joinpath(f"{sop_id}.v{version}.yaml").read_text(encoding="utf-8")
    return SOP.model_validate(yaml.safe_load(text))
