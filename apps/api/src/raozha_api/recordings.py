"""錄音與逐字稿的保存（客戶同意錄音之後才寫；結案時封存）。

- 錄音：每個說話者一個 WAV（16 kHz mono PCM16）。只在 asr.can_record（同意錄音、錄音中、服務進行中）時寫入；
  暫停錄音那段就是沒有。檔案先寫在本機 RAOZHA_RECORDINGS_DIR/<session_id>/<role>.wav。
- 逐字稿：結案時從事件產生 transcript.json（每句的說話者、文字、來源、聲音情緒、客戶情緒判斷）與 transcript.txt
  （每句前面加情緒標記，例如「[客戶｜語氣：害怕 0.93] 我好怕」），方便之後檢索、評測、稽核。
- 封存：本機一定有；設定 RAOZHA_RECORDINGS_S3_BUCKET 時再上傳到 S3（私有 bucket、加密、生命週期自動刪除）。
  **音檔預設不上傳 AWS**（黑客松環境禁止生物特徵資料，是否適用已詢問主辦方）；要上傳要另外設
  RAOZHA_RECORDINGS_S3_AUDIO=true。逐字稿是模擬對話的文字，可以上傳。
- 封存完寫一筆 recording.archived 事件（檔案位置、大小、秒數），可稽核。
"""

from __future__ import annotations

import json
import logging
import os
import struct
import threading
from dataclasses import dataclass, field
from pathlib import Path

from raozha_common.catalog import AFFECTS

log = logging.getLogger("raozha.recordings")
SR = 16_000
SPEAKER_LABEL = {"T": "行員", "C": "客戶", "X": "165 專員", "S": "主管"}
EMO_LABEL = {
    "fearful": "害怕",
    "angry": "生氣",
    "disgusted": "不耐煩",
    "sad": "難過",
    "happy": "開心",
    "surprised": "吃驚",
    "neutral": "中立",
    "other": "其他",
}


@dataclass
class Settings:
    dir: str = os.environ.get("RAOZHA_RECORDINGS_DIR", "var/recordings")
    s3_bucket: str = os.environ.get("RAOZHA_RECORDINGS_S3_BUCKET", "")
    s3_prefix: str = os.environ.get("RAOZHA_RECORDINGS_S3_PREFIX", "sessions/")
    s3_audio: bool = os.environ.get("RAOZHA_RECORDINGS_S3_AUDIO", "").lower() in ("1", "true", "yes")
    region: str = os.environ.get("RAOZHA_RECORDINGS_REGION", os.environ.get("AWS_DEFAULT_REGION", "us-west-2"))
    audio: bool = os.environ.get("RAOZHA_RECORDINGS_AUDIO", "true").lower() not in ("0", "false", "no")


settings = Settings()


# ---------------------------------------------------------------- 錄音（WAV）


def _wav_header(n_bytes: int) -> bytes:
    return (
        b"RIFF"
        + struct.pack("<I", 36 + n_bytes)
        + b"WAVEfmt "
        + struct.pack("<IHHIIHH", 16, 1, 1, SR, SR * 2, 2, 16)
        + b"data"
        + struct.pack("<I", n_bytes)
    )


@dataclass
class Track:
    path: Path
    n: int = 0
    lock: threading.Lock = field(default_factory=threading.Lock)

    def write(self, pcm: bytes) -> None:
        with self.lock:
            new = not self.path.exists()
            if new:
                self.path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.path, "r+b" if not new else "wb") as f:
                if new:
                    f.write(_wav_header(0))
                f.seek(0, os.SEEK_END)
                f.write(pcm)
                self.n += len(pcm)
                f.seek(0)
                f.write(_wav_header(self.n))  # 每次更新長度：中途當掉，檔案也是可以播的 WAV

    @property
    def seconds(self) -> float:
        return round(self.n / 2 / SR, 1)


_tracks: dict[tuple[str, str], Track] = {}


def track(session_id: str, role: str) -> Track:
    key = (session_id, role)
    if key not in _tracks:
        _tracks[key] = Track(Path(settings.dir) / session_id / f"{role}.wav")
    return _tracks[key]


def write(session_id: str, role: str, pcm: bytes) -> None:
    """寫一段音訊（呼叫端要先確認 can_record）。"""
    if not settings.audio or not session_id or role not in ("teller", "customer", "desk"):
        return
    try:
        track(session_id, role).write(pcm[: len(pcm) // 2 * 2])
    except OSError as e:
        log.warning("recording write failed (%s/%s): %s", session_id, role, e)


# ---------------------------------------------------------------- 逐字稿（帶情緒標記）


def transcript(events: list[dict]) -> dict:
    """從事件產生逐字稿：每句的說話者、文字、來源、聲音情緒、客戶情緒判斷。"""
    start = next((e for e in events if e["type"] == "session.started"), None)
    affect = {e["payload"]["turn_id"]: e["payload"] for e in events if e["type"] == "affect.detected"}
    consent = next((e for e in events if e["type"] == "consent.granted"), None)
    turns = []
    for e in events:
        if e["type"] != "transcript.finalized":
            continue
        p = e["payload"]
        a = affect.get(p["turn_id"])
        turns.append(
            {
                "turn_id": p["turn_id"],
                "t": e["t"],
                "speaker": p["sp"],
                "who": SPEAKER_LABEL.get(p["sp"], p["sp"]),
                "text": p["text"],
                "source": p.get("source", "typed"),
                "emotion": p.get("emotion"),
                "affect": {"state": a["state"], "label": AFFECTS.get(a["state"], a["state"]), "by": a["by"]}
                if a
                else None,
            }
        )
    sp = start["payload"] if start else {}
    return {
        "session_id": sp.get("session_id"),
        "channel": sp.get("channel", "counter"),
        "counter": sp.get("counter"),
        "sop": sp.get("sop"),
        "consent": {"t": consent["t"], "method": consent["payload"].get("method", "screen")} if consent else None,
        "closed": next((e["payload"].get("outcome") for e in events if e["type"] == "session.closed"), None),
        "turns": turns,
        "note": "模擬資料（饒詐165 demo）；聲音情緒只是給行員的應對提示，不是詐騙判斷、不做身分辨識",
    }


def tagged_text(tr: dict) -> str:
    """純文字版：每句前面加說話者與情緒標記。"""
    lines = []
    for t in tr["turns"]:
        tags = [t["who"]]
        if t.get("affect"):
            tags.append(f"語氣：{t['affect']['label']}")
        e = t.get("emotion")
        if e and e.get("label") not in (None, "neutral", "other"):
            tags.append(f"聲音：{EMO_LABEL.get(e['label'], e['label'])} {e['score']}")
        lines.append(f"[{'｜'.join(tags)}] {t['text']}")
    return "\n".join(lines) + ("\n" if lines else "")


# ---------------------------------------------------------------- 封存（本機＋選用 S3）


def archive(session_id: str, events: list[dict], s3_client=None) -> dict:
    """結案時：寫逐字稿、收尾錄音，必要時上傳 S3。回傳封存清單（寫進 recording.archived 事件）。"""
    base = Path(settings.dir) / session_id
    base.mkdir(parents=True, exist_ok=True)
    tr = transcript(events)
    (base / "transcript.json").write_text(json.dumps(tr, ensure_ascii=False, indent=1), encoding="utf-8")
    (base / "transcript.txt").write_text(tagged_text(tr), encoding="utf-8")
    files = []
    for f in sorted(base.iterdir()):
        files.append({"name": f.name, "bytes": f.stat().st_size, "audio": f.suffix == ".wav"})
    audio = {role: track(session_id, role).seconds for (sid, role) in list(_tracks) if sid == session_id}
    out = {"session_id": session_id, "local": str(base), "files": files, "audio_s": audio, "s3": []}
    if settings.s3_bucket:
        try:
            s3 = s3_client or _s3()
            for f in files:
                if f["audio"] and not settings.s3_audio:
                    continue  # 音檔預設不上 AWS
                key = f"{settings.s3_prefix}{session_id}/{f['name']}"
                s3.upload_file(
                    str(base / f["name"]), settings.s3_bucket, key, ExtraArgs={"ServerSideEncryption": "AES256"}
                )
                out["s3"].append(f"s3://{settings.s3_bucket}/{key}")
        except Exception as e:  # noqa: BLE001 — 上傳失敗不影響服務，本機還有一份
            log.warning("s3 upload failed for %s: %s", session_id, e)
            out["s3_error"] = str(e)[:200]
    for key in [k for k in _tracks if k[0] == session_id]:
        _tracks.pop(key, None)
    return out


def _s3():
    import boto3  # noqa: PLC0415 — 只有設定 S3 時才需要

    return boto3.client("s3", region_name=settings.region)
