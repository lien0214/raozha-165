"""一次臨櫃服務（session）：事件、狀態、指令、畫面。

設計：
- 每個狀態改變都是一個 event（寫進 events 表）。apply() 是純 reducer，重播 events 就能還原狀態。
- 指令（行員／客戶／主管）經 Session.command() 驗證後產生 events；規則引擎（rules.py）只決定要產生哪些 events。
- teller_view()／customer_view() 從狀態算出兩個畫面需要的資料。
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from raozha_agent import Agent, merge
from raozha_common.catalog import PURPOSES
from raozha_common.observation import Observation, Turn, TurnContext

from . import rules as R

GOALS = [("purpose", "用途"), ("payee", "收款人"), ("verify", "官方查證"), ("decision", "客戶決定")]
GST = {"todo": "未確認", "doubt": "有疑點", "ok": "已確認"}
SPK = {"T": "行員", "C": "客戶", "S": "主管", "X": "165 專員"}
FAMILY = {"外孫", "外孫女", "孫子", "孫女", "兒子", "女兒", "姪子", "姪女", "外甥"}

ASK_TOOL = {
    "show_customer_case": ("讓客戶看一則相似案例", "預覽並核准"),
    "show_customer_comparison": ("讓客戶看「您遇到的」對照「真正的檢察官」", "預覽並核准"),
    "dial_165_speaker": ("用櫃台電話撥 165，開擴音陪客戶一起聽", "我撥了，開始記錄"),
    "notify_trusted_contact": ("通知客戶登記的指定聯絡人", "核准，送主管"),
}


class CommandError(Exception):
    """指令在目前狀態不允許（前端應該不會送出，送了就拒絕）。"""


@dataclass
class State:
    id: str = ""
    counter: str = ""
    teller_id: str = ""
    customer: dict = field(default_factory=dict)
    txn: dict = field(default_factory=dict)
    phase: str = "none"  # none | consent | declined | listening | sop | closed
    channel: str = "counter"  # counter（臨櫃）| phone（電話）
    started_at: float = 0.0
    t: float = 0.0
    recording: bool = True
    turns: list[dict] = field(default_factory=list)
    patterns: dict[str, list] = field(default_factory=dict)  # code → [turn_id | None]
    pattern_order: list[str] = field(default_factory=list)
    purposes: list[dict] = field(default_factory=list)
    relations: list[str] = field(default_factory=list)
    did: dict[str, str] = field(default_factory=dict)  # did key → turn_id
    last_did: str | None = None
    banned: int = 0
    denial: bool = False
    want165: bool = False
    tools: list[dict] = field(default_factory=list)
    proposal: dict = field(default_factory=lambda: {"open": False, "n": 0, "at_decline": 0})
    declines: list[str] = field(default_factory=list)
    case_id: str | None = None
    goals: dict[str, dict] = field(default_factory=dict)
    push: dict | None = None
    call: str | None = None  # None | calling | done
    call_result: str | None = None
    decision_signal: str | None = None
    decision: str | None = None
    review: str | None = None  # None | pending | done
    review_result: str | None = None
    notes: list[str] = field(default_factory=list)
    outcome: str | None = None
    close_reason: str = ""
    done_follows: list[str] = field(default_factory=list)
    txn_status: str = "pending"  # pending | posted | cancelled | held（真的寫進帳上）
    evidence: dict[str, list[str]] = field(default_factory=dict)  # turn_id → LLM 找到的證據原句（逐字稿標色）
    analyzed: set[str] = field(default_factory=set)  # LLM 已經理解過的句子
    suggestion: dict | None = None  # LLM 改寫的下一句提問 {goal, text, turn_id}
    level: int = 0  # 提問強度：0 一般關懷、1 深入確認、2 介入查證、3 主管覆核（只升不降）
    level_reasons: list[str] = field(default_factory=list)
    asked: dict[str, str] = field(default_factory=dict)  # 已經問過的題目 probe_id → turn_id
    events: list[dict] = field(default_factory=list)


# ================================================================ reducer


def apply(S: State, e: dict) -> None:
    """純 reducer：只依 event 改狀態，不做判斷、不產生新 event。"""
    p = e["payload"]
    S.t = e["t"]
    S.events.append(e)
    k = e["type"]
    if k == "session.started":
        S.id, S.counter, S.teller_id = p["session_id"], p["counter"], p["teller_id"]
        S.customer, S.txn = p["customer"], p["txn"]
        S.channel = p.get("channel", "counter")
        S.phase, S.started_at = "consent", e["t"]
        for code in p["txn"].get("patterns", []):
            S.patterns.setdefault(code, []).append(None)
            S.pattern_order.append(code)
    elif k == "consent.granted":
        S.phase = "listening"
    elif k == "consent.declined":
        S.phase = "declined"
    elif k == "consent.reasked":
        S.phase = "consent"
    elif k == "recording.paused":
        S.recording = False
    elif k == "recording.resumed":
        S.recording = True
    elif k == "transcript.finalized":
        S.turns.append(
            {
                "id": p["turn_id"],
                "sp": p["sp"],
                "text": p["text"],
                "t": e["t"],
                "did": None,
                "ban": False,
                "source": p.get("source", "typed"),
            }
        )
    elif k == "guidance.done":
        S.did[p["did"]] = p["turn_id"]
        S.last_did = p["did"]
        _turn(S, p["turn_id"])["did"] = p["did"]
    elif k == "guidance.banned_word":
        S.banned += 1
        _turn(S, p["turn_id"])["ban"] = True
    elif k == "agent.observed":
        S.analyzed.add(p["turn_id"])
    elif k == "pattern.detected":
        if p.get("by") in ("llm", "merged") and p.get("quote") and p.get("turn_id"):
            S.evidence.setdefault(p["turn_id"], []).append(p["quote"])
        if p["code"] not in S.patterns:
            S.pattern_order.append(p["code"])
        S.patterns.setdefault(p["code"], []).append(p.get("turn_id"))
    elif k == "care.level":
        S.level, S.level_reasons = p["level"], p["reasons"]
    elif k == "probe.asked":
        S.asked[p["probe"]] = p["turn_id"]
    elif k == "guidance.suggested":
        S.suggestion = {"goal": p["goal"], "text": p["text"], "turn_id": p["turn_id"]}
    elif k == "pattern.confirmed":
        S.evidence.setdefault(p["turn_id"], []).append(p["quote"])
    elif k == "pattern.retracted":  # LLM 判斷規則的結果不成立（例如否定句）
        turns = [x for x in S.patterns.get(p["code"], []) if x != p.get("turn_id")]
        if turns:
            S.patterns[p["code"]] = turns
        else:
            S.patterns.pop(p["code"], None)
            S.pattern_order = [c for c in S.pattern_order if c != p["code"]]
    elif k == "purpose.stated":
        S.purposes.append({"key": p["key"], "label": p["label"], "turn_id": p["turn_id"]})
    elif k == "relation.claimed":
        S.relations.append(p["relation"])
    elif k == "family.denied":
        S.denial = True
    elif k == "customer.wants_165":
        S.want165 = True
    elif k == "decision.detected":
        S.decision_signal = p["choice"]
    elif k == "goal.updated":
        g = S.goals[p["goal"]]
        reopened = g["st"] == "ok" and p["st"] != "ok"
        g["hist"].append({"t": e["t"], "st": p["st"], "ev": p["ev"], "by": p["by"]})
        g["st"], g["ev"], g["by"] = p["st"], p["ev"], p["by"]
        if p["by"] == "AI":
            g["ai"] = [p["st"], p["ev"]]
        g["reopen"] = reopened or (g.get("reopen", False) and p["st"] != "ok")
    elif k == "tool.executed":
        S.tools.append({**p, "t": e["t"], "status": "ok"})
    elif k == "tool.proposed":
        S.tools.append({**p, "t": e["t"], "status": "pending", "auto": False})
    elif k in ("tool.approved", "tool.rejected", "tool.waiting_supervisor"):
        tc = _tool(S, p["tool_id"])
        tc["status"] = {"tool.approved": "ok", "tool.rejected": "rej", "tool.waiting_supervisor": "waitsup"}[k]
        if p.get("res"):
            tc["res"] = p["res"]
    elif k == "case_proposal.created":
        S.proposal = {
            **S.proposal,
            "open": True,
            "n": S.proposal["n"] + 1,
            "quotes": p["quotes"],
            "reason": p["reason"],
        }
    elif k == "case_proposal.declined":
        S.proposal = {**S.proposal, "open": False, "at_decline": p["risk_count"]}
        S.declines.append(p["reason"])
    elif k == "case.created":
        S.case_id, S.phase = p["case_id"], "sop"
        S.proposal = {**S.proposal, "open": False}
        S.goals = {
            g: {"st": "todo", "ev": "", "hist": [], "by": "", "ai": ["todo", ""], "reopen": False} for g, _ in GOALS
        }
    elif k == "customer.prompt.created":
        S.push = {"kind": p["kind"], "case_id": p.get("case_id"), "label": p["label"], "state": "sent"}
    elif k == "customer.acknowledged":
        if S.push:
            S.push["state"] = "read"
    elif k == "call.started":
        S.call = "calling"
    elif k == "call.result":
        S.call, S.call_result = "done", p["result"]
    elif k == "transaction.decided":
        S.decision = p["decision"]
    elif k == "review.requested":
        S.review = "pending"
    elif k == "review.decided":
        S.review, S.review_result = "done", p["result"]
    elif k in ("transaction.posted", "transaction.cancelled", "transaction.held"):
        S.txn_status = k.split(".")[1]
    elif k == "teller.note":
        S.notes.append(p["text"])
    elif k == "session.closed":
        S.phase, S.outcome, S.close_reason = "closed", p["outcome"], p["reason"]
        S.done_follows = p.get("follows", [])


def _turn(S: State, turn_id: str) -> dict:
    return next(t for t in S.turns if t["id"] == turn_id)


def _turn_index(S: State, turn_id: str) -> int:
    return next((i for i, t in enumerate(S.turns) if t["id"] == turn_id), -1)


def _tool(S: State, tool_id: str) -> dict:
    return next(t for t in S.tools if t["id"] == tool_id)


def replay(events: list[dict]) -> State:
    S = State()
    for e in events:
        apply(S, e)
    return S


# ================================================================ 推導（不改狀態）


def has(S: State, code: str) -> bool:
    return code in S.patterns


RISK_FLAG_HOURS = 72  # 對齊結案後 3 天電話關懷


def conv_patterns(S: State) -> list[str]:
    return [c for c in S.pattern_order if R.PATTERNS[c][1] in R.TRIGGER_SRC]


def risk_count(S: State, codes: list[str] | None = None) -> int:
    codes = conv_patterns(S) if codes is None else codes
    return len([c for c in codes if c in R.PROPOSE_ON or c in ("URGENCY", "COVER_STORY", "FAMILY_EMERGENCY")])


# 同時有多個提議時，急的先給行員看
TOOL_PRIORITY = {
    "notify_trusted_contact": 0,
    "dial_165_speaker": 1,
    "show_customer_comparison": 2,
    "show_customer_case": 3,
}


def pending_tools(S: State) -> list[dict]:
    return sorted((t for t in S.tools if t["status"] == "pending"), key=lambda t: TOOL_PRIORITY.get(t["name"], 9))


def matches(S: State) -> list[dict]:
    cur = set(S.patterns)
    shown = {t.get("case_id") for t in S.tools if t["name"] == "show_customer_case" and t["status"] == "ok"}
    if R.CASE_INDEX is not None:  # 真實案例檢索
        if len(conv_patterns(S)) < 2:
            return []
        query = "。".join(t["text"] for t in S.turns if t["sp"] == "C")[-400:]
        hits = R.CASE_INDEX.search(query, list(S.pattern_order), k=3)
        return [{**h, "hit_labels": [R.PATTERNS[x][0] for x in h["hit"]], "shown": h["id"] in shown} for h in hits]
    out = []
    for c in R.CASES:
        hit = [x for x in c.p if x in cur]
        if len(hit) >= 2 and any(R.PATTERNS[x][1] in R.TRIGGER_SRC for x in hit):
            out.append(
                {
                    "id": c.id,
                    "type": c.type,
                    "date": c.date,
                    "title": c.title,
                    "body": list(c.body),
                    "hit": hit,
                    "hit_labels": [R.PATTERNS[x][0] for x in hit],
                    "total": len(c.p),
                    "score": len(hit) / len(c.p),
                    "shown": c.id in shown,
                }
            )
    out.sort(key=lambda m: (-len(m["hit"]), -m["score"]))
    return out[:3]


def payee_relatives(S: State) -> list[dict]:
    """客戶說的家人（依稱謂）在資料庫裡是哪幾位。"""
    rels = [r for r in S.relations if r in FAMILY]
    return [x for x in S.customer.get("relatives", []) if x["relation"] in rels]


def desired_goals(S: State) -> dict[str, tuple[str, str]]:
    """依目前事實，AI 認為四個目標應該是什麼狀態。"""
    out: dict[str, tuple[str, str]] = {}
    labels = [p["label"] for p in S.purposes]
    risky = [R.PATTERNS[c][0] for c in conv_patterns(S) if c in R.PROPOSE_ON and c != "PAYEE_MISMATCH"]
    # 用途
    if has(S, "SAFE_ACCOUNT"):
        first = next((x for x in labels if x != "監管帳戶"), None)
        out["purpose"] = ("ok", f"實際是匯入「監管帳戶」{f'，不是{first}' if first else ''}")
    elif has(S, "COVER_STORY"):
        out["purpose"] = ("doubt", f"用途說法改變：{' → '.join(labels)}")
    elif labels and risky:
        out["purpose"] = ("doubt", f"說是{labels[0]}，但提到{risky[0]}")
    elif labels:
        out["purpose"] = ("ok", f"客戶說用途：{labels[0]}")
    else:
        out["purpose"] = ("todo", "")
    # 收款人
    payee = S.txn.get("payee") or {}
    if S.denial:
        out["payee"] = ("ok", f"家人表示不認識收款人 {payee.get('name', '')}")
    elif has(S, "PAYEE_MISMATCH"):
        rel = next((r for r in S.relations if r in FAMILY), "家人")
        out["payee"] = ("doubt", f"收款戶名 {payee.get('name')}，不是客戶說的{rel}")
    elif payee.get("status") in ("alert", "suspicious"):
        out["payee"] = ("doubt", f"收款帳戶已被列管（{'警示帳戶' if payee['status'] == 'alert' else '疑似人頭'}）")
    elif payee.get("relation"):
        out["payee"] = ("ok", f"收款人是客戶的{payee['relation']}（{payee['name']}）")
    elif payee.get("category") == "business":
        out["payee"] = ("ok", f"收款人為公司帳戶：{payee['name']}")
    elif not payee and S.txn.get("type") == "withdrawal":
        out["payee"] = (
            ("doubt", "領現金，沒有收款帳戶，要確認錢最後交給誰") if has(S, "CASH_HANDOVER") else ("todo", "")
        )
    else:
        out["payee"] = ("todo", "")
    # 官方查證
    if S.call_result == "fraud":
        out["verify"] = ("ok", "165：常見詐騙手法，建議不要匯款")
    elif S.call_result == "clear":
        out["verify"] = ("ok", "165：查無相關詐騙通報")
    elif any(t["name"] == "dial_165_speaker" and t["status"] == "rej" for t in S.tools):
        out["verify"] = ("doubt", "未撥打 165，客戶說會自己查證")
    else:
        out["verify"] = ("todo", "")
    # 客戶決定
    ev = {"withdraw": "客戶表示今日不匯款", "hold": "客戶表示要先回家與家人討論", "insist": "客戶仍堅持今日辦理"}
    if S.review_result == "hold":
        out["decision"] = ("ok", "主管覆核後暫緩，等家人到場")
    elif S.decision_signal:
        out["decision"] = ("doubt" if S.decision_signal == "insist" else "ok", ev[S.decision_signal])
    else:
        out["decision"] = ("todo", "")
    return out


# ================================================================ 指令


class Session:
    def __init__(self, state: State | None = None, clock=time.time, agent: Agent | None = None):
        self.S = state or State()
        self.clock = clock
        self.agent = agent or Agent("rules")
        self.new: list[dict] = []
        self.toasts: list[dict] = []
        self.deep: list[TurnContext] = []  # 要交給 LLM 的句子（hub 取走、非同步分析，結果用 system_observe 送回）
        # hybrid：還在等 LLM 的客戶句子；這些句子的規則結果先不觸發開案提議（不寫入 events）
        self.awaiting: set[str] = set()
        self.phrase_jobs: list[tuple[TurnContext, str, list[str]]] = []  # 要請 LLM 改寫的提問（hub 取走）

    # ---- event 產生
    def emit(self, type_: str, actor: str, **payload: Any) -> dict:
        t = max(self.clock(), self.S.t + 0.001)
        e = {"type": type_, "actor": actor, "t": t, "payload": payload}
        apply(self.S, e)
        self.new.append(e)
        return e

    def toast(self, msg: str, code: str | None = None) -> None:
        self.toasts.append({"msg": msg, "code": code})

    def flush(self) -> tuple[list[dict], list[dict]]:
        out, toasts = self.new, self.toasts
        self.new, self.toasts = [], []
        return out, toasts

    # ---- 開始
    @classmethod
    def start(
        cls,
        session_id: str,
        counter: str,
        teller_id: str,
        customer: dict,
        txn: dict,
        lookups: list[dict],
        clock=time.time,
        channel: str = "counter",
        agent: Agent | None = None,
    ):
        s = cls(clock=clock, agent=agent)
        s.emit(
            "session.started",
            "teller",
            session_id=session_id,
            counter=counter,
            teller_id=teller_id,
            customer=customer,
            txn=txn,
            channel=channel,
            sop=R.SOP.ref,
            agent_mode=s.agent.mode,
        )
        for i, tool in enumerate(lookups, 1):
            s.emit("tool.executed", "ai", id=f"tc{i}", auto=True, **tool)
        return s

    # ---- 指令入口
    def command(self, role: str, name: str, args: dict | None = None) -> None:
        args = args or {}
        fn = getattr(self, f"{role}_{name}", None)
        if fn is None:
            raise CommandError(f"unknown command {role}.{name}")
        if self.S.phase == "closed" and name != "noop":
            raise CommandError("session closed")
        fn(**args)

    def _need(self, cond: bool, msg: str) -> None:
        if not cond:
            raise CommandError(msg)

    def _tool_id(self) -> str:
        return f"tc{len(self.S.tools) + 1}"

    def _exec(self, name: str, args: str, res: str, by: str = "teller") -> None:
        self.emit(
            "tool.executed",
            by if by != "ai" else "ai",
            id=self._tool_id(),
            name=name,
            args=args,
            res=res,
            auto=by == "ai",
            by=by,
        )

    def _propose(self, name: str, args: str, why: str, **extra: Any) -> None:
        if any(t["name"] == name for t in self.S.tools):
            return
        self.emit("tool.proposed", "ai", id=self._tool_id(), name=name, args=args, why=why, **extra)
        self.toast(f"AI 提議：{ASK_TOOL[name][0]}")

    # ---- 電話：客戶沒有螢幕，由行員念告知、記錄客戶口頭回答
    def teller_verbal_consent(self, yes: bool) -> None:
        self._need(self.S.channel == "phone" and self.S.phase == "consent", "not a phone consent")
        if yes:
            self.emit("consent.granted", "teller", notice_version="phone-1.0", method="verbal")
            self.toast("已記錄客戶口頭同意錄音", "consent.granted")
            self._start_care()
        else:
            self.emit("consent.declined", "teller", method="verbal")
            self.toast("客戶未同意錄音", "consent.declined")

    # ---- 客戶
    def customer_consent(self, yes: bool) -> None:
        self._need(self.S.phase == "consent", "not asking consent")
        if yes:
            self.emit("consent.granted", "customer", notice_version="demo-1.0")
            self.toast("客戶已同意錄音，開始關懷提問", "consent.granted")
            self._start_care()
        else:
            self.emit("consent.declined", "customer")
            self.toast("客戶未同意錄音", "consent.declined")

    def _start_care(self) -> None:
        """不分段：同意錄音後直接開始關懷提問，同時建立關懷記錄（不再等 AI 提議開案）。"""
        S = self.S
        n = sum(1 for e in S.events if e["type"] == "case.created")
        self.emit(
            "case.created",
            "system",
            case_id=f"CARE-{S.id[-4:].upper()}{n or ''}",
            trigger=[x["label"] for x in S.txn.get("signals", [])],
        )
        self._react()

    def customer_say(self, text: str, source: str = "typed") -> None:
        self._say("C", text, source)

    def customer_read(self) -> None:
        self._need(bool(self.S.push and self.S.push["state"] == "sent"), "nothing on screen")
        self.emit("customer.acknowledged", "customer", label=self.S.push["label"])  # type: ignore[index]
        self.toast("客戶已閱讀", "customer.acknowledged")
        self._react()

    # ---- 行員：對話
    def teller_say(self, text: str, source: str = "typed") -> None:
        self._say("T", text, source)

    def _say(self, sp: str, text: str, source: str = "typed") -> None:
        text = text.strip()
        self._need(bool(text), "empty")
        self._need(self.S.phase in ("listening", "sop"), "not listening")
        self._need(self.S.recording, "recording paused")
        turn_id = f"u{len(self.S.turns) + 1}"
        self._need(source in ("typed", "mic", "phone"), "bad source")
        self.emit(
            "transcript.finalized",
            "customer" if sp == "C" else "teller",
            turn_id=turn_id,
            sp=sp,
            text=text,
            source=source,
        )
        ctx = self.turn_context(turn_id)
        self._apply(self.agent.quick(ctx))
        if self.agent.wants_deep:
            self.deep.append(ctx)
            if self.agent.mode == "hybrid" and sp == "C":
                self.awaiting.add(turn_id)
        self._react()

    # ---- Agent 的理解 → events（harness 負責要對照資料的推論）
    def turn_context(self, turn_id: str) -> TurnContext:
        S = self.S
        i = next(k for k, t in enumerate(S.turns) if t["id"] == turn_id)
        t = S.turns[i]
        tx = S.txn
        payee = tx.get("payee") or {}
        parts = [
            ("臨櫃" if S.channel == "counter" else "電話") + ("匯出" if tx.get("type") == "transfer" else "提領現金"),
            money(tx.get("amount", 0)),
        ]
        if tx.get("source") == "time_deposit":
            parts.append("定存提前解約")
        if payee:
            parts.append(
                f"收款人 {payee.get('name')}（{payee.get('relation') or '非家人'}，{'首次往來' if tx.get('first') else '往來過'}）"
            )
        return TurnContext(
            turn=Turn(turn_id=t["id"], sp=t["sp"], text=t["text"]),
            recent=[
                Turn(turn_id=x["id"], sp=x["sp"], text=x["text"]) for x in S.turns[max(0, i - 6) : i] if x["sp"] in "TC"
            ],
            phase=S.phase,
            known_patterns=[f"{c}（{R.PATTERNS[c][0]}）" for c in conv_patterns(S)],
            purposes=[p["label"] for p in S.purposes],
            relations=list(S.relations),
            txn="，".join(parts),
            goal=instr(S)["goal"] if S.phase == "sop" and S.goals else None,
        )

    def _apply(self, obs: Observation) -> None:
        S = self.S
        turn_id = obs.turn_id
        t = _turn(S, turn_id)
        by = obs.by
        if t["sp"] == "T":
            for pb in R.SOP.probes:  # 行員問了題庫裡的哪一題（決定性比對）
                if pb.detect and pb.id not in S.asked and re.search(pb.detect, t["text"]):
                    self.emit("probe.asked", "ai", probe=pb.id, turn_id=turn_id)
            for did in obs.teller_did:
                if did not in S.did:
                    self.emit("guidance.done", "ai", did=did, turn_id=turn_id, label=R.TELLER_DID[did][0], by=by)
            if obs.banned and not t["ban"]:
                self.emit("guidance.banned_word", "ai", turn_id=turn_id)
                self.toast("提醒：避免說「詐騙」")
            return
        text = t["text"]
        for f in obs.findings:
            if f.code not in R.PATTERNS:
                continue
            if f.code not in S.patterns:
                self.emit("pattern.detected", "ai", code=f.code, turn_id=turn_id, quote=f.quote, by=by)
            elif by in ("llm", "merged") and f.quote not in S.evidence.get(turn_id, []):
                # 規則已經抓到、LLM 也同意：記下 LLM 的證據原句（逐字稿標色、稽核用）
                self.emit("pattern.confirmed", "ai", code=f.code, turn_id=turn_id, quote=f.quote, by=by)
        if obs.purpose and obs.purpose.key in PURPOSES and obs.purpose.key not in {p["key"] for p in S.purposes}:
            had = bool(S.purposes)
            self.emit("purpose.stated", "ai", key=obs.purpose.key, label=obs.purpose.label, turn_id=turn_id, by=by)
            if had and "COVER_STORY" not in S.patterns:  # 用途類別改變 = 說法前後不一致（harness 判斷）
                self.emit("pattern.detected", "ai", code="COVER_STORY", turn_id=turn_id, quote=text, by="harness")
        rel = obs.relation
        if rel and rel not in S.relations:
            self.emit("relation.claimed", "ai", relation=rel, turn_id=turn_id, by=by)
            payee = S.txn.get("payee") or {}
            # 對照資料庫（harness 判斷）；收款人是公司（學校、車行、工程行）不算——幫家人付給公司是正常的
            if rel in FAMILY and payee and payee.get("category") != "business" and "PAYEE_MISMATCH" not in S.patterns:
                known = [x for x in S.customer.get("relatives", []) if x["relation"] == rel]
                if payee.get("id") not in {x["id"] for x in known}:
                    names = "、".join(x["name"] for x in known) or "資料庫中沒有這位家人"
                    self.emit(
                        "pattern.detected",
                        "ai",
                        code="PAYEE_MISMATCH",
                        turn_id=turn_id,
                        quote=text,
                        detail=f"收款戶名 {payee.get('name')}；客戶的{rel}：{names}",
                        by="harness",
                    )
        if obs.denial and (S.did.get("callFamily") or has(S, "PAYEE_MISMATCH") or has(S, "NEW_PHONE")):
            if not S.denial:
                self.emit("family.denied", "ai", turn_id=turn_id, by=by)
        if obs.wants_165 and not S.want165:
            self.emit("customer.wants_165", "ai", turn_id=turn_id, by=by)
        if S.phase == "sop" and obs.decision and obs.decision != S.decision_signal:
            # 晚到的 LLM 結果不能蓋掉之後的句子已經表達的決定
            later = [
                e
                for e in S.events
                if e["type"] == "decision.detected"
                and _turn_index(S, e["payload"]["turn_id"]) > _turn_index(S, turn_id)
            ]
            if not later:
                self.emit("decision.detected", "ai", choice=obs.decision, turn_id=turn_id, by=by)

    def system_observe(self, observation: dict, fallback: bool = False) -> None:
        """hub 把 LLM 的結果送回來（不是 WebSocket 指令；外部不能呼叫 system 角色）。"""
        S = self.S
        deep = Observation.model_validate(observation)
        self._need(any(t["id"] == deep.turn_id for t in S.turns), "unknown turn")
        meta = {
            "turn_id": deep.turn_id,
            "by": deep.by,
            "model": deep.model,
            "latency_ms": deep.latency_ms,
            "codes": deep.codes(),
            "dropped": deep.dropped,
            "fallback": fallback,
        }
        if self.agent.mode == "shadow":
            self.emit("agent.shadow", "ai", **meta, observation=deep.model_dump(mode="json"))
            return
        self.emit("agent.observed", "ai", **meta)
        if S.phase not in ("listening", "sop"):
            return
        quick = self.agent.quick(self.turn_context(deep.turn_id))
        if self.agent.mode == "hybrid":
            final = quick if fallback else merge(quick, deep, "veto")
            if not fallback:  # 規則抓到、LLM 不認同 → 撤回（只撤這一句的支持）
                keep = set(final.codes())
                for c in quick.codes():
                    if c not in keep and deep.turn_id in S.patterns.get(c, []):
                        self.emit("pattern.retracted", "ai", code=c, turn_id=deep.turn_id, by="llm")
            self.awaiting.discard(deep.turn_id)
        else:
            final = deep
        self._apply(final)
        self._react()
        if S.phase == "sop" and S.goals and self.agent.phraser is not None and _turn(S, deep.turn_id)["sp"] == "C":
            i = instr(S)
            if i["mode"] in ("do", "listen"):
                self.phrase_jobs.append((self.turn_context(deep.turn_id), i["goal"], asks(S)))

    def system_suggest(self, turn_id: str, goal: str, text: str) -> None:
        """hub 把 LLM 改寫的提問送回來（已通過 phrasing.valid 檢查）。"""
        if self.S.phase != "sop":
            return
        last_c = next((t["id"] for t in reversed(self.S.turns) if t["sp"] == "C"), None)
        if turn_id != last_c:  # 客戶已經又說了新的話，這個建議過時了
            return
        self.emit("guidance.suggested", "ai", turn_id=turn_id, goal=goal, text=text)

    def _react(self) -> None:
        """每次有新事實後：更新確認事項、提問強度、提議動作（不分段，沒有「提議開案」這一關）。"""
        S = self.S
        if S.phase != "sop":
            return
        for g, (st, ev) in desired_goals(S).items():
            if [st, ev] != S.goals[g]["ai"] and st != "todo":
                self.emit("goal.updated", "ai", goal=g, st=st, ev=ev, by="AI")
        # 提問強度（只升不降）。hybrid：只有規則支持、LLM 還沒確認的特徵先不算（約晚 0.5–1 秒）
        ready = [c for c in S.pattern_order if any(t is None or t not in self.awaiting for t in S.patterns.get(c, []))]
        lvl, reasons = care_level(S, ready)
        if lvl > S.level:
            self.emit("care.level", "ai", level=lvl, reasons=reasons, label=R.SOP.levels.get(lvl, ""))
            if lvl >= 2:
                self.toast(f"提問強度升到「{R.SOP.levels[lvl]}」：{'、'.join(reasons[:2])}", "care.level")
        # 提議動作（一次只提一個；客戶在看畫面時不提；介入類只在 L2 以上）
        if S.push and S.push["state"] == "sent":
            return
        m = matches(S)
        if S.level >= 2 and m and not S.decision_signal and (has(S, "PRE_WARNED") or len(conv_patterns(S)) >= 2):
            top = m[0]
            self._propose(
                "show_customer_case",
                f"case_id={top['id']}, format=elder_large_text",
                f"讓客戶看一則特徵相似的案例（符合 {len(top['hit'])}/{top['total']}），由客戶自己比對"
                + ("；客戶已被預告「銀行會說你被騙」，行員口頭說明可能被排斥" if has(S, "PRE_WARNED") else ""),
                case_id=top["id"],
            )
        if (S.did.get("invite165") or S.want165) and S.call is None:
            self._propose(
                "dial_165_speaker",
                "line=counter, speaker=on",
                "由行員用櫃台電話撥打 165 並開擴音，客戶不用自己找號碼、按按鍵"
                + ("；客戶說不太會用手機" if S.want165 else ""),
            )
        if (
            S.level >= 2
            and has(S, "AUTHORITY_CLAIM")
            and any(t["name"] == "show_customer_case" and t["status"] != "pending" for t in S.tools)
        ):
            self._propose(
                "show_customer_comparison", "template=police_vs_real", "讓客戶逐項比對自己遇到的狀況和真正的檢警做法"
            )

    # ---- 行員：錄音與同意
    def teller_reask_consent(self) -> None:
        self._need(self.S.phase == "declined", "consent not declined")
        self.emit("consent.reasked", "teller")

    def teller_toggle_rec(self) -> None:
        self._need(self.S.phase in ("listening", "sop"), "not listening")
        self.emit("recording.resumed" if not self.S.recording else "recording.paused", "teller")

    def teller_add_note(self, text: str) -> None:
        self._need(text in R.NOTE_CHIPS and text not in self.S.notes, "bad note")
        self.emit("teller.note", "teller", text=text)
        code = R.NOTE_CHIPS[text]
        if code and code not in self.S.patterns:
            self.emit("pattern.detected", "teller", code=code, turn_id=None, quote=text)
        self._react()

    # ---- 行員：開案
    def teller_set_goal(self, goal: str, st: str) -> None:
        self._need(self.S.phase == "sop" and goal in self.S.goals and st in ("ok", "doubt"), "bad goal")
        self.emit(
            "goal.updated", "teller", goal=goal, st=st, ev="行員確認" if st == "ok" else "行員認為仍有疑點", by="teller"
        )

    # ---- 行員：核准／拒絕 AI 的提議
    def teller_approve_tool(self, tool_id: str, speak: bool = False) -> None:
        S = self.S
        tc = next((t for t in S.tools if t["id"] == tool_id and t["status"] == "pending"), None)
        if tc is None:
            raise CommandError("no such pending tool")
        name = tc["name"]
        if name == "show_customer_case":
            self.emit("tool.approved", "teller", tool_id=tool_id, res="行員核准，已顯示於客戶螢幕")
            self._push("case", f"相似案例 {tc['case_id']}", speak, case_id=tc["case_id"])
        elif name == "show_customer_comparison":
            self.emit("tool.approved", "teller", tool_id=tool_id, res="行員核准，已顯示於客戶螢幕")
            self._push("compare", "對照表", speak)
        elif name == "dial_165_speaker":
            self.emit("tool.approved", "teller", tool_id=tool_id, res="行員以櫃台電話撥出 165（系統記錄撥打時間）")
            self.emit("call.started", "teller", line="165", dialed_by="teller")
            self.toast("已記錄：撥打 165", "call.started")
        elif name == "notify_trusted_contact":
            self.emit("tool.waiting_supervisor", "teller", tool_id=tool_id, res="行員已核准，等待主管覆核後發送")
            if S.review != "pending":  # 還沒送過、或主管已經覆核完：再送一次
                self.emit("review.requested", "teller", reason="通知指定聯絡人需主管覆核")
            self.toast("已送主管覆核", "review.requested")
        self._react()

    def teller_reject_tool(self, tool_id: str) -> None:
        self._need(any(t["id"] == tool_id and t["status"] == "pending" for t in self.S.tools), "no such pending tool")
        self.emit("tool.rejected", "teller", tool_id=tool_id)
        self.toast("已拒絕 AI 的提議", "tool.rejected")
        self._react()

    def teller_show_case(self, case_id: str, speak: bool = False) -> None:
        self._need(R.case_for_customer(case_id) is not None and self.S.phase in ("listening", "sop"), "bad case")
        self._need(not (self.S.push and self.S.push["state"] == "sent"), "customer is reading")
        pending = next((t for t in pending_tools(self.S) if t.get("case_id") == case_id), None)
        if pending:
            self.teller_approve_tool(pending["id"], speak)
            return
        self._exec(
            "show_customer_case", f"case_id={case_id}, format=elder_large_text", "行員主動推送，已顯示於客戶螢幕"
        )
        self._push("case", f"相似案例 {case_id}", speak, case_id=case_id)

    def teller_push_safety(self, speak: bool = False) -> None:
        self._need(self.S.phase in ("listening", "sop"), "not in service")
        self._need(not (self.S.push and self.S.push["state"] == "sent"), "customer is reading")
        self._push("safety", "安全提醒", speak)

    def _push(self, kind: str, label: str, speak: bool, case_id: str | None = None) -> None:
        if speak:
            self._exec(
                "speak_to_customer",
                f"lang={self.S.customer.get('language', 'zh')}, content={label}",
                "已用語音唸出（模擬）",
            )
        self.emit("customer.prompt.created", "teller", kind=kind, label=label, case_id=case_id)
        self.toast("已顯示到客戶螢幕", "customer.prompt.created")

    def teller_call_result(self, result: str) -> None:
        self._need(self.S.call == "calling" and result in ("fraud", "clear"), "no call")
        self.emit("call.result", "teller", result=result)
        self._react()

    # ---- 行員：交易決定、主管、結案
    def teller_decide(self, decision: str) -> None:
        S = self.S
        self._need(S.phase == "sop" and decision in ("withdraw", "hold", "review") and not S.decision, "cannot decide")
        self.emit("transaction.decided", "teller", decision=decision)
        if decision == "withdraw":
            self._settle("cancelled", "teller", "客戶決定撤回")
            self.toast("交易已撤回", "transaction.cancelled")
        elif decision == "hold":
            self._settle("held", "teller", "客戶回家與家人討論")
        else:
            if not S.review:
                self._exec("draft_review_packet", f"case={S.case_id}", "已整理覆核摘要", by="ai")
                self.emit("review.requested", "teller", reason="客戶仍要辦理")
            self.toast("已請求主管覆核", "review.requested")
            dc = S.customer.get("designated")
            if dc:
                self._propose(
                    "notify_trusted_contact",
                    f"contact={dc['relation']} {dc['name']}, channel=sms",
                    f"客戶仍堅持辦理。客戶登記的指定聯絡人是{dc['relation']}（{dc['name']}）。需行員與主管雙重核准。",
                )

    def teller_request_review(self) -> None:
        self._need(self.S.phase == "sop" and not self.S.review, "cannot request review")
        self._exec(
            "draft_review_packet", f"case={self.S.case_id}", "已整理覆核摘要（警示、帳戶查詢、對話重點）", by="ai"
        )
        self.emit("review.requested", "teller", reason="行員請求覆核")
        self.toast("已送出主管覆核", "review.requested")

    def supervisor_review(self, result: str) -> None:
        S = self.S
        self._need(S.review == "pending" and result in ("hold", "proceed"), "no review pending")
        self.emit("review.decided", "supervisor", result=result)
        for t in [t for t in S.tools if t["status"] == "waitsup"]:
            self.emit("tool.approved", "supervisor", tool_id=t["id"], res="主管覆核通過，已排入通知")
            if t["name"] == "notify_trusted_contact":
                self._queue_notification(result)
        if S.decision == "review":
            if result == "hold":
                self._settle("held", "supervisor", "主管覆核暫緩")
            else:
                self._settle("posted", "supervisor", "主管覆核後依客戶意願辦理")
        self.toast("主管已回覆", "review.decided")
        self._react()

    def _queue_notification(self, result: str) -> None:
        """通知客戶的指定聯絡人。實際發送由 notify.py 處理（模擬家人手機頁，有設定時加 LINE）。"""
        S = self.S
        dc = S.customer.get("designated") or {}
        name = S.customer.get("name", "")
        what = "匯款" if S.txn.get("type") == "transfer" else "提領現金"
        status = "已先暫緩" if result == "hold" else "客戶仍堅持辦理"
        text = (
            f"【饒炸165・模擬】{dc.get('name', '')}您好，您是{name}登記的指定聯絡人（{dc.get('relation', '')}）。"
            f"{name}今天在銀行{'電話' if S.channel == 'phone' else '櫃台'}辦理{what} {money(S.txn.get('amount', 0))}，"
            f"行員發現可能是詐騙，交易{status}。請儘快打電話關心，或撥 165 反詐騙專線確認。"
        )
        self.emit(
            "notification.queued",
            "supervisor",
            notification_id=f"NT-{S.id}-{len([e for e in S.events if e['type'] == 'notification.queued']) + 1}",
            to={k: dc.get(k) for k in ("name", "relation", "phone")},
            text=text,
        )

    def teller_close(self, outcome: str, reason: str, follows: list[str] | None = None) -> None:
        S = self.S
        reason = reason.strip()
        self._need(bool(reason), "reason required")
        allowed = (
            {"withdrew", "held", "escalated", "safe", "unresolved"} if S.case_id else {"nc_done", "nc_hold", "nc_sup"}
        )
        self._need(outcome in allowed, "bad outcome")
        follows = [f for f in (follows or []) if f in R.FOLLOWS] if S.case_id else []
        if S.txn_status == "pending":  # 還沒有人決定交易：依結案結果
            status = {"nc_done": "posted", "safe": "posted", "withdrew": "cancelled"}.get(outcome, "held")
            self._settle(status, "teller", R.OUTCOMES[outcome])
        if S.txn.get("amount", 0) >= 30_000:  # 與 seed 相同：臨櫃 3 萬以上留一筆關懷提問記錄
            self.emit(
                "care_check.recorded",
                "teller",
                template="tba-care-template",
                case_id=S.case_id,
                outcome=outcome,
                patterns=list(S.pattern_order),
            )
        for f in follows:
            getattr(self, f"_follow_{f}")(reason, outcome)
        self._flag_risk(outcome)
        self.emit("session.closed", "teller", outcome=outcome, reason=reason, follows=follows)

    def _flag_risk(self, outcome: str) -> None:
        """跨通路接力：臨櫃有疑點的結案，留一筆 72 小時的風險標記，給手機銀行等其他通路查（cross-channel.md）。"""
        S = self.S
        if not S.case_id or not (
            outcome in ("withdrew", "held", "escalated") or (outcome == "unresolved" and S.level >= 2)
        ):
            return
        self.emit(
            "risk.flagged",
            "system",
            level="hold" if outcome == "escalated" else "watch",
            reasons=conv_patterns(S),
            payee_id=(S.txn.get("payee") or {}).get("id"),
            case_id=S.case_id,
            outcome=outcome,
            expires_at=_iso(S.t + RISK_FLAG_HOURS * 3600),
        )

    # ---- 交易真的入帳／撤回／暫緩
    def _settle(self, status: str, by: str, why: str) -> None:
        S = self.S
        if S.txn_status != "pending":
            return
        if status == "posted":
            self._post()
        ref = {"ref": S.txn["ref"]} if S.txn.get("ref") else {}  # 手機銀行轉帳被暫停後的電話服務
        self.emit(f"transaction.{status}", by, by=by, reason=why, amount=S.txn.get("amount"), **ref)

    def _post(self) -> None:
        """金流事件的 payload 慣例見 db/migrations/0001：account／amount／direction。"""
        tx, L = self.S.txn, self.S.txn.get("ledger") or {}
        amt = float(tx["amount"])
        if not L.get("savings"):
            raise CommandError("no ledger")
        if tx.get("source") == "time_deposit" and L.get("time_deposit"):
            td_amt = float(L.get("td_balance") or 0)
            self.emit("time_deposit.terminated", "teller", account=L["time_deposit"], amount=td_amt, direction="out")
            self.emit("time_deposit.paid_out", "teller", account=L["savings"], amount=td_amt, direction="in")
        payee = tx.get("payee") or {}
        purpose = self.S.purposes[0]["label"] if self.S.purposes else None
        if tx["type"] == "transfer":
            self.emit(
                "transfer",
                "teller",
                account=L["savings"],
                amount=amt,
                direction="out",
                counterparty_id=payee.get("id"),
                to_account=L.get("to_account"),
                to_name=payee.get("name"),
                purpose_stated=purpose,
                **({"ref": tx["ref"]} if tx.get("ref") else {}),
            )
        else:
            self.emit("withdrawal", "teller", account=L["savings"], amount=amt, direction="out", method="cash")

    # ---- 結案後續動作（寫成 events；views 見 db/migrations/0002）
    def _follow_followup(self, reason: str, outcome: str) -> None:
        S = self.S
        self.emit(
            "followup.scheduled",
            "teller",
            followup_id=f"FU-{S.id}",
            case_id=S.case_id,
            due_at=_iso(S.t + 3 * 86400),
            assignee=S.teller_id,
            reason=summary(S),
        )

    def _follow_report(self, reason: str, outcome: str) -> None:
        S = self.S
        payee = S.txn.get("payee") or {}
        quotes = [t["text"] for t in S.turns if t["sp"] == "C"][-5:]
        labels = [R.PATTERNS[c][0] for c in S.pattern_order]
        text = "\n".join(
            [
                f"案件：{S.case_id}",
                f"疑似人頭收款帳戶：{payee.get('name', '（領現，無收款帳戶）')} {payee.get('account', '')}",
                f"交易：{'匯款' if S.txn.get('type') == 'transfer' else '領現'} {money(S.txn.get('amount', 0))}",
                f"話術特徵：{'、'.join(labels) or '無'}",
                "客戶原話：",
                *[f"  「{q}」" for q in quotes],
                f"經過：{reason}",
            ]
        )
        self.emit(
            "report.drafted",
            "ai",
            report_id=f"RPT-{S.id}",
            case_id=S.case_id,
            payee={k: payee.get(k) for k in ("id", "name", "account", "status")},
            amount=S.txn.get("amount"),
            patterns=list(S.pattern_order),
            text=text,
        )

    def _follow_pattern(self, reason: str, outcome: str) -> None:
        S = self.S
        self.emit(
            "case_pattern.submitted",
            "teller",
            case_id=S.case_id,
            patterns=list(S.pattern_order),
            purposes=[p["label"] for p in S.purposes],
            relations=S.relations,
            cases_shown=[
                t.get("case_id") for t in S.tools if t["name"] == "show_customer_case" and t["status"] == "ok"
            ],
            tools=[{"name": t["name"], "status": t["status"]} for t in S.tools if not t.get("auto")],
            declines=S.declines,
            notes=S.notes,
            decision=S.decision,
            call_result=S.call_result,
            outcome=outcome,
            txn_status=S.txn_status,
        )


# ================================================================ 畫面


def money(n: float) -> str:
    return f"NT$ {int(n):,}"


STRONG = {"MULE_SIGNALS"}  # 交易查詢就有的強訊號（收款帳戶已被列管）
SOFT = {"URGENCY", "COVER_STORY", "FAMILY_EMERGENCY", "TD_TERMINATION"}


def care_level(S: State, codes: list[str]) -> tuple[int, list[str]]:
    """提問強度（決定性規則；見 docs/50-architecture/guided-care.md）。"""
    lbl = lambda cs: [R.PATTERNS[c][0] for c in cs]  # noqa: E731
    if S.review:
        return 3, ["已請求主管覆核"]
    strong = [c for c in codes if c in R.PROPOSE_ON or c in STRONG]
    if strong or S.denial or S.call or (S.push and S.push["kind"] != "safety"):
        return 2, lbl(strong) or ["已在查證"]
    soft = [c for c in codes if c in SOFT]
    if "FIRST_BENEFICIARY" in codes and "LARGE_AMOUNT" in codes:
        soft += ["FIRST_BENEFICIARY", "LARGE_AMOUNT"]
    doubt = [g for g, v in S.goals.items() if v["st"] == "doubt"]
    if soft or doubt:
        return 1, lbl(soft) + [f"{dict(GOALS)[g]}有疑點" for g in doubt]
    return 0, []


def next_probes(S: State, n: int = 3) -> list:
    """下一題（引導出證據）：目前強度以下、還沒問過、要找的證據還沒出現的題目（依 SOP 順序）。"""
    purposes = {p["key"] for p in S.purposes}
    out = []
    for pb in R.SOP.probes:
        if pb.level > S.level or pb.id in S.asked:
            continue
        if pb.purposes and not (purposes & set(pb.purposes)):
            continue
        if pb.seeks and all(has(S, c) for c in pb.seeks):
            continue
        if pb.id == "cash_to_whom" and S.txn.get("type") != "withdrawal":
            continue
        if pb.id == "payee" and not S.txn.get("payee"):
            continue
        out.append(pb)
    if S.level >= 2:  # 證據夠了：先介入查證（跟家人有關的先請客戶打給家人，否則先邀 165）
        fam = any(has(S, c) for c in ("PAYEE_MISMATCH", "FAMILY_EMERGENCY", "NEW_PHONE"))
        first = "call_family" if fam else "invite_165"
        out.sort(key=lambda p: (p.level != 2, p.id != first))
    return out[:n]


def instr(S: State) -> dict:
    """「現在做」：先處理通話與客戶的決定，其他時候由提問策略決定下一題。"""
    if S.call == "calling":
        return {"goal": "verify", "title": "陪客戶聽 165 說明，聽完記下結果", "mode": "call"}
    if S.decision_signal or S.decision:
        return {"goal": "decision", "title": "", "mode": "decide"}
    nxt = next_probes(S, 1)
    if nxt:
        return {"goal": nxt[0].goal, "title": nxt[0].ask, "mode": "do", "probe": nxt[0].id}
    return _instr_goals(S)


def _instr_goals(S: State) -> dict:
    """題庫問完之後：依還沒確認的事項（舊的「現在做」邏輯）。"""
    payee = S.txn.get("payee") or {}
    rel = next((r for r in S.relations if r in FAMILY), "家人")
    if S.call == "calling":
        return {"goal": "verify", "title": "陪客戶聽 165 說明，聽完記下結果", "mode": "call"}
    if S.decision_signal or S.decision:  # 客戶已表態：先處理交易，其他事項仍可在上方手動確認
        return {"goal": "decision", "title": "", "mode": "decide"}
    for g, _ in GOALS:
        st = S.goals[g]["st"]
        if st == "ok":
            continue
        if g == "purpose":
            if "askPurpose" not in S.did and not S.purposes:
                return {"goal": g, "title": "問客戶這筆錢的用途", "mode": "do"}
            if has(S, "AUTHORITY_CLAIM") and "askContact" not in S.did:
                return {"goal": g, "title": "問客戶「對方」是怎麼聯絡他的", "mode": "do"}
            if st == "todo":
                return {"goal": g, "title": "聽客戶怎麼說", "mode": "listen"}
        if g == "payee":
            if has(S, "PAYEE_MISMATCH") and "callFamily" not in S.did:
                return {"goal": g, "title": f"收款人不是客戶說的{rel}，請客戶直接打給{rel}確認", "mode": "do"}
            if "askPayee" not in S.did and st == "todo" and payee:
                return {"goal": g, "title": "問客戶收款帳戶是誰的名字", "mode": "do"}
            if st == "todo" or ("callFamily" in S.did and not S.denial and has(S, "PAYEE_MISMATCH")):
                return {"goal": g, "title": "聽客戶怎麼說", "mode": "listen"}
        if g == "verify":
            if "invite165" not in S.did and S.call is None:
                return {"goal": g, "title": "告訴客戶真的檢警、銀行不會要人匯款，邀他一起打 165", "mode": "do"}
            if st == "todo":
                return {"goal": g, "title": "聽客戶怎麼說", "mode": "listen"}
        if g == "decision" and not S.decision_signal:
            return {"goal": g, "title": "聽客戶怎麼決定", "mode": "listen"}
    return {"goal": "decision", "title": "", "mode": "decide"}


def asks(S: State) -> list[str]:
    for code in reversed(S.pattern_order):
        if code in R.ASKS:
            return R.ASKS[code]
    return []


def _asks_view(S: State, i: dict) -> dict:
    if i["mode"] == "decide":
        return {"asks": [], "suggested": None}
    base = [p.ask for p in next_probes(S, 3)[1:]] + asks(S)
    sug = S.suggestion["text"] if S.suggestion and S.suggestion["goal"] == i["goal"] else None
    return {
        "asks": ([sug] if sug else []) + [a for a in base if a != sug and a != i.get("title")][:2],
        "suggested": sug,
    }


def cues(S: State) -> list[dict]:
    out = []
    for code in S.pattern_order:
        if code in R.CUES and R.PATTERNS[code][1] in R.TRIGGER_SRC:
            cls, tag, text = R.CUES[code]
            out.append({"key": code, "cls": cls, "tag": tag, "text": text})
    if S.banned:
        cls, tag, text = R.CUES["BANNED"]
        out.append({"key": "BANNED", "cls": cls, "tag": tag, "text": text})
    return list(reversed(out))


def status(S: State) -> list[str]:
    if S.review == "done" and S.decision == "review":
        return ["ok", "主管覆核後暫緩交易" if S.review_result == "hold" else "主管同意依客戶意願辦理"]
    if S.decision_signal:
        return {
            "insist": ["warn", "客戶仍要辦理"],
            "hold": ["ok", "客戶想先回家問家人"],
            "withdraw": ["ok", "客戶決定今日不辦理"],
        }[S.decision_signal]
    if S.case_id:
        return ["warn", f"疑似{_scam_type(S)}・尚未確認"]
    if S.proposal["open"]:
        return ["warn", "AI " + ("再次" if S.declines else "") + "提議開案・等你決定"]
    if S.declines:
        return ["muted", f"已記錄不開案（{len(S.declines)} 次）・AI 持續聆聽"]
    if conv_patterns(S):
        return ["warn", "出現需要留意的說法"]
    return ["muted", "AI 聆聽中・尚無具體線索"]


def _scam_type(S: State) -> str:
    m = matches(S)
    if m:
        return m[0]["type"]
    return "詐騙"


def summary(S: State) -> str:
    tx = S.txn
    payee = tx.get("payee")
    act = "匯款" if tx.get("type") == "transfer" else "領現金"
    s = f"客戶要{act} {money(tx.get('amount', 0))}"
    if payee:
        s += f"給{'首次往來的' if tx.get('first') else ''}{payee['name']}"
    if tx.get("source") == "time_deposit":
        s += "，資金來自今日解約的定存"
    s += "。"
    labels = [R.PATTERNS[c][0] for c in conv_patterns(S)]
    if labels:
        s += "對話中出現：" + "、".join(labels) + "。"
    return s


def facts(S: State) -> list[list[str]]:
    tx = S.txn
    payee = tx.get("payee") or {}
    f: list[list[str]] = []
    if S.purposes:
        f.append(["用途說法", " → ".join(p["label"] for p in S.purposes), "flag" if has(S, "COVER_STORY") else ""])
    if payee:
        f.append(["收款人", f"{payee['name']}・{payee['account']}", "flag" if has(S, "PAYEE_MISMATCH") else ""])
        if payee.get("status") in ("alert", "suspicious"):
            f.append(["帳戶狀態", "警示帳戶" if payee["status"] == "alert" else "疑似人頭帳戶", "flag"])
        f.append(
            [
                "往來記錄",
                "首次往來" if tx.get("first") else f"往來過 {tx.get('times', 0)} 次",
                "flag" if tx.get("first") else "",
            ]
        )
    if has(S, "PAYEE_MISMATCH"):
        det = next((e["payload"].get("detail") for e in S.events if e["payload"].get("code") == "PAYEE_MISMATCH"), "")
        f.append(["收款人比對", det or "", "flag"])
    base = tx.get("baseline") or {}
    if base.get("max"):
        f.append(["近一年單筆最高", money(base["max"]), "flag" if has(S, "LARGE_AMOUNT") else ""])
    f.append(
        [
            "資金來源",
            "今日解約定存" if tx.get("source") == "time_deposit" else "活期存款",
            "flag" if tx.get("source") == "time_deposit" else "",
        ]
    )
    if S.denial:
        f.append(["家人", "表示不認識收款人", "flag"])
    if S.call_result:
        f.append(["165 專員", "常見詐騙手法" if S.call_result == "fraud" else "查無相關通報", "ok"])
    for n in S.notes:
        f.append(["行員觀察", n, ""])
    return f


EVENT_TEXT = {
    "session.started": lambda p: (
        f"開始臨櫃服務：{p['customer']['name']}，{'匯款' if p['txn']['type'] == 'transfer' else '領現'} {money(p['txn']['amount'])}"
    ),
    "consent.granted": lambda p: "客戶於螢幕同意錄音",
    "consent.declined": lambda p: "客戶未同意錄音；不擷取音訊",
    "consent.reasked": lambda p: "重新詢問錄音同意",
    "recording.paused": lambda p: "暫停錄音",
    "recording.resumed": lambda p: "恢復錄音",
    "transcript.finalized": lambda p: f"{SPK[p['sp']]}：{p['text']}",
    "guidance.done": lambda p: f"AI 判斷行員已做到：{p['label']}",
    "guidance.banned_word": lambda p: "偵測到行員說出「詐騙」",
    "pattern.detected": lambda p: (
        f"偵測特徵 {p['code']}：{R.PATTERNS[p['code']][0]}"
        + {"llm": "（LLM）", "merged": "（LLM）", "harness": "（比對資料）"}.get(p.get("by", ""), "")
        + (f"　證據「{p['quote']}」" if p.get("by") in ("llm", "merged") and p.get("quote") else "")
    ),
    "purpose.stated": lambda p: f"客戶說用途：{p['label']}",
    "relation.claimed": lambda p: f"客戶提到：{p['relation']}",
    "family.denied": lambda p: "客戶轉述家人否認",
    "customer.wants_165": lambda p: "客戶表示不會打 165",
    "decision.detected": lambda p: {"withdraw": "客戶表示不辦了", "hold": "客戶想先回家討論", "insist": "客戶仍要辦理"}[
        p["choice"]
    ],
    "goal.updated": lambda p: (
        f"{'行員' if p['by'] == 'teller' else 'AI'}更新「{dict(GOALS)[p['goal']]}」→ {GST[p['st']]}：{p['ev']}"
    ),
    "tool.executed": lambda p: f"{'AI 查詢' if p.get('auto') else '執行'} {p['name']} → {p.get('res', '')}",
    "tool.proposed": lambda p: f"AI 提議 {p['name']}",
    "tool.approved": lambda p: f"核准 {p['tool_id']}：{p.get('res', '')}",
    "tool.rejected": lambda p: f"行員拒絕 {p['tool_id']}",
    "tool.waiting_supervisor": lambda p: f"{p['tool_id']} 等待主管覆核",
    "case_proposal.created": lambda p: f"AI 提議開案：{p['reason']}",
    "case_proposal.declined": lambda p: f"行員不開案，理由：{p['reason']}",
    "case.created": lambda p: (
        f"開始關懷提問：{p['case_id']}" + (f"（觸發：{'、'.join(p['trigger'])}）" if p.get("trigger") else "")
        if p.get("trigger") is not None
        else f"行員同意開案：{p['case_id']}"
    ),
    "care.level": lambda p: f"提問強度 → L{p['level']}「{p.get('label', '')}」：{'、'.join(p['reasons'])}",
    "probe.asked": lambda p: f"行員問了：{p['probe']}",
    "customer.prompt.created": lambda p: f"客戶螢幕顯示：{p['label']}",
    "customer.acknowledged": lambda p: f"客戶看完 {p['label']}",
    "call.started": lambda p: "櫃台電話撥打 165（擴音）",
    "call.result": lambda p: "165 說明：" + ("常見詐騙手法" if p["result"] == "fraud" else "查無相關通報"),
    "transaction.decided": lambda p: {"withdraw": "交易撤回", "hold": "交易暫緩", "review": "送主管覆核"}[
        p["decision"]
    ],
    "review.requested": lambda p: f"請求主管覆核：{p['reason']}",
    "review.decided": lambda p: "主管覆核：" + ("暫緩交易" if p["result"] == "hold" else "依客戶意願辦理"),
    "teller.note": lambda p: f"行員註記：{p['text']}",
    "session.closed": lambda p: f"結束：{R.OUTCOMES[p['outcome']]}",
    "risk.flagged": lambda p: f"留下 72 小時跨通路提醒（{'暫緩' if p['level'] == 'hold' else '注意'}）",
    "transaction.posted": lambda p: f"交易已入帳（{p['reason']}）",
    "transaction.cancelled": lambda p: f"交易已撤回（{p['reason']}）",
    "transaction.held": lambda p: f"交易暫緩（{p['reason']}）",
    "transfer": lambda p: f"匯出 {money(p['amount'])} → {p.get('to_name') or ''}",
    "withdrawal": lambda p: f"提領現金 {money(p['amount'])}",
    "time_deposit.terminated": lambda p: f"定存解約 {money(p['amount'])}",
    "time_deposit.paid_out": lambda p: f"定存本金轉入活存 {money(p['amount'])}",
    "care_check.recorded": lambda p: "留存關懷提問記錄",
    "notification.queued": lambda p: f"排入通知：{p['to'].get('relation') or ''} {p['to'].get('name') or ''}",
    "followup.scheduled": lambda p: f"排定 3 天後電話關懷（{p['followup_id']}）",
    "report.drafted": lambda p: f"AI 草擬警示帳戶通報（{p['report_id']}）",
    "case_pattern.submitted": lambda p: "回饋 SOP：本案特徵與結果",
    "agent.observed": lambda p: (
        f"AI（{p.get('model') or p['by']}，{p.get('latency_ms') or 0} ms）理解 {p['turn_id']}："
        + ("、".join(p["codes"]) or "沒有新特徵")
        + ("（LLM 失敗，改用規則）" if p.get("fallback") else "")
        + (f"；丟掉 {len(p['dropped'])} 項沒有證據的判斷" if p.get("dropped") else "")
    ),
    "guidance.suggested": lambda p: f"AI 建議下一句（{dict(GOALS).get(p['goal'], p['goal'])}）：{p['text']}",
    "pattern.confirmed": lambda p: f"LLM 確認 {p['code']}：{R.PATTERNS[p['code']][0]}　證據「{p['quote']}」",
    "pattern.retracted": lambda p: f"撤回特徵 {p['code']}（LLM 判斷 {p['turn_id']} 不成立，例如否定句）",
    "agent.shadow": lambda p: f"影子模式：LLM 認為 {p['turn_id']} 有 {'、'.join(p['codes']) or '（沒有）'}",
}


def public_txn(S: State) -> dict:
    return {k: v for k, v in S.txn.items() if k != "ledger"}


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, UTC).isoformat()


def describe(e: dict) -> str:
    fn = EVENT_TEXT.get(e["type"])
    return fn(e["payload"]) if fn else e["type"]


def close_draft(S: State) -> dict:
    """結案表單的預設值（AI 草擬，行員可改）。"""
    if not S.case_id:
        if S.phase == "declined" or not S.declines:
            reason = (
                "客戶未同意錄音，AI 未聆聽。行員依一般流程辦理。"
                if S.phase == "declined"
                else "AI 未提出開案。行員依一般流程辦理。"
            )
        else:
            reason = f"AI 提議開案 {len(S.declines)} 次，行員判斷不開案（理由：{'、'.join(S.declines)}）。"
        return {"outcome": "nc_done", "reason": reason, "follows": []}
    parts = [summary(S)]
    if has(S, "PAYEE_MISMATCH"):
        parts.append("收款人不是客戶所說的家人。")
    if any(t["name"] == "show_customer_case" and t["status"] == "ok" for t in S.tools):
        parts.append("客戶看過相似案例。")
    if S.denial:
        parts.append("客戶致電家人，家人表示不認識收款人。")
    if S.call_result:
        parts.append(
            "行員以櫃台電話撥打 165 並開擴音，"
            + ("專員說明為常見詐騙手法。" if S.call_result == "fraud" else "查無相關通報。")
        )
    tail = {
        "withdraw": "客戶決定今日不辦理，交易已撤回。",
        "hold": "客戶決定先回家與家人討論，交易暫緩。",
        "review": "客戶仍堅持辦理，經主管覆核後" + ("暫緩交易。" if S.review_result == "hold" else "依客戶意願處理。"),
    }
    parts.append(tail.get(S.decision or "", "客戶尚未表達明確決定。"))
    outcome = {"withdraw": "withdrew", "hold": "held", "review": "escalated"}.get(
        S.decision or "", "safe" if S.level <= 1 else "unresolved"
    )
    report = (
        has(S, "PAYEE_MISMATCH")
        or S.call_result == "fraud"
        or (S.txn.get("payee") or {}).get("status") in ("alert", "suspicious")
    )
    return {
        "outcome": outcome,
        "reason": "".join(parts),
        "follows": (["followup"] if S.level >= 2 else []) + ["pattern"] + (["report"] if report else []),
    }


def teller_view(S: State) -> dict:
    pend = pending_tools(S)
    tc = pend[0] if pend else None
    i = instr(S) if S.phase == "sop" else None
    did_recent = None
    if S.last_did and S.turns and S.did.get(S.last_did) in {t["id"] for t in S.turns[-2:]}:
        did_recent = R.TELLER_DID[S.last_did][0]
    return {
        "session_id": S.id,
        "counter": S.counter,
        "channel": S.channel,
        "phase": S.phase,
        "level": S.level,
        "level_label": R.SOP.levels.get(S.level, ""),
        "level_reasons": S.level_reasons,
        "case_id": S.case_id,
        "customer": S.customer,
        "txn": public_txn(S),
        "txn_status": S.txn_status,
        "recording": S.recording,
        "turns": [
            {
                "id": t["id"],
                "sp": t["sp"],
                "who": SPK[t["sp"]],
                "html": R.mark(t["text"], t["sp"], S.evidence.get(t["id"]), t["id"] in S.analyzed),
                "ai": t["id"] in S.analyzed,
                "text": t["text"],
                "t": t["t"],
                "did": R.TELLER_DID[t["did"]][0] if t["did"] else None,
                "ban": t["ban"],
                "source": t["source"],
            }
            for t in S.turns
        ],
        "goals": [{"key": g, "label": n, **S.goals[g]} for g, n in GOALS] if S.goals else [],
        "instr": {**i, "done": did_recent, **_asks_view(S, i)} if i else None,
        "pending_tool": (
            {
                **tc,
                "title": ASK_TOOL[tc["name"]][0],
                "btn": ASK_TOOL[tc["name"]][1],
            }
            if tc
            else None
        ),
        "tools": S.tools,
        "cues": cues(S),
        "status": status(S),
        "summary": summary(S),
        "facts": facts(S),
        "matches": matches(S),
        "patterns": [{"code": c, "label": R.PATTERNS[c][0], "src": R.PATTERNS[c][1]} for c in S.pattern_order],
        "proposal": {**S.proposal, "signals": [s["label"] for s in S.txn.get("signals", [])]},
        "declines": S.declines,
        "push": S.push,
        "call": S.call,
        "call_result": S.call_result,
        "decision_signal": S.decision_signal,
        "decision": S.decision,
        "review": S.review,
        "review_result": S.review_result,
        "notes": S.notes,
        "outcome": S.outcome,
        "outcome_label": R.OUTCOMES.get(S.outcome or ""),
        "close_reason": S.close_reason,
        "close_draft": close_draft(S),
        "done_follows": [R.FOLLOWS[f][1] for f in S.done_follows],
        "events": [{"t": e["t"], "type": e["type"], "text": describe(e)} for e in S.events],
        "started_at": S.started_at,
        "t": S.t,
    }


def customer_view(S: State | None) -> dict:
    if S is None or S.phase in ("none", "closed"):
        return {"screen": "standby", "can_speak": False}
    can_speak = S.phase in ("listening", "sop") and S.recording
    base = {"can_speak": can_speak, "customer_name": S.customer.get("name", "")[:1] + "○○"}
    if S.phase == "consent":
        return {**base, "screen": "consent"}
    if S.push and S.push["state"] == "sent":
        if S.push["kind"] == "case":
            return {**base, "screen": "case", "case": R.case_for_customer(S.push["case_id"])}
        if S.push["kind"] == "compare":
            return {**base, "screen": "compare", "rows": R.COMPARE_ROWS}
        return {**base, "screen": "safety"}
    if S.call == "calling":
        return {**base, "screen": "calling"}
    if S.decision == "withdraw":
        return {**base, "screen": "withdrawn"}
    if S.decision == "hold" or (S.decision == "review" and S.review_result == "hold"):
        return {**base, "screen": "held"}
    return {**base, "screen": "serving"}


def supervisor_view(S: State | None) -> dict:
    if S is None or S.review != "pending":
        return {"pending": False}
    return {
        "pending": True,
        "session_id": S.id,
        "case_id": S.case_id,
        "customer": S.customer,
        "txn": public_txn(S),
        "summary": summary(S),
        "facts": facts(S),
        "decision": S.decision,
        "waiting_tools": [t["name"] for t in S.tools if t["status"] == "waitsup"],
        "turns": [{"who": SPK[t["sp"]], "text": t["text"]} for t in S.turns[-8:]],
    }
