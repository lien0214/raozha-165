"""一次臨櫃服務（session）：事件、狀態、指令、畫面。

設計：
- 每個狀態改變都是一個 event（寫進 events 表）。apply() 是純 reducer，重播 events 就能還原狀態。
- 指令（行員／客戶／主管）經 Session.command() 驗證後產生 events；規則引擎（rules.py）只決定要產生哪些 events。
- teller_view()／customer_view() 從狀態算出兩個畫面需要的資料。
"""

from __future__ import annotations

import copy
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from raozha_agent import Agent, merge
from raozha_common.catalog import AFFECTS, AUDIO_AFFECT, CHANNELS, FAMILY, PURPOSES
from raozha_common.observation import Observation, Turn, TurnContext

from . import rules as R

log = logging.getLogger("raozha.session")

GOALS = [("purpose", "用途"), ("payee", "收款人"), ("verify", "官方查證"), ("decision", "客戶決定")]
GST = {"todo": "未確認", "doubt": "有疑點", "ok": "已確認"}
SPK = {"T": "行員", "C": "客戶", "S": "主管", "X": "165 專員"}

ASK_TOOL = {
    "show_customer_case": ("讓客戶看一則相似案例", "預覽並核准"),
    "show_customer_comparison": ("讓客戶看「您遇到的」對照「真正的檢察官」", "預覽並核准"),
    "read_case_aloud": ("唸一則相似案例給客戶聽", "我唸完了"),
    "dial_165_speaker": ("用櫃台電話撥 165，開擴音陪客戶一起聽", "我撥了，開始記錄"),
    "conference_165": ("邀 165 專員加入這通電話（三方通話）", "邀請 165 加入"),
    "notify_trusted_contact": ("通知客戶登記的指定聯絡人", "核准，送主管"),  # 舊版事件重播用；不再提議
    "dial_family_speaker": ("用櫃台電話撥給客戶登記的家人，開擴音一起確認", "我撥了，開始記錄"),
    "conference_family": ("邀客戶登記的家人加入這通電話（三方通話）", "邀請家人加入"),
}
SLOT_ST = {"todo": "還不知道", "asked": "問了，等客戶回答", "known": "已知道", "skip": "不適用"}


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
    fam_call: dict | None = None  # 正在跟家人通話（行員撥出／轉接）：{relation, name, mode}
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
    evidence_code: dict[str, str] = field(default_factory=dict)  # "turn_id|quote" → 話術特徵代碼（標記旁的標籤）
    analyzed: set[str] = field(default_factory=set)  # LLM 已經理解過的句子
    suggestion: dict | None = None  # LLM 改寫的下一句提問 {goal, text, turn_id}
    level: int = 0  # v2 以前的提問強度（舊的 events 重播用；v3 不再分級）
    level_reasons: list[str] = field(default_factory=list)
    asked: dict[str, str] = field(default_factory=dict)  # v2 以前：已經問過的題目 probe_id → turn_id
    slots: dict[str, dict] = field(default_factory=dict)  # 前半段資訊 slot_id → {st, ev, by, turn_id}
    steps: dict[str, dict] = field(default_factory=dict)  # 後半段處置 step_id → {st: done|skipped, res}
    slot_veto: dict[str, list[str]] = field(default_factory=dict)  # 行員改回「還不知道」時否決的依據句 slot → turn_ids
    affects: list[dict] = field(default_factory=list)  # 客戶情緒 {turn_id, state, by, audio}（只給行員應對提示）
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
                "emotion": p.get("emotion"),  # 聲音情緒（ASR 旁路的 emotion2vec+）：{label, score}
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
            S.evidence_code[f"{p['turn_id']}|{p['quote']}"] = p["code"]
        if p["code"] not in S.patterns:
            S.pattern_order.append(p["code"])
        S.patterns.setdefault(p["code"], []).append(p.get("turn_id"))
    elif k == "care.level":
        S.level, S.level_reasons = p["level"], p["reasons"]
    elif k == "probe.asked":
        S.asked[p["probe"]] = p["turn_id"]
    elif k == "slot.asked":
        S.slots[p["slot"]] = {"st": "asked", "ev": "", "by": "", "turn_id": p["turn_id"]}
    elif k == "slot.known":
        S.slots[p["slot"]] = {"st": "known", "ev": p["ev"], "by": p["by"], "turn_id": p.get("turn_id")}
    elif k == "slot.skipped":
        S.slots[p["slot"]] = {"st": "skip", "ev": p.get("reason", ""), "by": p["by"], "turn_id": None}
    elif k == "slot.reset":
        S.slots.pop(p["slot"], None)
        if p.get("veto"):
            S.slot_veto.setdefault(p["slot"], []).append(p["veto"])
    elif k == "customer.prompt.retracted":
        if S.push:
            S.push["state"] = "read"
    elif k == "call.cancelled":
        S.call = None
    elif k == "affect.detected":
        S.affects.append({"turn_id": p["turn_id"], "state": p["state"], "by": p["by"], "audio": p.get("audio")})
    elif k == "step.done":
        S.steps[p["step"]] = {"st": "done", "res": p.get("res", "")}
        if p["step"] == "family":
            S.fam_call = None
    elif k == "step.skipped":
        S.steps[p["step"]] = {"st": "skipped", "res": p.get("reason", "")}
        if p["step"] == "family":
            S.fam_call = None
    elif k == "family.call.started":
        S.fam_call = {"relation": p["relation"], "name": p["name"], "mode": p.get("mode", "speaker")}
    elif k == "guidance.suggested":
        S.suggestion = {"goal": p["goal"], "text": p["text"], "turn_id": p["turn_id"]}
    elif k == "pattern.confirmed":
        S.evidence.setdefault(p["turn_id"], []).append(p["quote"])
        if p.get("code"):
            S.evidence_code[f"{p['turn_id']}|{p['quote']}"] = p["code"]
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


def similar_turns(S: State) -> list[dict]:
    """對話 RAG：客戶最近一句（太短的回話不算）＋行員前一句，找過去示範對話裡最像的一刻。只給行員看。"""
    if R.CONV_INDEX is None:
        return []
    from raozha_agent.conv_rag import is_backchannel

    ts = S.turns
    for i in range(len(ts) - 1, -1, -1):
        if ts[i]["sp"] == "C" and not is_backchannel(ts[i]["text"]):
            teller = next((t["text"] for t in reversed(ts[:i]) if t["sp"] == "T"), "")
            try:
                return R.CONV_INDEX.search(teller, ts[i]["text"], list(S.pattern_order), k=2)
            except Exception:  # noqa: BLE001 — 參考資訊，壞了不影響服務
                log.exception("similar_turns failed")
                return []
    return []


def payee_relatives(S: State) -> list[dict]:
    """客戶說的家人（依稱謂）在資料庫裡是哪幾位。"""
    rels = [r for r in S.relations if r in FAMILY]
    return [x for x in S.customer.get("relatives", []) if x["relation"] in rels]


AUDIO_MIN_SCORE = 0.7  # 聲音情緒信心低於這個就不算（只看文字）
AFFECT_TTL = 2  # 客戶之後連續幾句沒有情緒訊號，提示就消失


def _clean_emotion(e: dict | None) -> dict | None:
    """ASR 送來的聲音情緒只留 label、score（避免把任意內容寫進事件）。"""
    if not isinstance(e, dict) or not isinstance(e.get("label"), str):
        return None
    try:
        score = round(float(e.get("score", 0)), 3)
    except (TypeError, ValueError):
        return None
    return {"label": e["label"][:20], "score": score}


VOICE_LABEL = {"fear": "害怕", "irritated": "不耐煩或生氣", "sad": "難過"}


def _voice(t: dict) -> str:
    """給 LLM 的聲音情緒：只送夠有把握的負面情緒（組員標註：負面二分精確約 86%，細分 7 類只有約 27%）。"""
    e = t.get("emotion") if t.get("sp") == "C" else None
    state = AUDIO_AFFECT.get((e or {}).get("label", ""))
    if not state or e["score"] < AUDIO_MIN_SCORE:
        return ""
    return f"{VOICE_LABEL.get(state, state)}（{e['score']:.2f}）"


def _tags(S: State, turn_id: str) -> dict[str, str]:
    """逐字稿標記旁的標籤（Annie 介面的「新鮮度標籤」位置）：這個話術在案例庫裡有幾筆。"""
    out = {}
    for q in S.evidence.get(turn_id, []):
        code = S.evidence_code.get(f"{turn_id}|{q}")
        n = R.case_count(code) if code else 0
        if n:
            out[q] = f"案例庫 {n} 筆"
    return out


def current_affect(S: State) -> dict | None:
    """最近的客戶情緒（之後客戶又講了 AFFECT_TTL 句以上都沒有情緒就不算）。"""
    if not S.affects:
        return None
    last = S.affects[-1]
    c_turns = [t["id"] for t in S.turns if t["sp"] == "C"]
    if last["turn_id"] not in c_turns or len(c_turns) - 1 - c_turns.index(last["turn_id"]) >= AFFECT_TTL:
        return None
    return last


def _recipient(text: str, rel: str) -> bool:
    """客戶說的是「錢要給這位家人」嗎？（給／匯給／轉給 我兒子、兒子的帳戶、收款人是我兒子）"""
    r = re.escape(rel)
    return bool(
        re.search(
            rf"(給|匯給|轉給|借給|幫)(我)?(的)?{r}|{r}(的)?(帳戶|戶頭|帳號|要用|需要|急用)|(是|就是)(我)?(的)?{r}", text
        )
    )


def _said_recipient(S: State, skip: set | None = None) -> dict | None:
    """客戶有沒有說錢是給誰的（說了收款人的名字，或「給我兒子」這種說法）。skip：行員否決過的句子。"""
    name = (S.txn.get("payee") or {}).get("name")
    for t in S.turns:
        if t["sp"] != "C" or (skip and t["id"] in skip):
            continue
        if (name and name in t["text"]) or any(_recipient(t["text"], r) for r in S.relations):
            return t
    return None


def _case_script(m: dict) -> str:
    body = m.get("body") or []
    return "。".join([m["title"], *body[:2]])[:220]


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
        self.ai_teller = False  # AI 語音代替行員說話：那一端的話是句庫原句，規則就認得，不必送 LLM（省額度、不排隊）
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
        # 指令要嘛全部成功、要嘛什麼都沒變（E-67）：出錯就換回原本的狀態、丟掉這次的 events
        snap, n_new, n_toast = copy.deepcopy(self.S), len(self.new), len(self.toasts)
        try:
            fn(**args)
        except Exception:
            self.S = snap
            del self.new[n_new:]
            del self.toasts[n_toast:]
            raise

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
        self._need(self.S.channel == "counter", "phone consent is verbal")  # E-31：電話服務要行員念告知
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

    def customer_say(self, text: str, source: str = "typed", emotion: dict | None = None) -> None:
        self._say("C", text, source, emotion)

    def customer_read(self) -> None:
        self._need(self.S.channel == "counter", "no customer screen on phone")
        self._need(bool(self.S.push and self.S.push["state"] == "sent"), "nothing on screen")
        self.emit("customer.acknowledged", "customer", label=self.S.push["label"])  # type: ignore[index]
        self.toast("客戶已閱讀", "customer.acknowledged")
        self._react()

    # ---- 行員：對話
    def teller_say(self, text: str, source: str = "typed") -> None:
        self._say("T", text, source)

    def _say(self, sp: str, text: str, source: str = "typed", emotion: dict | None = None) -> None:
        text = text.strip()
        self._need(bool(text), "empty")
        self._need(self.S.phase in ("listening", "sop"), "not listening")
        self._need(self.S.recording, "recording paused")
        turn_id = f"u{len(self.S.turns) + 1}"
        self._need(source in ("typed", "mic", "phone"), "bad source")
        emo = _clean_emotion(emotion) if sp == "C" else None
        self.emit(
            "transcript.finalized",
            {"C": "customer", "T": "teller", "X": "desk165"}[sp],
            turn_id=turn_id,
            sp=sp,
            text=text,
            source=source,
            **({"emotion": emo} if emo else {}),
        )
        if sp == "X":  # 165 專員說的話：只記進逐字稿，不分析
            return
        ctx = self.turn_context(turn_id)
        self._apply(self.agent.quick(ctx))
        if self.agent.wants_deep and not (sp == "T" and self.ai_teller):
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
            voice=_voice(t),
            goal=instr(S)["goal"] if S.phase == "sop" else None,
        )

    def _apply(self, obs: Observation) -> None:
        S = self.S
        turn_id = obs.turn_id
        t = _turn(S, turn_id)
        by = obs.by
        if t["sp"] == "T":
            self._teller_asked(t)
            for did in obs.teller_did:
                if did not in S.did:
                    self.emit("guidance.done", "ai", did=did, turn_id=turn_id, label=R.TELLER_DID[did][0], by=by)
            if obs.banned and not t["ban"]:
                self.emit("guidance.banned_word", "ai", turn_id=turn_id)
                self.toast("提醒：避免說「詐騙」")
            return
        text = t["text"]
        self._affect(t, obs.affect)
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
            # 只有客戶說「錢是給這位家人」才比對（「我兒子叫我匯」不算：兒子不是收款人）
            if (
                rel in FAMILY
                and payee
                and payee.get("category") != "business"
                and "PAYEE_MISMATCH" not in S.patterns
                and _recipient(text, rel)
            ):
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

    def _affect(self, t: dict, text_state: str | None) -> None:
        """客戶的情緒：說的話（規則／LLM）＋聲音（emotion2vec+，信心夠高才算）。只產生給行員的提示。"""
        S = self.S
        emo = t.get("emotion") or {}
        audio_state = (
            AUDIO_AFFECT.get(emo.get("label", "")) if float(emo.get("score") or 0) >= AUDIO_MIN_SCORE else None
        )
        state = text_state or audio_state
        if not state or any(a["turn_id"] == t["id"] for a in S.affects):
            return
        by = "both" if text_state and audio_state == text_state else "text" if text_state else "audio"
        self.emit("affect.detected", "ai", turn_id=t["id"], state=state, by=by, audio=emo or None)

    def _teller_asked(self, t: dict) -> None:
        """行員問了哪一項資訊：比對 SOP 的說法；或照著畫面「現在做」的那一項發問（不用逐字一樣）。"""
        S = self.S
        if S.phase != "sop":
            return
        matched = [sl.id for sl in applicable_slots(S) if sl.detect and re.search(sl.detect, t["text"])]
        hit = [x for x in matched if slot_st(S, x) == "todo"]
        cur = instr(S)
        if cur.get("slot") and not matched and re.search(QUESTION_RX, t["text"]):
            hit = [cur["slot"]]  # 照著畫面上的那一項問（說法不一樣也算）
        for sid in hit:
            if slot_st(S, sid) == "todo":
                self.emit("slot.asked", "ai", slot=sid, turn_id=t["id"])

    def _fill_slots(self) -> None:
        """資訊有了就打勾：客戶的話出現對應特徵／用途／稱謂；或行員問了、客戶接著回答了。"""
        S = self.S
        for sl in applicable_slots(S):
            if slot_st(S, sl.id) in ("known", "skip"):
                continue
            veto = set(S.slot_veto.get(sl.id, []))  # 行員否決過的依據句（E-06）：要有新的客戶回答才再打勾
            cands: list[tuple[str, str | None]] = []
            for code in sl.fills:
                for tid in S.patterns.get(code, []):
                    if tid:
                        cands.append((R.PATTERNS[code][0] + f"：「{_turn(S, tid)['text'][:40]}」", tid))
            if sl.id == "purpose":
                cands += [(f"客戶說：{p['label']}", p["turn_id"]) for p in S.purposes]
            if sl.id == "payee" and (said := _said_recipient(S, veto)):
                cands.append((f"客戶說：「{said['text'][:40]}」", said["id"]))
            if slot_st(S, sl.id) == "asked":
                asked_at = _turn_index(S, S.slots[sl.id]["turn_id"])
                reply = next((x for x in S.turns[asked_at + 1 :] if x["sp"] == "C" and x["id"] not in veto), None)
                if reply:
                    cands.append((f"客戶回答：「{reply['text'][:40]}」", reply["id"]))
            ev, tid = next(((e, t) for e, t in cands if t not in veto), ("", None))
            if ev:
                self.emit("slot.known", "ai", slot=sl.id, ev=ev, by="AI", turn_id=tid)

    def _react(self) -> None:
        """每次有新事實後：資訊打勾 → 處置步驟收尾 → 提議這一步的工具（一次一個，行員核准）。"""
        S = self.S
        if S.phase != "sop":
            return
        self._fill_slots()
        # 處置步驟：做完了就記下來
        for t in S.tools:
            step = {
                "show_customer_case": "case",
                "show_customer_comparison": "case",
                "read_case_aloud": "case",
                "dial_165_speaker": "call165",
                "conference_165": "call165",
                "dial_family_speaker": "family",
                "conference_family": "family",
            }.get(t["name"])
            if not step or step in S.steps or t.get("auto"):
                continue
            if t["status"] == "rej":
                self.emit("step.skipped", "ai", step=step, reason="行員略過")
            elif (
                step == "case"
                and t["status"] == "ok"
                and (t["name"] == "read_case_aloud" or (S.push and S.push["state"] == "read"))
            ):
                self.emit("step.done", "ai", step="case", res="客戶看過／聽過相似案例")
        if S.call == "done" and "call165" not in S.steps:
            self.emit(
                "step.done", "ai", step="call165", res="常見詐騙手法" if S.call_result == "fraud" else "查無相關通報"
            )
        if S.push and S.push["state"] == "sent":
            return
        if stage(S) != "intervene" or S.call == "calling":
            return
        if self.awaiting:  # hybrid：還在等 LLM 確認的句子 → 先不提議處置（規則可能誤判否定句）
            return
        step = current_step(S)
        if step is None:
            return
        m = matches(S)
        for name in channel_tools(S, step):
            if name == "show_customer_case" and m:
                top = m[0]
                self._propose(
                    name,
                    f"case_id={top['id']}, format=elder_large_text",
                    f"讓客戶看一則特徵相似的案例（符合 {len(top['hit'])}/{top['total']}），由客戶自己比對"
                    + ("；客戶已被預告「銀行會說你被騙」，行員口頭說明可能被排斥" if has(S, "PRE_WARNED") else ""),
                    case_id=top["id"],
                )
                return
            if name == "show_customer_comparison" and has(S, "AUTHORITY_CLAIM"):
                self._propose(name, "template=police_vs_real", "讓客戶逐項比對自己遇到的狀況和真正的檢警做法")
                return
            if name == "read_case_aloud" and m:
                top = m[0]
                self._propose(
                    name,
                    f"case_id={top['id']}",
                    f"電話上客戶看不到螢幕：念這則相似案例的重點給客戶聽（符合 {len(top['hit'])}/{top['total']}）",
                    case_id=top["id"],
                    script=_case_script(top),
                )
                return
            if name in ("dial_family_speaker", "conference_family"):
                fc = family_contact(S) or {}
                who = f"{fc.get('relation', '')} {fc.get('name', '')}（{mask_phone(fc.get('phone', ''))}）"
                why = (
                    f"銀行系統登記的家人：{who}。由行員用櫃台電話撥出並開擴音，客戶不用自己找號碼"
                    if name == "dial_family_speaker"
                    else f"銀行系統登記的家人：{who}。邀家人加入這通電話，客戶不用掛斷（demo 為模擬轉接）"
                )
                if has(S, "SECRECY_REQUEST"):
                    why += "；客戶被交代保密，可能不願意，不要勉強"
                self._propose(name, f"contact={fc.get('relation', '')} {fc.get('name', '')}", why)
                return
            if name in ("dial_165_speaker", "conference_165"):
                why = (
                    "由行員用櫃台電話撥打 165 並開擴音，客戶不用自己找號碼、按按鍵"
                    if name == "dial_165_speaker"
                    else "電話上請 165 專員一起加入通話說明；客戶不用掛斷、也不用自己撥號"
                )
                self._propose(name, "line=165", why + ("；客戶說不太會用手機" if S.want165 else ""))
                return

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

    # ---- 行員：修正資訊、處置步驟
    def teller_slot(self, slot: str, st: str) -> None:
        """行員修正某一項資訊：known 已知道／skip 不適用／todo 改回還不知道。"""
        S = self.S
        self._need(S.phase == "sop" and any(sl.id == slot for sl in applicable_slots(S)), "bad slot")
        self._need(st in ("known", "skip", "todo"), "bad state")
        if st == "known":
            self.emit("slot.known", "teller", slot=slot, ev="行員確認已問清楚", by="teller")
        elif st == "skip":
            self.emit("slot.skipped", "teller", slot=slot, reason="行員判斷不適用", by="teller")
        else:
            veto = S.slots.get(slot, {}).get("turn_id")
            self.emit("slot.reset", "teller", slot=slot, **({"veto": veto} if veto else {}))
        self._react()

    def teller_skip_rest(self) -> None:
        """行員判斷資訊已經夠了：剩下的項目記為「不適用」，進到研判。"""
        S = self.S
        rest = remaining_slots(S)
        self._need(S.phase == "sop" and bool(rest), "nothing left")
        for sl in rest:
            self.emit("slot.skipped", "teller", slot=sl.id, reason="行員判斷資訊已足夠", by="teller")
        self._react()

    def teller_step(self, step: str, result: str) -> None:
        """處置步驟的結果。family：denied 家人不知情／confirmed 家人知道這件事／declined 客戶不願意；其他步驟：skip。"""
        S = self.S
        self._need(S.phase == "sop" and any(x.id == step for x in R.SOP.steps) and step not in S.steps, "bad step")
        if step == "family" and result in ("denied", "confirmed"):
            if result == "denied" and not S.denial:
                self.emit("family.denied", "teller", turn_id=None, by="teller")
            self.emit(
                "step.done", "teller", step="family", res="家人表示不知情" if result == "denied" else "家人知道這件事"
            )
        elif result in ("declined", "skip", "unreachable"):
            reason = {"declined": "客戶不願意讓家人知道", "unreachable": "家人沒有接", "skip": "行員略過"}[result]
            self.emit("step.skipped", "teller", step=step, reason=reason)
        else:
            raise CommandError("bad result")
        # 這一步已經有結果：還沒按的提議（例如撥給家人）跟著失效
        STEP_TOOLS = {
            "family": ("dial_family_speaker", "conference_family"),
            "call165": ("dial_165_speaker", "conference_165"),
        }
        for t in pending_tools(S):
            if t["name"] in STEP_TOOLS.get(step, ()):
                self.emit("tool.rejected", "teller", tool_id=t["id"])
        self._react()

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
        elif name == "read_case_aloud":
            self.emit("tool.approved", "teller", tool_id=tool_id, res="行員已在電話上念給客戶聽")
        elif name == "dial_165_speaker":
            self.emit("tool.approved", "teller", tool_id=tool_id, res="行員以櫃台電話撥出 165（系統記錄撥打時間）")
            self.emit("call.started", "teller", line="165", dialed_by="teller")
            self.toast("已記錄：撥打 165", "call.started")
        elif name == "conference_165":
            self.emit("tool.approved", "teller", tool_id=tool_id, res="已邀請 165 專員加入通話（模擬席位）")
            self.emit("call.started", "teller", line="165", dialed_by="teller", mode="conference")
            self.toast("已邀請 165 專員加入通話", "call.started")
        elif name in ("dial_family_speaker", "conference_family"):
            fc = family_contact(S) or {}
            conf = name == "conference_family"
            self.emit(
                "tool.approved",
                "teller",
                tool_id=tool_id,
                res="已邀請家人加入通話（模擬轉接）" if conf else "行員以櫃台電話撥給家人（系統記錄撥打時間）",
            )
            self.emit(
                "family.call.started",
                "teller",
                relation=fc.get("relation", ""),
                name=fc.get("name", ""),
                mode="conference" if conf else "speaker",
            )
            self.toast("已邀請家人加入通話" if conf else "已記錄：撥給家人", "family.call.started")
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
        self._need(self.S.channel == "counter", "電話服務沒有客戶螢幕")  # E-10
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

    def teller_retract_push(self) -> None:
        """客戶一直沒按「我看完了」（或螢幕斷線）：行員確認看完或已口頭說明，收回畫面（E-11）。"""
        self._need(bool(self.S.push and self.S.push["state"] == "sent"), "nothing on screen")
        self.emit("customer.prompt.retracted", "teller", label=self.S.push["label"])  # type: ignore[index]
        self.toast("已收回客戶畫面", "customer.prompt.retracted")
        self._react()

    def teller_cancel_165(self) -> None:
        """165 沒接通、席位沒人接、專員已離開：取消這一步，回到客戶決定（E-50～52）。"""
        self._need(self.S.call == "calling", "no 165 call")
        self.emit("call.cancelled", "teller", line="165")
        for t in self.S.tools:
            if t["name"] in ("dial_165_speaker", "conference_165") and "call165" not in self.S.steps:
                self.emit("step.skipped", "teller", step="call165", reason="165 沒有接通")
                break
        self._react()

    def teller_push_safety(self, speak: bool = False) -> None:
        self._need(self.S.channel == "counter", "電話服務沒有客戶螢幕")  # E-10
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

    # ---- 165 專員（模擬席位；電話三方通話）
    def desk_say(self, text: str, source: str = "phone") -> None:
        self._say("X", text, source)

    def desk_call_result(self, result: str) -> None:
        self._need(self.S.call == "calling" and result in ("fraud", "clear"), "no call")
        self.emit("call.result", "desk165", result=result)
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
            if S.review == "done":  # 主管已經先覆核過（E-16）：直接照主管的決定處理交易
                ok = S.review_result == "proceed"
                self._settle(
                    "posted" if ok else "held", "supervisor", "主管覆核後依客戶意願辦理" if ok else "主管覆核暫緩"
                )
                return
            if not S.review:
                self._exec("draft_review_packet", f"case={S.case_id}", "已整理覆核摘要", by="ai")
                self.emit("review.requested", "teller", reason="客戶仍要辦理")
            self.toast("已請求主管覆核", "review.requested")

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
        if S.channel == "phone":
            allowed.add("no_answer")  # 電話沒接通／中途斷線（E-33、E-38）
        self._need(outcome in allowed, "bad outcome")
        self._need(S.review != "pending", "主管覆核中，等主管回覆再結案")  # E-03
        self._need(not (doubts(S) and outcome in ("safe", "nc_done")), "有疑點：不能選安全結案或照常完成")  # E-02
        self._need(not (S.txn.get("ref") and outcome == "nc_done"), "手機銀行暫停的轉帳：不能照常完成")  # E-38
        follows = [f for f in (follows or []) if f in R.FOLLOWS] if S.case_id else []
        if S.txn_status == "pending":  # 還沒有人決定交易：依結案結果
            status = {"nc_done": "posted", "safe": "posted", "withdrew": "cancelled"}.get(
                outcome, "held"
            )  # no_answer → 暫緩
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
            outcome in ("withdrew", "held", "escalated") or (outcome == "unresolved" and doubts(S))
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


# ---------------------------------------------------------------- v3：先問清楚，再研判，有疑點才處置（不分級）
# 設計：docs/50-architecture/guided-care.md

SOFT = {"URGENCY", "COVER_STORY", "FAMILY_EMERGENCY"}
QUESTION_RX = r"[？?]|嗎|呢|請問|想問|確認一下|跟您確認|方便說"


def applicable_slots(S: State) -> list:
    """這一筆要問的資訊（依交易類型、客戶說的用途）。"""
    purposes = {p["key"] for p in S.purposes}
    payee = S.txn.get("payee")
    out = []
    for sl in R.SOP.slots:
        if sl.txn and S.txn.get("type") not in sl.txn:
            continue
        if sl.purposes and not (purposes & set(sl.purposes)):
            continue
        if sl.id == "payee" and not payee:
            continue
        out.append(sl)
    return out


def slot_st(S: State, slot_id: str) -> str:
    return S.slots.get(slot_id, {}).get("st", "todo")


def remaining_slots(S: State) -> list:
    return [sl for sl in applicable_slots(S) if slot_st(S, sl.id) in ("todo", "asked")]


def slot_ask(S: State, sl) -> str:
    return sl.ask_phone if S.channel == "phone" and sl.ask_phone else sl.ask


def doubts(S: State) -> list[str]:
    """研判：目前有哪些疑點（給行員看的說明）。只有交易條件（首次往來、金額偏高）不算疑點。"""
    out = []
    payee = S.txn.get("payee") or {}
    if has(S, "MULE_SIGNALS"):
        out.append("收款帳戶已列" + ("警示帳戶" if payee.get("status") == "alert" else "疑似人頭"))
    for c in S.pattern_order:
        if R.PATTERNS[c][1] in R.TRIGGER_SRC and (
            c in R.PROPOSE_ON or c in SOFT or R.PATTERNS[c][1] in ("行員觀察", "App 行為")
        ):
            out.append(R.PATTERNS[c][0])
    if S.denial:
        out.append("家人表示不知情")
    if S.call_result == "fraud":
        out.append("165 說明是常見詐騙手法")
    return out


def channel_tools(S: State, step) -> list[str]:
    allowed = CHANNELS.get(S.channel, CHANNELS["counter"])["tools"]
    return [t for t in step.tools.get(S.channel, []) if t in allowed]


def family_contact(S: State) -> dict | None:
    """銀行系統登記的家人：指定聯絡人優先，否則第一位有電話的親屬。"""
    dc = S.customer.get("designated")
    if dc:
        return dc
    return next((r for r in S.customer.get("relatives", []) if r.get("phone")), None)


def mask_phone(p: str) -> str:
    d = "".join(c for c in (p or "") if c.isdigit())
    return f"{d[:4]}-***-{d[-3:]}" if len(d) >= 7 else "—"


def step_available(S: State, step) -> bool:
    """這一步現在做得到嗎（做不到就直接往下一步，不顯示）。"""
    if step.id == "case":
        return bool(matches(S)) or (has(S, "AUTHORITY_CLAIM") and S.channel == "counter")
    if step.id == "family":
        return family_contact(S) is not None
    return True


def current_step(S: State):
    for st in R.SOP.steps:
        if st.id in S.steps or not step_available(S, st):
            continue
        return st
    return None


def stage(S: State) -> str:
    """gather 問清楚 → intervene 有疑點的處置 → decide 客戶決定。"""
    if S.phase != "sop":
        return "none"
    if S.decision or S.decision_signal in ("withdraw", "hold"):
        return "decide"
    if remaining_slots(S):
        return "gather"
    if doubts(S) and current_step(S):
        return "intervene"
    return "decide"


def instr(S: State) -> dict:
    """「現在做」：先把資訊問完；問完了，有疑點就依序處置，沒有就交給客戶決定。"""
    if S.call == "calling":
        title = (
            "165 專員在線上：讓專員說明，聽完記下結果" if S.channel == "phone" else "陪客戶聽 165 說明，聽完記下結果"
        )
        return {"stage": "intervene", "goal": "call165", "title": title, "mode": "call"}
    st = stage(S)
    if st == "decide":
        title = (
            "資訊都問完了，沒有發現疑點：依客戶意願辦理"
            if not doubts(S) and not S.decision_signal
            else "依客戶的決定處理這筆交易"
        )
        return {"stage": "decide", "goal": "decision", "title": title, "mode": "decide"}
    if st == "gather":
        sl = remaining_slots(S)[0]
        out = {"stage": "gather", "goal": sl.id, "slot": sl.id, "title": slot_ask(S, sl), "mode": "do"}
        if S.decision_signal == "insist" and "reassure" not in S.did:
            out["note"] = R.SOP.reassure  # 客戶想直接辦：先說明是例行流程，再繼續問
        return out
    step = current_step(S)
    if step is None:  # stage() 已確認有下一步；保險起見
        return {"stage": "decide", "goal": "decision", "title": "依客戶的決定處理這筆交易", "mode": "decide"}
    return {
        "stage": "intervene",
        "goal": step.id,
        "step": step.id,
        "title": (
            f"{S.fam_call['relation']}在線上：請客戶跟家人確認，聽完記下結果"
            if step.id == "family" and S.fam_call
            else step.ask.get(S.channel) or step.label
        ),
        "mode": "step",
        "optional": step.optional,
        "why": doubts(S)[:3],
    }


def asks(S: State) -> list[str]:
    for code in reversed(S.pattern_order):
        if code in R.ASKS:
            return R.ASKS[code]
    return []


def _asks_view(S: State, i: dict) -> dict:
    if i["mode"] != "do":
        return {"asks": [], "suggested": None}
    base = [slot_ask(S, sl) for sl in remaining_slots(S)[1:3]] + asks(S)
    sug = S.suggestion["text"] if S.suggestion and S.suggestion["goal"] == i["goal"] else None
    return {
        "asks": ([sug] if sug else []) + [a for a in base if a != sug and a != i.get("title")][:2],
        "suggested": sug,
    }


def cues(S: State) -> list[dict]:
    out = []
    a = current_affect(S)
    if a and a["state"] in R.SOP.affects:
        spec = R.SOP.affects[a["state"]]
        src = {"text": "依客戶說的話", "audio": "依聲音・僅供參考", "both": "依說的話與聲音"}[a["by"]]
        affect_cue = {
            "key": f"AFFECT_{a['state'].upper()}",
            "cls": "care",
            "tag": "語氣",
            "text": spec.cue,
            "say": spec.say,
            "src": src,
        }
    else:
        affect_cue = None
    for code in S.pattern_order:
        if code in R.CUES and R.PATTERNS[code][1] in R.TRIGGER_SRC:
            cls, tag, text = R.CUES[code]
            out.append({"key": code, "cls": cls, "tag": tag, "text": text})
    if S.banned:
        cls, tag, text = R.CUES["BANNED"]
        out.append({"key": "BANNED", "cls": cls, "tag": tag, "text": text})
    out = list(reversed(out))
    return ([affect_cue] if affect_cue else []) + out  # 情緒提示放最上面（當下最需要處理）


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
        d = doubts(S)
        if d:
            return ["warn", f"有疑點：{'、'.join(d[:2])}"]
        rest = remaining_slots(S)
        if rest:
            n = len(applicable_slots(S))
            return ["muted", f"問清楚中（{n - len(rest)}/{n}）・目前沒有疑點"]
        return ["ok", "資訊都問完了，沒有發現疑點"]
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
        f"開始{CHANNELS.get(p.get('channel', 'counter'), CHANNELS['counter'])['label']}服務：{p['customer']['name']}，{'匯款' if p['txn']['type'] == 'transfer' else '領現'} {money(p['txn']['amount'])}"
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
    "affect.detected": lambda p: (
        f"客戶情緒：{AFFECTS.get(p['state'], p['state'])}（"
        + {"text": "說的話", "audio": "聲音", "both": "說的話＋聲音"}[p["by"]]
        + (f"，聲音 {p['audio']['label']} {p['audio']['score']}" if p.get("audio") else "")
        + "）"
    ),
    "slot.asked": lambda p: f"行員問了：{_slot_label(p['slot'])}",
    "slot.known": lambda p: f"{'行員' if p['by'] == 'teller' else 'AI'}記下「{_slot_label(p['slot'])}」：{p['ev']}",
    "slot.skipped": lambda p: f"「{_slot_label(p['slot'])}」不適用（{p.get('reason', '')}）",
    "slot.reset": lambda p: f"行員把「{_slot_label(p['slot'])}」改回還不知道",
    "step.done": lambda p: f"處置「{_step_label(p['step'])}」：{p.get('res', '')}",
    "step.skipped": lambda p: f"略過「{_step_label(p['step'])}」：{p.get('reason', '')}",
    "care.level": lambda p: f"提問強度 → L{p['level']}「{p.get('label', '')}」：{'、'.join(p['reasons'])}",
    "probe.asked": lambda p: f"行員問了：{p['probe']}",
    "customer.prompt.created": lambda p: f"客戶螢幕顯示：{p['label']}",
    "customer.acknowledged": lambda p: f"客戶看完 {p['label']}",
    "call.started": lambda p: (
        "邀請 165 專員加入電話（三方通話）" if p.get("mode") == "conference" else "櫃台電話撥打 165（擴音）"
    ),
    "family.call.started": lambda p: (
        f"邀請家人（{p['relation']}）加入電話（模擬轉接）"
        if p.get("mode") == "conference"
        else f"櫃台電話撥給家人（{p['relation']}，擴音）"
    ),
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
    "guidance.suggested": lambda p: f"AI 建議下一句（{_slot_label(p['goal'])}）：{p['text']}",
    "pattern.confirmed": lambda p: f"LLM 確認 {p['code']}：{R.PATTERNS[p['code']][0]}　證據「{p['quote']}」",
    "pattern.retracted": lambda p: f"撤回特徵 {p['code']}（LLM 判斷 {p['turn_id']} 不成立，例如否定句）",
    "agent.shadow": lambda p: f"影子模式：LLM 認為 {p['turn_id']} 有 {'、'.join(p['codes']) or '（沒有）'}",
}


def _slot_label(sid: str) -> str:
    return next((x.label for x in R.SOP.slots if x.id == sid), sid)


def _step_label(sid: str) -> str:
    return next((x.label for x in R.SOP.steps if x.id == sid), sid)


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
        if S.channel == "phone" and S.phase == "consent":  # 還沒接通就要結束（E-38）
            return {"outcome": "no_answer", "reason": "電話未接通，交易暫緩，待回撥。", "follows": []}
        risky = bool(S.txn.get("ref")) or bool(doubts(S))  # 手機銀行暫停的轉帳、或有疑點：不能預設照常完成
        return {"outcome": "nc_hold" if risky else "nc_done", "reason": reason, "follows": []}
    parts = [summary(S)]
    if has(S, "PAYEE_MISMATCH"):
        parts.append("收款人不是客戶所說的家人。")
    if any(t["name"] == "show_customer_case" and t["status"] == "ok" for t in S.tools):
        parts.append("客戶看過相似案例。")
    if S.denial:
        parts.append("客戶致電家人，家人表示不認識收款人。")
    if S.steps.get("family", {}).get("st") == "skipped":
        parts.append(f"未聯絡家人（{S.steps['family']['res']}）。")
    if S.call_result:
        parts.append(
            ("165 專員加入電話說明，" if S.channel == "phone" else "行員以櫃台電話撥打 165 並開擴音，")
            + ("專員說明為常見詐騙手法。" if S.call_result == "fraud" else "查無相關通報。")
        )
    tail = {
        "withdraw": "客戶決定今日不辦理，交易已撤回。",
        "hold": "客戶決定先回家與家人討論，交易暫緩。",
        "review": "客戶仍堅持辦理，經主管覆核後" + ("暫緩交易。" if S.review_result == "hold" else "依客戶意願處理。"),
    }
    parts.append(tail.get(S.decision or "", "客戶尚未表達明確決定。"))
    outcome = {"withdraw": "withdrew", "hold": "held", "review": "escalated"}.get(
        S.decision or "", "unresolved" if doubts(S) else "safe"
    )
    report = (
        has(S, "PAYEE_MISMATCH")
        or S.call_result == "fraud"
        or (S.txn.get("payee") or {}).get("status") in ("alert", "suspicious")
    )
    return {
        "outcome": outcome,
        "reason": "".join(parts),
        "follows": (["followup"] if doubts(S) else []) + ["pattern"] + (["report"] if report else []),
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
        "stage": stage(S),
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
                "html": R.mark(t["text"], t["sp"], S.evidence.get(t["id"]), t["id"] in S.analyzed, _tags(S, t["id"])),
                "ai": t["id"] in S.analyzed,
                "text": t["text"],
                "t": t["t"],
                "did": R.TELLER_DID[t["did"]][0] if t["did"] else None,
                "ban": t["ban"],
                "source": t["source"],
                "emotion": t.get("emotion"),
            }
            for t in S.turns
        ],
        "slots": [
            {
                "id": sl.id,
                "label": sl.label,
                "ask": slot_ask(S, sl),
                "st": slot_st(S, sl.id),
                "ev": S.slots.get(sl.id, {}).get("ev", ""),
                "by": S.slots.get(sl.id, {}).get("by", ""),
            }
            for sl in applicable_slots(S)
        ]
        if S.phase == "sop"
        else [],
        "steps": [
            {
                "id": st.id,
                "label": st.label,
                "optional": st.optional,
                "st": S.steps.get(st.id, {}).get("st") or ("na" if not step_available(S, st) else "todo"),
                "res": S.steps.get(st.id, {}).get("res", ""),
            }
            for st in R.SOP.steps
        ]
        if S.phase == "sop"
        else [],
        "doubts": doubts(S),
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
        "similar_turns": similar_turns(S),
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
    if S.channel == "phone":  # 電話服務：客戶不在櫃台，櫃台螢幕維持待機（E-31）
        return {"screen": "standby", "can_speak": can_speak}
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
    if S.fam_call:
        return {**base, "screen": "family_call", "relation": S.fam_call["relation"]}
    if S.decision == "withdraw":
        return {**base, "screen": "withdrawn"}
    if S.decision == "hold" or (S.decision == "review" and S.review_result == "hold"):
        return {**base, "screen": "held"}
    return {**base, "screen": "serving"}


def supervisor_view(S: State | None) -> dict:
    if S is None or S.review != "pending" or S.phase == "closed":  # E-58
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
