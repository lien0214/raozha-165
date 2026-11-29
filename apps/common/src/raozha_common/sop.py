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
    levels: dict[int, str] = Field(default_factory=lambda: {0: "一般關懷"})
    probes: list[Probe] = Field(default_factory=list)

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
        return next((g for g in self.goals if g.key == key), None)


@cache
def load(sop_id: str = "counter-care", version: int = 2) -> SOP:
    text = resources.files("raozha_common.sops").joinpath(f"{sop_id}.v{version}.yaml").read_text(encoding="utf-8")
    return SOP.model_validate(yaml.safe_load(text))
