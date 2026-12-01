"""語音合成要多少顯示卡記憶體、多快（BreezyVoice-300M，聯發科華語 TTS，聲音複製）。

在 ryan5080（RTX 5080，16 GB）的 GPU 1 上量：載入後與合成時的峰值記憶體、每句耗時、音檔長度（RTF）。
用法（BreezyVoice repo 目錄，它用相對路徑載資源）：
  cd ~/remote/rao-zha-165/tts/BreezyVoice && CUDA_VISIBLE_DEVICES=1 PYTHONUTF8=1 .venv/bin/python <這個檔案>
"""

import os
import sys
import tempfile
import time

import soundfile as sf
import torch
import torchaudio

sys.path.insert(0, os.getcwd())
torchaudio.set_audio_backend = lambda *a, **k: None  # 同 2026-11-29 的相容補丁


def _ta_load(path, *a, **k):
    data, sr = sf.read(path, dtype="float32", always_2d=True)
    return torch.from_numpy(data.T.copy()), sr


def _ta_save(path, wav, sr, *a, **k):
    sf.write(path, wav.squeeze(0).cpu().numpy(), sr)


torchaudio.load, torchaudio.save = _ta_load, _ta_save
from g2pw import G2PWConverter  # noqa: E402
from single_inference import CustomCosyVoice, single_inference  # noqa: E402

R = os.path.expanduser("~/remote/rao-zha-165")
LINES = [
    "您好，我是示範銀行的 AI 助理，想跟您確認剛才那筆轉帳。",
    "請問這筆錢要做什麼用的呢？",
    "錢現在都還在您的帳戶，很安全，我們慢慢來。",
    "這是每位客戶都會走的例行流程，不是針對您。",
    "檢察官不會用電話辦案，也不會要民眾匯款。",
]
PROMPT_WAV = "data/example.wav"
PROMPT_TXT = "在密碼學中，加密是將明文資訊改變為難以讀取的密文內容，使之不可讀的方法。只有擁有解密方法的對象,經由解密過程才能將密文還原為正常可讀的內容。"

torch.cuda.reset_peak_memory_stats()
t0 = time.time()
cv = CustomCosyVoice(f"{R}/tts/models/breezyvoice")
conv = G2PWConverter()
load_s = time.time() - t0
after_load = torch.cuda.memory_allocated() / 2**20
rows = []
out = tempfile.mkdtemp()
for i, text in enumerate(LINES):
    p = f"{out}/{i}.wav"
    t = time.time()
    single_inference(PROMPT_WAV, text, p, cv, conv, PROMPT_TXT)
    dt = time.time() - t
    dur = sf.info(p).duration
    rows.append((text[:14], round(dt, 2), round(dur, 2), round(dt / dur, 2)))
peak = torch.cuda.max_memory_allocated() / 2**20
print(f"load {load_s:.1f}s, after load {after_load:.0f} MiB, peak {peak:.0f} MiB (torch allocator)")
for r in rows:
    print("  %-16s synth %ss  audio %ss  RTF %s" % r)
