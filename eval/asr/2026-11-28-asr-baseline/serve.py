"""Launch the UPSTREAM combined API (api/app.py) unmodified, with:
  - host forced to 127.0.0.1 (start_app.sh would default FASTAPI_HOST=0.0.0.0 and,
    because app.py loads .env with override=False, that would win over .env's HOST)
  - uvicorn log_level=warning / no access log (WS URL carries ?token=JWT)
  - auth DB + temp wav dir inside the experiment folder
  - instrumentation: wraps FasterWhisperASR.transcribe to log one JSON line per window
    (connection id, bytes received, window length, wall-clock start/end, text) -> server_windows.jsonl
  - optional PATCH_LANGS=1: extend streaming_asr.SUPPORTED_LANGUAGES with 'en' (upstream only allows zh/id)
No upstream file is modified.
"""
import json
import os
import sys
import time

API = os.path.expanduser("~/remote/rao-zha-165/Taiwan-Tongues-ASR-CE/api")
EXP = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(EXP, "srv_work")
os.makedirs(WORK, exist_ok=True)

os.environ["FASTAPI_HOST"] = "127.0.0.1"
os.environ["FASTAPI_PORT"] = "5000"
os.environ.setdefault("FASTAPI_WARMUP", "1")
os.environ.setdefault("FASTAPI_SKIP_INIT", "0")
os.environ.setdefault("FASTAPI_ASR_MODEL_SIZE", "models")
os.environ.setdefault("BUFFERING_CHUNK_LENGTH_SECONDS", "1.5")
os.environ.setdefault("BUFFERING_CHUNK_OFFSET_SECONDS", "0.1")
os.environ["ASR_API_AUTH_DB"] = os.path.join(WORK, "auth.db")

sys.path.insert(0, API)
os.chdir(WORK)  # save_audio_to_file writes ./audio_files/*.wav relative to cwd

import app as app_module  # noqa: E402  (loads api/.env itself)
import streaming_asr  # noqa: E402
from stt_streaming.src.asr import faster_whisper_asr as fwa  # noqa: E402

if os.environ.get("PATCH_LANGS") == "1":
    streaming_asr.SUPPORTED_LANGUAGES = ("zh", "id", "en")

WIN_LOG = open(os.path.join(EXP, os.environ.get("WIN_LOG", "server_windows.jsonl")), "a", buffering=1)
_orig = fwa.FasterWhisperASR.transcribe


async def _wrapped(self, client):
    t0 = time.time()
    rec_bytes = int(client.total_samples * client.samples_width)
    buf = len(client.buffer)
    scratch = len(client.scratch_buffer)
    res = await _orig(self, client)
    t1 = time.time()
    WIN_LOG.write(json.dumps({
        "conn": getattr(client, "connection_id", None),
        "lang": getattr(client, "language", None),
        "t0": t0, "t1": t1,
        "end_byte": rec_bytes - buf, "scratch_bytes": scratch,
        "text": None if res is None else res.get("text"),
        "det_lang": None if res is None else res.get("language"),
    }, ensure_ascii=False) + "\n")
    return res


fwa.FasterWhisperASR.transcribe = _wrapped

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app_module.app, host="127.0.0.1", port=5000, log_level="warning", access_log=False)
