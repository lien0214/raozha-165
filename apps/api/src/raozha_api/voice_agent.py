"""第三層：AI 語音關懷 agent（電話通路）。設計見 docs/50-architecture/voice-agent.md、voice-bank.md。

AI 扮演通話裡「行員」那一端：
- 說話：只從句庫（raozha_common.voice.bank）選句、播預錄音檔；說的話同時當成行員發言記進逐字稿，
  所以 SOP 引擎照常知道「哪一項已經問過」、客戶接著回答就打勾。
- 聽：客戶的聲音照原本的路徑走 ASR → session（規則／LLM 理解）。
- 決定下一句：照 session 的「現在做」（instr）走，AI 不自己發明流程；AI 只能讓交易更安全（撤回、轉真人），不能放行。

這個檔案分兩部分：Planner（純邏輯：狀態 → 要說的句子＋要下的指令，可以單元測試）與 VoiceAgent（接通話與音訊）。
"""

from __future__ import annotations

import array
import asyncio
import copy
import logging
import re
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path

from raozha_common.voice import bank

from . import session as SS

log = logging.getLogger("raozha.voice_agent")

LINES = {ln.id: ln.zh for ln in bank.load()}

# SOP slot → 句庫的提問前綴
ASK = {
    "purpose": "ask.purpose",
    "payee": "ask.payee",
    "cash_to_whom": "ask.cash",
    "who_told": "ask.who",
    "house_detail": "ask.house",
    "renovation_detail": "ask.reno",
    "invest_detail": "ask.invest",
    "loan_detail": "ask.loan",
    "deadline": "ask.deadline",
    "secrecy": "ask.secret",
    "on_call": "ask.oncall",
}
# 話術特徵 → 疑點回應（第一句是中性資訊）
SIGNAL = {
    "SAFE_ACCOUNT": "signal.safe",
    "AUTHORITY_CLAIM": "signal.authority",
    "SECRECY_REQUEST": "signal.secret",
    "PRE_WARNED": "signal.prewarned",
    "URGENCY": "signal.urgency",
    "CASH_HANDOVER": "signal.cash",
    "NEW_PHONE": "signal.newphone",
    "ONLINE_ONLY": "signal.online",
    "HIGH_RETURN": "signal.return",
    "FAMILY_EMERGENCY": "signal.family",
    "ON_CALL": "signal.oncall",
}
# 案例庫的詐騙類型 → 句庫的案例
CASE = {
    "假冒檢警": "case.authority",
    "假投資": "case.invest",
    "假親友借錢": "case.family",
    "假冒親友": "case.family",
    "假交友": "case.romance",
    "假網購": "case.shop",
    "解除分期": "case.shop",
}
AFFECT = {"fear", "irritated", "sad", "confused", "angry"}
YES = re.compile(r"好|可以|同意|對|是|嗯|沒問題|OK|ok|行")
NO = re.compile(r"不要|不行|不同意|不用|不好|不是|沒有")
ACKS = ["ack.noted.2", "ack.ok.3", "ack.noted.1", "ack.ok.4", "ack.noted.4", "ack.ok.5"]
# 客戶自己說不辦了（不管問到哪裡，都先複述確認）
WITHDRAW = re.compile(r"不要轉|不轉了|不匯了|不要匯|取消|先不要|不辦了|算了")


def yes_no(text: str) -> bool | None:
    t = text.strip()
    if NO.search(t):
        return False
    if YES.search(t):
        return True
    return None


@dataclass
class Plan:
    lines: list[str] = field(default_factory=list)
    cmds: list[tuple[str, str, dict]] = field(default_factory=list)  # (role, name, args)
    hangup: bool = False


@dataclass
class Planner:
    """一通 AI 電話的「記憶」：說過哪些句子、問過幾次、等客戶確認什麼。"""

    used: set[str] = field(default_factory=set)
    seen_patterns: set[str] = field(default_factory=set)
    seen_affects: set[str] = field(default_factory=set)
    asked: dict[str, int] = field(default_factory=dict)
    case_told: bool = False
    awaiting: str | None = None  # consent／cancel_confirm
    acks: int = 0
    max_slots: int = 0  # demo 模式：AI 問完幾項資訊就進到案例說明（0 = 照 SOP 全部問完）

    def _pick(self, prefix: str) -> str | None:
        """同一個前綴的句子依序用，用過的跳過；都用過就回第一句。"""
        ids = [i for i in LINES if i.startswith(prefix + ".") or i == prefix]
        return next((i for i in ids if i not in self.used), ids[0] if ids else None)

    def _say(self, p: Plan, *ids: str | None) -> None:
        for i in ids:
            if i and i in LINES:
                p.lines.append(i)
                self.used.add(i)

    # ---- 開場（還沒同意錄音）
    def opening(self) -> Plan:
        p = Plan()
        # 開場第一句就說了是 AI 助理；告知錄音、可以隨時轉真人（open.record.3 在客戶不同意時說）
        self._say(p, "open.greet.1", "open.why.1", "open.record.1", "open.record.2")
        self.awaiting = "consent"
        return p

    def consent_reply(self, text: str) -> Plan:
        p = Plan()
        yn = yes_no(text)
        if yn is None:
            self._say(p, "repair.yesno.1")
            return p
        self.awaiting = None
        p.cmds.append(("teller", "verbal_consent", {"yes": yn}))
        if yn:
            self._say(p, "open.consent.yes")
        else:
            self._say(p, "open.record.3", "step.handoff.go.1")
            p.hangup = True
        return p

    def first_question(self, S: SS.State) -> Plan:
        """同意錄音之後：直接問第一題（不用等客戶先開口）。"""
        p = Plan()
        if S.phase == "sop":
            self._advance(S, p)
        return p

    # ---- 同意之後：每次客戶說完一句
    def next(self, S: SS.State, last_text: str) -> Plan:
        p = Plan()
        if S.phase != "sop":
            return p
        if self.awaiting == "cancel_confirm":
            yn = yes_no(last_text)
            if yn is None:
                self._say(p, "repair.yesno.1")
                return p
            self.awaiting = None
            if yn:
                return self._withdraw(p)
            self._say(p, "ack.ok.7", "close.decide.3", "step.hold.1")
            p.cmds.append(("teller", "decide", {"decision": "hold"}))
            return self._close(p, "held", "客戶在 AI 電話中決定先不辦，回家與家人討論")
        if WITHDRAW.search(last_text) and not S.decision:
            self._say(p, "ack.ok.1", "step.cancel.confirm.1")
            self.awaiting = "cancel_confirm"
            return p
        self._react(S, p)
        self._advance(S, p)
        return p

    def _react(self, S: SS.State, p: Plan) -> None:
        """先回應客戶剛說的：語氣 → 新出現的疑點 → 一般回應（一次只回一句，長輩一次聽不了太多）。"""
        aff = SS.current_affect(S)
        kind = (aff or {}).get("state")
        if kind in AFFECT and kind not in self.seen_affects:
            self.seen_affects.add(kind)
            self._say(p, self._pick(f"affect.{kind}"))
            return
        new = [c for c in S.pattern_order if c not in self.seen_patterns]
        self.seen_patterns.update(S.pattern_order)
        sig = next((SIGNAL[c] for c in SIGNAL if c in new), None)  # 依 SIGNAL 的順序：最關鍵的先回
        if sig:
            self._say(p, "ack.noted.1" if "ack.noted.1" not in self.used else None, f"{sig}.1")
            return
        self._say(p, ACKS[self.acks % len(ACKS)])
        self.acks += 1

    def _advance(self, S: SS.State, p: Plan) -> None:
        i = SS.instr(S)
        if i["stage"] == "gather" and self.max_slots and len(self.asked) >= self.max_slots:
            p.cmds.append(("teller", "skip_rest", {}))  # demo：其餘資訊記為不適用（行員畫面看得到）
            return self._advance_after_skip(S, p)
        if i["stage"] == "gather":
            slot = i["slot"]
            n = self.asked.get(slot, 0)
            if n >= 2:  # 問了兩次還是不知道：記為不適用，往下
                p.cmds.append(("teller", "slot", {"slot": slot, "st": "skip"}))
                self.asked[slot] = 0
                return
            self.asked[slot] = n + 1
            prefix = ASK.get(slot)
            self._say(p, f"{prefix}.{n + 1}" if prefix else None)
            return
        if i["stage"] == "intervene":
            step = i["step"]
            if step == "case" and not self.case_told:
                self.case_told = True
                base = CASE.get(SS._scam_type(S), "case.authority")
                self._say(
                    p,
                    "step.case.offer.1",
                    f"{base}.intro",
                    f"{base}.1",
                    f"{base}.2",
                    f"{base}.3",
                    f"{base}.lesson",
                    "step.case.ask.1",
                )
                tool = next((t for t in SS.pending_tools(S) if t["name"] == "read_case_aloud"), None)
                p.cmds.append(
                    ("teller", "approve_tool", {"tool_id": tool["id"]})
                    if tool
                    else ("teller", "step", {"step": "case", "result": "skip"})
                )
                return
            # 問家人、165：AI 不代撥。先記為略過，請客戶決定（客戶要的話轉行員處理）
            p.cmds.append(("teller", "step", {"step": step, "result": "skip"}))
            self._say(p, "close.decide.2")
            return
        # decide
        if S.decision_signal == "withdraw":
            self._say(p, "step.cancel.confirm.1")
            self.awaiting = "cancel_confirm"
        elif S.decision_signal == "hold":
            self._say(p, "close.keep.1")
            p.cmds.append(("teller", "decide", {"decision": "hold"}))
            self._close(p, "held", "客戶在 AI 電話中決定先不辦")
        elif S.decision_signal == "insist" or not SS.doubts(S):
            # AI 不能放行：交給行員
            self._say(p, "normal.ok.1" if not SS.doubts(S) else "obj.ok.2", "normal.handoff.1", "close.thanks.4")
            p.hangup = True
        else:
            self._say(p, "close.decide.1")

    def _advance_after_skip(self, S: SS.State, p: Plan) -> None:
        """skip_rest 還沒套用到 S：先在副本上套用，再決定下一句。"""
        s2 = SS.Session(copy.deepcopy(S))
        try:
            s2.command("teller", "skip_rest", {})
        except SS.CommandError:
            return
        self._advance(s2.S, p)

    def _withdraw(self, p: Plan) -> Plan:
        p.cmds.append(("teller", "decide", {"decision": "withdraw"}))
        self._say(p, "close.summary.cancel", "close.tips.1", "close.tips.2", "close.thanks.1")
        return self._close(p, "withdrew", "客戶在 AI 電話中決定撤回轉帳")

    def _close(self, p: Plan, outcome: str, reason: str) -> Plan:
        p.cmds.append(("teller", "close", {"outcome": outcome, "reason": reason, "follows": ["followup"]}))
        p.hangup = True
        return p


# ------------------------------------------------------------------ 音訊（預錄句庫）


class VoiceBankAudio:
    """句庫音檔：<dir>/<line_id>.wav（16 kHz mono PCM16）。開機時全部讀進記憶體。"""

    def __init__(self, root: str | Path) -> None:
        self.root = Path(root)
        self.pcm: dict[str, bytes] = {}
        if self.root.is_dir():
            for f in self.root.glob("*.wav"):
                with wave.open(str(f)) as w:
                    if w.getframerate() == 16000 and w.getnchannels() == 1 and w.getsampwidth() == 2:
                        self.pcm[f.stem] = w.readframes(w.getnframes())
        log.info("voice bank: %d clips from %s", len(self.pcm), self.root)

    def get(self, line_id: str) -> bytes:
        return self.pcm.get(line_id, b"")


FRAME = 640  # 20 ms
GAP = b"\x00" * (16000 * 2 * 3 // 10)  # 句子之間 0.3 秒


class VoiceAgent:
    """一通 AI 電話：開場 → 等客戶回答 → 依 Planner 說話、下指令。"""

    def __init__(self, hub, calls, call, audio: VoiceBankAudio) -> None:
        self.hub, self.calls, self.call, self.audio = hub, calls, call, audio
        from .config import settings

        self.plan = Planner(max_slots=settings.agent_demo_slots)
        self.speaking = False
        self.lock = asyncio.Lock()
        self.task: asyncio.Task | None = None
        self.nudge: asyncio.Task | None = None  # 客戶太久沒回應 → 請他再說一次
        self.nudges = 0
        self.last_voice = 0.0  # 客戶最後一次有聲音（monotonic 秒）

    @property
    def code(self) -> str:
        return self.call.code

    def state(self) -> SS.State | None:
        c = self.hub.counters.get(self.code)
        return c.session.S if c and c.session else None

    async def start(self) -> None:
        await self._run(self.plan.opening())

    async def heard_before_consent(self, text: str) -> None:
        """同意錄音之前：只用來聽「好／不要」（不記錄、不進逐字稿）。"""
        if self.plan.awaiting == "consent" and not self.speaking:
            await self._run(self.plan.consent_reply(text))
            S = self.state()
            if S is not None and S.phase == "sop" and self.call.state == "connected":
                await self._run(self.plan.first_question(S))

    async def customer_turn(self, text: str) -> None:
        S = self.state()
        if S is None or self.speaking:
            return
        self._cancel_nudge()
        self.nudges = 0
        await asyncio.sleep(0.3)  # 等同一輪的規則理解、自動打勾都做完
        S = self.state()
        if S is not None:
            await self._run(self.plan.next(S, text))

    async def _run(self, p: Plan) -> None:
        async with self.lock:
            for role, name, args in p.cmds:
                if name == "close":
                    continue  # 結案放在說完話之後
                try:
                    await self.hub.command(self.code, role, name, args)
                except SS.CommandError as e:
                    log.info("agent command %s failed: %s", name, e)
            await self._speak(p.lines)
            for role, name, args in p.cmds:
                if name == "close":
                    try:
                        await self.hub.command(self.code, role, name, args)
                    except SS.CommandError as e:
                        log.info("agent close failed: %s", e)
            if p.hangup and self.call.state == "connected":
                await asyncio.sleep(0.5)
                await self.calls.end(self.call, "teller")
            elif p.lines and self.call.state == "connected":
                self._arm_nudge()

    SILENCE_S = 8.0  # AI 說完、客戶這麼久沒有一句定稿：可能沒聽清楚或 ASR 漏掉

    def _cancel_nudge(self) -> None:
        if self.nudge and not self.nudge.done() and self.nudge is not asyncio.current_task():
            self.nudge.cancel()
        self.nudge = None

    def _arm_nudge(self) -> None:
        self._cancel_nudge()
        if self.nudges < 2:
            self.nudge = asyncio.create_task(self._nudge_later())

    def heard_audio(self, pcm: bytes) -> None:
        """客戶那一路的音訊（calls._relay 呼叫）：有人在講話就重新計算沉默時間。"""
        if self.speaking or len(pcm) < 2:
            return
        a = array.array("h", pcm[: len(pcm) // 2 * 2])
        if a and max(abs(min(a)), abs(max(a))) > 1500:  # 約 -27 dBFS：比背景噪音大
            self.last_voice = time.monotonic()

    async def _nudge_later(self) -> None:
        start = time.monotonic()
        while True:
            await asyncio.sleep(0.5)
            if self.call.state != "connected" or self.speaking:
                return
            if time.monotonic() - max(start, self.last_voice) >= self.SILENCE_S:
                break
        self.nudges += 1
        ids = ["repair.again.1"] if self.nudges == 1 else ["repair.silence.2"]
        await self._run(Plan(lines=ids))

    async def _speak(self, ids: list[str]) -> None:
        if not ids:
            return
        self.speaking = True
        try:
            for i in ids:
                S = self.state()
                if S is not None and S.phase in ("listening", "sop") and S.recording:
                    try:  # 說的話記進逐字稿（行員那一端）
                        await self.hub.command(self.code, "teller", "say", {"text": LINES[i], "source": "phone"})
                    except SS.CommandError as e:
                        log.info("agent transcript %s: %s", i, e)
                pcm = self.audio.get(i)
                if not pcm:
                    log.warning("voice bank missing %s", i)
                await self._stream(pcm + GAP)
        finally:
            await asyncio.sleep(0.4)  # 尾音：避免客戶 App 播放的回音被當成客戶說話
            self.speaking = False

    async def _stream(self, pcm: bytes) -> None:
        """照實際時間一包一包送（20 ms），客戶端的 jitter buffer 才不會塞爆。"""
        loop = asyncio.get_running_loop()
        nxt = loop.time()
        for k in range(0, len(pcm), FRAME):
            if self.call.state != "connected":
                return
            await self.calls.inject(self.call, pcm[k : k + FRAME])
            nxt += 0.02
            await asyncio.sleep(max(0.0, nxt - loop.time()))
