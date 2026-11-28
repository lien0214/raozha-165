"""Real-time WebSocket streaming benchmark against the upstream /ws/v1/transcript endpoint.

Builds "conversation-like" streams: 1 s lead silence + K utterances (each trimmed to its
speech region with Silero VAD) separated by GAP s of low-level noise + TAIL s of noise
(a live mic keeps sending audio after the speaker stops). Streams Int16 PCM 16 kHz mono
in CHUNK_MS chunks at real-time pace (absolute schedule).

Per utterance i:  E_i = wall time the chunk containing the utterance's last speech sample was sent.
Final latency_i  = arrival time (client) of the transcript message produced by the server window
                   that contains E_i's byte offset, minus E_i. Windows are identified from the
                   server instrumentation log (serve.py -> server_windows.jsonl; same host clock).
First result     = first transcript message arrival - send time of first speech chunk.

Usage: python -I stream_bench.py --lang zhtw --sessions 4 --utts 4 --concurrency 1 --tag c1_zhtw
"""
import argparse
import asyncio
import glob
import json
import os
import random
import sys
import time
import urllib.request

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jiwer  # noqa: E402
import websockets  # noqa: E402
from dotenv import dotenv_values  # noqa: E402
from faster_whisper.audio import decode_audio  # noqa: E402
from faster_whisper.vad import VadOptions, get_speech_timestamps  # noqa: E402

import textnorm as tn  # noqa: E402

SR = 16000
EXP = os.path.dirname(os.path.abspath(__file__))
ENV = os.path.expanduser("~/remote/rao-zha-165/Taiwan-Tongues-ASR-CE/api/.env")
BASE = "127.0.0.1:5000"


def login():
    env = dotenv_values(ENV)  # never printed
    body = json.dumps({
        "username": env.get("ASR_API_BOOTSTRAP_ADMIN_USERNAME") or "admin",
        "password": env.get("ASR_API_BOOTSTRAP_ADMIN_PASSWORD"),
        "rememberMe": 0,
    }).encode()
    req = urllib.request.Request(f"http://{BASE}/api/v1/login", data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        d = json.loads(r.read())
    tok = d.get("token")
    if not tok:
        raise SystemExit(f"login failed code={d.get('code')}")
    return tok


def load_utts(data_dir, lang, n, seed):
    txts = sorted(glob.glob(os.path.join(data_dir, lang, "*.txt")))
    rng = random.Random(seed)
    rng.shuffle(txts)
    vo = VadOptions()
    out = []
    for t in txts:
        stem = t[:-4]
        audio = next((stem + e for e in (".mp3", ".wav") if os.path.exists(stem + e)), None)
        if not audio:
            continue
        wav = decode_audio(audio, sampling_rate=SR)
        ts = get_speech_timestamps(wav, vo)
        if not ts:
            continue
        a, b = max(0, ts[0]["start"] - int(0.05 * SR)), min(len(wav), ts[-1]["end"] + int(0.05 * SR))
        seg = wav[a:b]
        if len(seg) < 0.8 * SR:
            continue
        ref = open(t, encoding="utf-8").read().strip()
        if lang == "hokkien":
            ref = tn.strip_hokkien_romanization(ref)
        out.append({"key": os.path.basename(stem), "ref": ref, "pcm": seg})
        if len(out) >= n:
            break
    return out


def build_stream(utts, gap, lead=1.0, tail=6.0, rng=None):
    rng = rng or np.random.default_rng(0)
    noise = lambda s: (rng.standard_normal(int(s * SR)) * 3e-4).astype(np.float32)  # ~-70 dBFS
    parts, ends, starts, pos = [noise(lead)], [], [], int(lead * SR)
    for i, u in enumerate(utts):
        starts.append(pos)
        parts.append(u["pcm"])
        pos += len(u["pcm"])
        ends.append(pos)  # sample index just after last speech sample
        parts.append(noise(gap if i < len(utts) - 1 else tail))
        pos += len(parts[-1])
    x = np.concatenate(parts)
    pcm16 = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    return pcm16, starts, ends


async def run_session(sid, token, pcm, starts, ends, chunk_ms, ws_lang):
    url = f"ws://{BASE}/ws/v1/transcript?token={token}&language={ws_lang}"
    chunk = int(SR * chunk_ms / 1000) * 2
    msgs, sends = [], []
    conn_id = None
    async with websockets.connect(url, max_size=None, ping_interval=None) as ws:
        # wait for 'ready' (code 180)
        while True:
            m = json.loads(await asyncio.wait_for(ws.recv(), 60))
            if m.get("code") == 100:
                conn_id = m.get("id")
            if m.get("code") == 180:
                break
            if m.get("code") not in (100, 180):
                raise RuntimeError(f"unexpected pre-ready message {m}")

        async def receiver():
            try:
                async for raw in ws:
                    msgs.append((time.time(), json.loads(raw)))
            except websockets.ConnectionClosed:
                pass

        rt = asyncio.create_task(receiver())
        t0 = time.time() + 0.05
        n = (len(pcm) + chunk - 1) // chunk
        for i in range(n):
            target = t0 + i * chunk_ms / 1000
            d = target - time.time()
            if d > 0:
                await asyncio.sleep(d)
            await ws.send(pcm[i * chunk:(i + 1) * chunk])
            sends.append((time.time(), min((i + 1) * chunk, len(pcm))))
        await asyncio.sleep(3.0)  # let last window finish
        await ws.close()
        await rt
    return {"sid": sid, "conn": conn_id, "msgs": msgs, "sends": sends, "starts": starts, "ends": ends}


def pct(xs, p):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = (len(xs) - 1) * p / 100
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def analyse(sess, windows, utts, lang):
    w = [x for x in windows if x["conn"] == sess["conn"]]
    w.sort(key=lambda x: x["t0"])
    tmsgs = [(t, m) for t, m in sess["msgs"] if m.get("code") == 200 and m.get("result")]
    # map text windows -> messages in order
    text_w = [x for x in w if x["text"] is not None]
    for i, x in enumerate(text_w):
        x["arrival"] = tmsgs[i][0] if i < len(tmsgs) else None
        x["msg_text"] = tmsgs[i][1]["result"][0]["transcript"] if i < len(tmsgs) else None
    send_t = lambda byte_off: next(t for t, b in sess["sends"] if b >= byte_off)
    per_utt = []
    for ui, (s, e) in enumerate(zip(sess["starts"], sess["ends"])):
        eb = e * 2
        E = send_t(eb)
        win = next((x for x in w if x["end_byte"] >= eb), None)
        rec = {"utt": ui, "E": E, "win_found": win is not None}
        if win is not None:
            rec["win_has_text"] = win["text"] is not None
            rec["server_done_lat"] = win["t1"] - E
            rec["proc_s"] = win["t1"] - win["t0"]
            rec["queue_s"] = win["t0"] - send_t(win["end_byte"])
            rec["wait_window_s"] = send_t(win["end_byte"]) - E
            if win.get("arrival"):
                rec["final_lat"] = win["arrival"] - E
        per_utt.append(rec)
    first_speech_send = send_t(sess["starts"][0] * 2 + 2)
    first = tmsgs[0][0] - first_speech_send if tmsgs else None
    hyp = "".join(m["result"][0]["transcript"] for _, m in tmsgs)
    ref = "".join(u["ref"] for u in utts)
    if lang == "en":
        rn, hn = tn.norm_en(" ".join(u["ref"] for u in utts)), tn.norm_en(" ".join(m["result"][0]["transcript"] for _, m in tmsgs))
        err = {"wer": jiwer.wer(rn, hn) if rn else None, "cer": jiwer.cer(rn.replace(" ", ""), hn.replace(" ", ""))}
    else:
        rn, hn = tn.norm_zh(ref), tn.norm_zh(hyp)
        err = {"cer": jiwer.cer(rn, hn)}
    return {"first_result_s": first, "per_utt": per_utt, "hyp": hyp, "ref": ref, "n_windows": len(w),
            "n_text_windows": len(text_w), "n_msgs": len(tmsgs), **err,
            "proc_s": [x["t1"] - x["t0"] for x in w]}


async def main_async(a):
    token = login()
    pool = load_utts(a.data, a.lang, a.sessions * a.utts, a.seed)
    rng = np.random.default_rng(a.seed)
    sess_inputs = []
    for s in range(a.sessions):
        utts = pool[s * a.utts:(s + 1) * a.utts]
        if not utts:
            break
        pcm, st, en = build_stream(utts, a.gap, rng=rng)
        sess_inputs.append((utts, pcm, st, en))
    results = []
    # run in waves of `concurrency` simultaneous sessions
    for w0 in range(0, len(sess_inputs), a.concurrency):
        wave = sess_inputs[w0:w0 + a.concurrency]
        outs = await asyncio.gather(*[
            run_session(w0 + i, token, pcm, st, en, a.chunk_ms, a.ws_lang)
            for i, (_, pcm, st, en) in enumerate(wave)
        ])
        await asyncio.sleep(1.0)
        windows = [json.loads(l) for l in open(os.path.join(EXP, a.win_log), encoding="utf-8")]
        for (utts, pcm, st, en), o in zip(wave, outs):
            an = analyse(o, windows, utts, a.lang)
            an.update({"sid": o["sid"], "conn": o["conn"], "stream_s": len(pcm) / 2 / SR, "keys": [u["key"] for u in utts]})
            results.append(an)
            print(json.dumps({k: an[k] for k in ("sid", "stream_s", "first_result_s", "cer", "n_msgs")}, ensure_ascii=False),
                  "|", an["hyp"][:120], flush=True)
    lats = [u.get("final_lat") for r in results for u in r["per_utt"]]
    srv = [u.get("server_done_lat") for r in results for u in r["per_utt"]]
    summ = {
        "tag": a.tag, "lang": a.lang, "ws_lang": a.ws_lang, "concurrency": a.concurrency,
        "sessions": len(results), "utts": sum(len(r["per_utt"]) for r in results),
        "utts_with_final": sum(1 for x in lats if x is not None),
        "utts_window_no_text": sum(1 for r in results for u in r["per_utt"] if u.get("win_has_text") is False),
        "final_lat_p50": pct(lats, 50), "final_lat_p95": pct(lats, 95), "final_lat_max": max([x for x in lats if x is not None], default=None),
        "server_done_lat_p50": pct(srv, 50), "server_done_lat_p95": pct(srv, 95),
        "first_result_p50": pct([r["first_result_s"] for r in results], 50),
        "first_result_p95": pct([r["first_result_s"] for r in results], 95),
        "proc_p50": pct([p for r in results for p in r["proc_s"]], 50),
        "proc_p95": pct([p for r in results for p in r["proc_s"]], 95),
        "queue_p95": pct([u.get("queue_s") for r in results for u in r["per_utt"]], 95),
        "wait_window_p50": pct([u.get("wait_window_s") for r in results for u in r["per_utt"]], 50),
        "stream_cer_mean": float(np.mean([r["cer"] for r in results])),
        "stream_wer_mean": float(np.mean([r["wer"] for r in results])) if a.lang == "en" else None,
        "chunk_ms": a.chunk_ms, "gap_s": a.gap, "seed": a.seed,
    }
    print(json.dumps(summ, ensure_ascii=False), flush=True)
    with open(os.path.join(EXP, f"stream_{a.tag}.json"), "w", encoding="utf-8") as f:
        json.dump({"summary": summ, "sessions": results}, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.expanduser("~/remote/rao-zha-165/data/hf/x"))
    ap.add_argument("--lang", required=True)
    ap.add_argument("--ws-lang", default="zh")
    ap.add_argument("--sessions", type=int, default=4)
    ap.add_argument("--utts", type=int, default=4)
    ap.add_argument("--concurrency", type=int, default=1)
    ap.add_argument("--chunk-ms", type=int, default=100)
    ap.add_argument("--gap", type=float, default=2.0)
    ap.add_argument("--seed", type=int, default=123)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--win-log", default="server_windows.jsonl")
    asyncio.run(main_async(ap.parse_args()))
