"""饒炸165 Agent：理解對話，不決定流程（流程由 harness 決定，見 docs/50-architecture/agent-design.md）。"""

from .agent import Agent, AgentSettings, merge

__all__ = ["Agent", "AgentSettings", "merge"]
